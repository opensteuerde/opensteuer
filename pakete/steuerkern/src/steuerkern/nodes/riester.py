"""Riester provision (Anlage AV, Anlage Kind): allowance (§§ 83 to 86 EStG) and special expenses (§ 10a EStG).

Facts per taxpayer:
  tp.<id>.riester_status             "none", "direct" (entitled under § 79 Satz 1, § 10a Abs. 1: for example
                                     employees insured in the statutory pension insurance, civil servants) or
                                     "indirect" (spouse of a directly entitled person, § 79 Satz 2)
  tp.<id>.riester_contributions      own contributions of the year (Altersvorsorgebeitraege, § 82)
  tp.<id>.riester_prior_year_income  income of the previous year behind the minimum own contribution (§ 86)
  tp.<id>.riester_youth_bonus_open   the one-time youth bonus (§ 84 Satz 2) has not been paid yet
  link.<child>.<id>.riester_child_allowance  the child's allowance runs through the taxpayer's contract
The allowance is paid by the central office to the provider, not by the tax office. The tax office only
compares (§ 10a Abs. 2): if the special-expenses deduction saves more tax than the allowance is worth,
it applies and the allowance is added to the tax after the reductions (§ 2 Abs. 6 Satz 2).
See docs/engine/e3d-pensions.md.
"""

from __future__ import annotations

from datetime import date

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent, prozent
from steuerkern.nodes._common import ZERO, fraction_of, is_joint, total
from steuerkern.nodes._residence import limited_liability
from steuerkern.nodes.children import allowance_checks
from steuerkern.nodes.tax import tax_before_benefit

_STATUSES = ("none", "direct", "indirect")


def _status(c: Calc, tid: str) -> str:
    status = c.text(f"tp.{tid}.riester_status", "none")
    if status not in _STATUSES:
        raise c.unsupported(
            "unknown_choice",
            f"tp.{tid}.riester_status must be one of {', '.join(_STATUSES)}",
            f"tp.{tid}.riester_status",
        )
    return status


def _contributions(c: Calc, tid: str) -> Euro:
    amount = c.amount(f"tp.{tid}.riester_contributions", ZERO)
    if amount < ZERO:
        raise c.unsupported(
            "negative_amount",
            f"tp.{tid}.riester_contributions must not be negative",
            f"tp.{tid}.riester_contributions",
        )
    return amount


def _spouse(c: Calc, tid: str) -> str | None:
    others = [other for other in c.assessment.taxpayer_ids() if other != tid]
    return others[0] if is_joint(c) and others else None


def _child_allowances(c: Calc, tid: str) -> Euro:
    """Kinderzulage (§ 85 Abs. 1) of the children whose allowance runs through the taxpayer's contract."""
    result = ZERO
    first_year_new = int(c.param_number("retirement-savings.child_allowance_new_birth_year"))
    for link in c.assessment.child_links:
        cid = link.child_id
        if link.taxpayer_id != tid or not c.flag(f"link.{cid}.{tid}.riester_child_allowance", False):
            continue
        if c.number(f"child.{cid}.child_benefit_months") <= 0:
            continue  # the allowance needs child benefit (§ 85 Abs. 1 Satz 1)
        newer = c.day(f"child.{cid}.birth_date").year >= first_year_new
        result = result + c.param_amount(
            "retirement-savings.child_allowance_new" if newer else "retirement-savings.child_allowance"
        )
    return result


def _full_allowance(c: Calc, tid: str) -> tuple[Euro, Euro]:
    """(basic and child allowances, youth bonus) of the taxpayer before the cut for a missed minimum."""
    status = _status(c, tid)
    if status == "none":
        return ZERO, ZERO
    main = c.param_amount("retirement-savings.basic_allowance") + _child_allowances(c, tid)
    bonus = ZERO
    if status == "direct" and c.flag(f"tp.{tid}.riester_youth_bonus_open", False):
        age = int(c.param_number("retirement-savings.youth_bonus_age"))
        # Under 25 at the start of the year: the 25th year is not completed before 1 January of year - 25.
        if c.day(f"tp.{tid}.birth_date") > date(c.year - age, 1, 1):
            bonus = c.param_amount("retirement-savings.youth_bonus")
    return main, bonus


def _indirect_partner(c: Calc, tid: str) -> str | None:
    """The spouse of a directly entitled taxpayer who is entitled under § 79 Satz 2, if there is one."""
    spouse = _spouse(c, tid)
    if spouse is None or _status(c, spouse) != "indirect":
        return None
    if _contributions(c, spouse) < c.param_amount("retirement-savings.indirect_min_contribution"):
        return None  # § 79 Satz 2 Nr. 4: no entitlement below the minimum contribution
    return spouse


def _required_contribution(c: Calc, tid: str) -> Euro:
    """Minimum own contribution of a directly entitled taxpayer (§ 86 Abs. 1)."""
    income = c.amount(f"tp.{tid}.riester_prior_year_income")
    percent = prozent(c.param_number("retirement-savings.min_own_contribution_percent"))
    four_percent = income.mal(percent, ab_cent("§ 86 Abs. 1 Satz 2 EStG (no rounding stated, cents kept)"))
    main, bonus = _full_allowance(c, tid)
    allowances = main + bonus
    partner = _indirect_partner(c, tid)
    if partner is not None:
        allowances = allowances + _full_allowance(c, partner)[0]
    required = min(four_percent, c.param_amount("retirement-savings.max_deduction")) - allowances
    return max(required, c.param_amount("retirement-savings.min_own_contribution_floor"))


