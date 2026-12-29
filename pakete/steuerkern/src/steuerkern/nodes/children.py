"""Child status, allowance share, allowances and child benefit credit (§ 31, § 32 EStG)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent
from steuerkern.nodes._common import (
    ASSESSMENT_CONTEXTS,
    JOINT_FACTOR,
    MONTHS_PER_YEAR,
    SURCHARGE_CONTEXTS,
    ZERO,
    fraction_of,
    is_joint,
    months_fact,
    total,
)
from steuerkern.nodes._country import child_amount_share
from steuerkern.nodes._residence import liable_months
from steuerkern.nodes.adult_children import job_seeking_months, training_months
from steuerkern.nodes.tax import tax_before_benefit


def birthday(birth: date, age: int) -> date:
    """Day on which the age is completed at 00:00 (§ 187 Abs. 2 Satz 2, § 188 Abs. 2 BGB).

    A birth on 29 February has its birthday on 1 March in years without 29 February (end of the last
    day of February, § 188 Abs. 3 BGB).
    """
    try:
        return birth.replace(year=birth.year + age)
    except ValueError:
        return date(birth.year + age, 3, 1)


def months_below_age(birth: date, year: int, age: int) -> list[int]:
    """Months of `year` (from the birth month on) at whose start the child has not completed `age`."""
    if birth.year > year:
        return []
    limit = birthday(birth, age)
    first = birth.month if birth.year == year else 1
    return [m for m in range(first, MONTHS_PER_YEAR + 1) if date(year, m, 1) < limit]


def _months_from_18(c: Calc, birth: date, limit: str) -> set[int]:
    """Months in which the child is of age and still under the age of the parameter at their start."""
    return set(months_below_age(birth, c.year, int(c.param_number(limit)))) - _minor_months(c, birth)


@node("child_months", entity="child", citation="§ 32 Abs. 3, 4, Abs. 6 Satz 5 EStG")
def child_months(c: Calc) -> int:
    """Months with child status in the year.

    Under 18 at the start of the month counts from the birth month on (§ 32 Abs. 3). From age 18, the months
    under 25 with training or service count (Abs. 4 Satz 1 Nr. 2, Satz 2) and those under 21 in which the
    child sought work without a job (Nr. 1).
    A child that cannot support itself because of a disability that arose before age 25
    (`disabled_over_25` and `disability_before_25`, Nr. 3) has status in every month from the birth month
    (or January) on, at any age. A child born after the year has 0. Months in which no parent has a home in
    Germany do not count (R 32.3 Satz 4 EStR), nor does any month with limited liability (§ 50 Abs. 1 Satz 4).
    """
    cid = c.entity_id
    birth = c.day(f"child.{cid}.birth_date")
    if c.flag(f"child.{cid}.disabled_over_25", False) and c.flag(f"child.{cid}.disability_before_25"):
        if birth.year > c.year:
            return 0
        first = birth.month if birth.year == c.year else 1
        return len(liable_months(c) & set(range(first, MONTHS_PER_YEAR + 1)))
    seeking = job_seeking_months(c, cid, _months_from_18(c, birth, "children.child_age_limit_job_seeking"))
    months = _minor_months(c, birth) | _training_months(c, cid, birth) | seeking
    return len(months & liable_months(c))


def _minor_months(c: Calc, birth: date) -> set[int]:
    return set(months_below_age(birth, c.year, int(c.param_number("children.child_age_limit_general"))))


def _training_months(c: Calc, cid: str, birth: date) -> set[int]:
    return training_months(c, cid, _months_from_18(c, birth, "children.child_age_limit_education"))


@node("child_education_months", entity="child", citation="§ 32 Abs. 4 Satz 1 Nr. 2 EStG")
def child_education_months(c: Calc) -> int:
    """Months of status from age 18 because of training or service, while the child is 18 to 24."""
    cid = c.entity_id
    return len(_training_months(c, cid, c.day(f"child.{cid}.birth_date")) & liable_months(c))


_TRANSFERS = frozenset(
    {"none", "received_maintenance", "given_maintenance", "received_care", "given_care", "given_relative"}
)


def _transfer_kind(c: Calc, cid: str, taxpayer_id: str) -> str:
    kind = c.text(f"link.{cid}.{taxpayer_id}.allowance_transfer", "none")
    if kind not in _TRANSFERS:
        raise c.unsupported(
            "unknown_choice",
            f"link.{cid}.{taxpayer_id}.allowance_transfer: unknown value",
            f"link.{cid}.{taxpayer_id}.allowance_transfer",
        )
    return kind


@node("child_allowance_share", entity="child", citation="§ 32 Abs. 6 Satz 2, 3, 6, 10 EStG")
def child_allowance_share(c: Calc) -> Decimal:
    """Share of the allowances in units of the per-parent amount for every month of status: 0, 1, 2.

    Joint filing: 2 when the child is linked to a spouse (a transfer is not supported there).
    Single or separate filing, relation `own` or `foster`: 2 if the other parent died or is not liable to
    tax or the child stands in a relation to the taxpayer only (`other_parent_full_share`, Satz 3), else 1;
    0 if the allowances were transferred to the other parent or a step or grandparent (`allowance_transfer`
    `given_maintenance` or `given_relative`, Satz 6 and 10). Relation `step_or_grandparent`: the parents'
    shares transferred to the taxpayer (Satz 10, `transfer_from_parents` 1 or 2), if the transfer was
    applied for (`transfer_agreed`) and the child lives in the taxpayer's household (`child_in_household`)
    or the taxpayer owes it maintenance (`maintenance_obligation`); else 0.
    The extra unit from a transfer under Satz 6 and the care allowance transfers of Satz 8 are separate
    (`child_transfer_months`, `child_care_transfer_months`).
    """
    cid = c.entity_id
    links = c.assessment.links_of_child(cid)
    if not links:
        return Decimal(0)
    link = links[0]
    prefix = f"link.{cid}.{link.taxpayer_id}."
    kind = _transfer_kind(c, cid, link.taxpayer_id)
    if is_joint(c):
        if kind != "none":
            raise c.unsupported(
                "child_allowance_transfer_joint",
                "Transfer of child allowances with joint assessment is not supported yet",
                prefix + "allowance_transfer",
            )
        return Decimal(JOINT_FACTOR)
    if link.relation == "step_or_grandparent":
        if not c.flag(prefix + "transfer_agreed", False) or not (
            c.flag(prefix + "child_in_household", False) or c.flag(prefix + "maintenance_obligation", False)
        ):
            return Decimal(0)
        units = c.number(prefix + "transfer_from_parents")
        if units not in (Decimal(1), Decimal(JOINT_FACTOR)):
            raise c.unsupported(
                "number_out_of_range",
                f"{prefix}transfer_from_parents must be 1 or 2",
                prefix + "transfer_from_parents",
            )
        return units
    if kind in ("given_maintenance", "given_relative"):
        return Decimal(0)
    return Decimal(JOINT_FACTOR if c.flag(prefix + "other_parent_full_share") else 1)


@node("child_transfer_months", entity="child", citation="§ 32 Abs. 6 Satz 6, 7 EStG")
def child_transfer_months(c: Calc) -> int:
    """Months in which the taxpayer gets the other parent's child and care allowance by transfer (Satz 6).

    The parents do not meet § 26 Abs. 1 Satz 1; the taxpayer, not the other parent, substantially met the
    maintenance duty for the year (`maintenance_fulfilled_by_me`) or the other parent owes none for lack of
    means (`other_parent_maintenance_not_met` covers both: not met, or not liable). Months with
    advance maintenance (`advance_maintenance_months`, Satz 7) are excluded. 0 without such a transfer
    and when the taxpayer already has the full share.
    """
    cid = c.entity_id
    links = c.assessment.links_of_child(cid)
    if not links or is_joint(c):
        return 0
    prefix = f"link.{cid}.{links[0].taxpayer_id}."
    if _transfer_kind(c, cid, links[0].taxpayer_id) != "received_maintenance" or links[0].relation != "own":
        return 0
    if not (
        c.flag(prefix + "maintenance_fulfilled_by_me") and c.flag(prefix + "other_parent_maintenance_not_met")
    ):
        return 0
    if c.get("child_allowance_share") >= JOINT_FACTOR:
        return 0
    advance = months_fact(c, prefix + "advance_maintenance_months")
    return max(0, c.get("child_months") - advance)


@node("child_care_transfer_months", entity="child", citation="§ 32 Abs. 6 Satz 8, 9 EStG")
def child_care_transfer_months(c: Calc) -> int:
    """Months of the care and education allowance (BEA) moved between the parents by Satz 8: plus or minus.

    Only for the months in which the child is a minor and has status; only for parents who do not meet
    § 26 Abs. 1 Satz 1. `received_care`: the taxpayer, at whose address the child is registered, gets the
    other parent's BEA (+); `given_care`: the taxpayer loses his own (-). An objection of the parent without
    the registration (`care_transfer_objected`, Satz 9: he bears childcare costs or looks after the child
    regularly to a not insignificant extent) stops the transfer. 0 otherwise.
    """
    cid = c.entity_id
    links = c.assessment.links_of_child(cid)
    if not links or is_joint(c):
        return 0
    prefix = f"link.{cid}.{links[0].taxpayer_id}."
    kind = _transfer_kind(c, cid, links[0].taxpayer_id)
    if kind not in ("received_care", "given_care") or links[0].relation != "own":
        return 0
    if c.flag(prefix + "care_transfer_objected", False):
        return 0
    birth = c.day(f"child.{cid}.birth_date")
    months = min(len(_minor_months(c, birth) & liable_months(c)), c.get("child_months"))
    if kind == "received_care":
        return months if c.get("child_allowance_share") < JOINT_FACTOR else 0
    return -months if c.get("child_allowance_share") > 0 else 0


@node("child_allowances_full", entity="child", citation="§ 32 Abs. 6 Satz 1, 5, 6, 8 EStG")
def child_allowances_full(c: Calc) -> Euro:
    """Child allowance plus care allowance for the shares and months, before the § 31 comparison."""
    months = c.get("child_months")
    kfb_months = months * c.get("child_allowance_share") + c.get("child_transfer_months")
    bea_months = kfb_months + c.get("child_care_transfer_months")
    rounding = ab_cent("§ 32 Abs. 6 EStG (exact for whole-year children)")
    amount = fraction_of(
        c.param_amount("children.child_allowance_per_parent"), kfb_months, MONTHS_PER_YEAR, rounding
    ) + fraction_of(
        c.param_amount("children.care_education_allowance_per_parent"), bea_months, MONTHS_PER_YEAR, rounding
    )
    return amount.mal(
        child_amount_share(c, c.entity_id, eu_full=True),
        ab_cent("§ 32 Abs. 6 Satz 4 EStG (country group, cut to the cent)"),
    )


@node("child_benefit_credit", entity="child", citation="§ 31 Satz 4, 5 EStG, § 66 Abs. 1 EStG")
def child_benefit_credit(c: Calc) -> Euro:
    """Child benefit credit: benefit months (at most the status months) x rate x share / 2.

    "Im Umfang des Kinderfreibetrags" (§ 31 Satz 4 Halbsatz 2): the share of the child allowance counts, so
    the extra months of a transfer under § 32 Abs. 6 Satz 6 count with one more unit; the care allowance
    transfer of Satz 8 does not change the credit.
    """
    cid = c.entity_id
    if c.flag(f"child.{cid}.abroad", False) and c.flag(f"child.{cid}.foreign_child_benefit"):
        raise c.unsupported(
            "foreign_child_benefit",
            f"Child {cid}: a foreign benefit comparable to the child benefit (§ 31 Satz 6, § 65 EStG) is not "
            "supported yet",
            f"child.{cid}.foreign_child_benefit",
        )
    claimed = months_fact(c, f"child.{cid}.child_benefit_months", required=True)
    months = min(claimed, c.get("child_months"))
    units = months * c.get("child_allowance_share") + min(claimed, c.get("child_transfer_months"))
    rate = c.param_amount("children.child_benefit_per_month")
    return fraction_of(
        rate, units, JOINT_FACTOR, ab_cent("§ 31 Satz 4 EStG (exact: halves of cents do not occur)")
    )


@dataclass(frozen=True, slots=True)
class AllowanceCheck:
    """§ 31 comparison for one child: tax without and with its allowances, and the benefit credit."""

    tax_without: Euro
    tax_with: Euro
    benefit: Euro
    granted: bool

    @property
    def saving(self) -> Euro:
        return self.tax_without - self.tax_with


def allowance_checks(
    c: Calc, income: Euro | None = None, allowance_addition: Euro | None = None
) -> dict[str, AllowanceCheck]:
    """§ 31 comparison per child in birth order; the arguments are those of `tax_before_benefit`."""
    candidates = [
        cid
        for cid in c.assessment.child_ids()
        if c.get("child_allowance_share", cid) > 0 and c.get("child_months", cid) > 0
    ]
    candidates.sort(key=lambda cid: (c.day(f"child.{cid}.birth_date"), cid))
    granted = ZERO
    checks: dict[str, AllowanceCheck] = {}
    for cid in candidates:
        full = c.get("child_allowances_full", cid)
        benefit = c.get("child_benefit_credit", cid)
        without = tax_before_benefit(c, granted, income, allowance_addition)
        with_child = tax_before_benefit(c, granted + full, income, allowance_addition)
        grant = without - with_child > benefit
        checks[cid] = AllowanceCheck(without, with_child, benefit, grant)
        if grant:
            granted = granted + full
    return checks


@node("child_allowance_test", citation="§ 31 Satz 4 EStG")
def child_allowance_test(c: Calc) -> dict[str, AllowanceCheck]:
    """Günstigerprüfung per child in birth order (context `without_child_allowance` for the base tax).

    For each child with a share of the allowances, the income tax (after § 34g and § 35a) with the
    allowances of the children granted so far is compared to the tax with this child's allowances added.
    The allowances are granted if the saving is higher than the child benefit credit of that child.
    The solidarity surcharge and church tax do not enter the comparison (§ 31 Satz 4 EStG).
    """
    return allowance_checks(c)


@node("child_allowances", citation="§ 31 Satz 4, § 32 Abs. 6, § 51a Abs. 2 EStG")
def child_allowances(c: Calc) -> Euro:
    """Child allowances deducted from the income.

    Context `assessment`: only those that the § 31 comparison grants. Context `surcharge`: all of them
    (§ 51a Abs. 2 EStG). Context `without_child_allowance`: none.
    """
    if c.context == "without_child_allowance":
        return ZERO
    if c.context in SURCHARGE_CONTEXTS:
        return total(c.get("child_allowances_full", cid) for cid in c.assessment.child_ids())
    checks = c.get("child_allowance_test")
    return total(c.get("child_allowances_full", cid) for cid, check in checks.items() if check.granted)


@node("child_benefit_addition", citation="§ 31 Satz 4 EStG, § 2 Abs. 6 Satz 3 EStG")
def child_benefit_addition(c: Calc) -> Euro:
    """Child benefit credit of the children whose allowances were granted, added to the income tax.

    It is 0 in the contexts `surcharge` and `without_child_allowance`: the surcharge base is the tax
    without this addition.
    """
    if c.context not in ASSESSMENT_CONTEXTS:
        return ZERO
    checks = c.get("child_allowance_test")
    return total(check.benefit for check in checks.values() if check.granted)