def _cut_parts(c: Calc, tid: str) -> tuple[Euro, Euro]:
    """(basic and child allowances, youth bonus) after the cut for a missed minimum own contribution."""
    status = _status(c, tid)
    if status == "none":
        return ZERO, ZERO
    contributions = _contributions(c, tid)
    main, bonus = _full_allowance(c, tid)
    if status == "indirect":
        spouse = _spouse(c, tid)
        if spouse is None:
            raise c.unsupported(
                "riester_indirect_without_spouse",
                "Allowance of an indirectly entitled spouse needs joint assessment (§ 79 Satz 2 Nr. 1)",
                f"tp.{tid}.riester_status",
            )
        if _status(c, spouse) != "direct":
            raise c.unsupported(
                "riester_indirect_without_spouse",
                "An indirectly entitled spouse needs a directly entitled spouse (§ 79 Satz 2)",
                f"tp.{tid}.riester_status",
            )
        if contributions < c.param_amount("retirement-savings.indirect_min_contribution"):
            return ZERO, ZERO
        if _contributions(c, spouse) < _required_contribution(c, spouse):
            raise c.unsupported(
                "riester_indirect_cut",
                "Indirectly entitled spouse while the directly entitled spouse missed the minimum own "
                "contribution (the cut of § 86 Abs. 2 is not stated)",
                f"tp.{spouse}.riester_contributions",
            )
        return main, ZERO
    required = _required_contribution(c, tid)
    if contributions >= required:
        return main, bonus
    rounding = ab_cent("§ 86 Abs. 1 Satz 6 EStG (no rounding stated, cents kept)")
    return (
        fraction_of(main, contributions.betrag, required.betrag, rounding),
        fraction_of(bonus, contributions.betrag, required.betrag, rounding),
    )


def _main_allowances(c: Calc) -> Euro:
    """Allowances of all taxpayers without the youth bonus, as counted in the comparison (Abs. 1 Satz 5)."""
    return total(_cut_parts(c, tid)[0] for tid in c.assessment.taxpayer_ids())


@node("riester_allowance", entity="taxpayer", citation="§ 83 bis 86 EStG")
def riester_allowance(c: Calc) -> Euro:
    """Allowance (basic, child allowances, youth bonus) the taxpayer is entitled to; paid to the provider.

    Cut in the ratio of the own contributions to the minimum own contribution (§ 86 Abs. 1 Satz 6).
    """
    main, bonus = _cut_parts(c, c.entity_id)
    return main + bonus


@node("riester_deduction_claim", citation="§ 10a Abs. 1, 3 EStG")
def riester_deduction_claim(c: Calc) -> Euro:
    """Contributions plus allowance (without youth bonus) up to 2,100 EUR per directly entitled taxpayer.

    If only one spouse is directly entitled and the other is entitled under § 79 Satz 2, both spouses'
    contributions and allowances count and the maximum rises by 60 EUR (Abs. 3 Satz 2 to 4).
    """
    if limited_liability(c):
        return ZERO  # § 50 Abs. 1 Satz 4 EStG
    cap = c.param_amount("retirement-savings.max_deduction")
    result = ZERO
    for tid in c.assessment.taxpayer_ids():
        if _status(c, tid) == "indirect":
            _cut_parts(c, tid)  # raises for the unsupported combinations
            continue
        if _status(c, tid) != "direct":
            continue
        paid = _contributions(c, tid)
        allowance = _cut_parts(c, tid)[0]
        limit = cap
        partner = _indirect_partner(c, tid)
        if partner is not None:
            paid = paid + _contributions(c, partner)
            allowance = allowance + _cut_parts(c, partner)[0]
            limit = cap + c.param_amount("retirement-savings.spouse_extra_deduction")
        result = result + min(limit, paid + allowance)
    return result


def _final_tax(c: Calc, income: Euro, allowance_addition: Euro) -> Euro:
    """Income tax after the reductions and the § 31 comparison, with the child benefit added back.

    Self-contained for the given `income` (the node `income` depends on the result of the comparison).
    The Riester allowance is added after the reductions (§ 2 Abs. 6 Satz 2; BFH 09.04.2025, X R 11/21).
    """
    checks = allowance_checks(c, income, allowance_addition)
    granted = total(c.get("child_allowances_full", cid) for cid, check in checks.items() if check.granted)
    benefit = total(check.benefit for check in checks.values() if check.granted)
    return tax_before_benefit(c, granted, income, allowance_addition) + benefit


@node("riester_deduction", citation="§ 10a Abs. 2 EStG")
def riester_deduction(c: Calc) -> Euro:
    """Special expenses under § 10a: the claim if it saves more tax than the allowance is worth, else 0.

    The income tax is computed twice, with the deduction (plus the allowance added after the reductions) and
    without, each after the reductions, the § 31 child allowance comparison and the child benefit addition
    (§ 10a Abs. 2 Satz 1: "günstiger als der Anspruch auf die Zulage"; equal does not count as more
    favourable). The solidarity surcharge and church tax stay out of it, like in § 31 Satz 4.
    """
    claim = c.get("riester_deduction_claim")
    if claim == ZERO:
        return ZERO
    income = (
        c.get("total_income")
        - c.get("loss_deduction")
        - c.get("special_expenses")
        - c.get("extraordinary_burdens")
        - c.get("monument_deduction")
        + c.get("excess_health_refund")
    )
    with_deduction = _final_tax(c, income - claim, _main_allowances(c))
    return claim if with_deduction < _final_tax(c, income, ZERO) else ZERO


@node("riester_allowance_addition", citation="§ 10a Abs. 2 Satz 1, § 2 Abs. 6 Satz 2 EStG")
def riester_allowance_addition(c: Calc) -> Euro:
    """Allowance (without youth bonus) added to the assessed tax if the deduction applies, else 0."""
    if c.get("riester_deduction") == ZERO:
        return ZERO
    return _main_allowances(c)
