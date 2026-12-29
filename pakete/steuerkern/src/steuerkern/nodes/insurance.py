"""Insurance paid outside the wage certificate, for oneself and for others, § 10 Abs. 1 Nr. 3 and 3a EStG.

The nodes give the part for the basic insurance (Nr. 3), already without subsidies, refunds and the share for
sick pay. They may be negative: a refund larger than the contributions is offset within Nr. 3, the rest is
`excess_health_refund` (§ 10 Abs. 4b). See docs/engine/e3m-insurance.md.
"""

from __future__ import annotations

from dataclasses import dataclass

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, Rundung, ab_cent, ab_euro, prozent
from steuerkern.nodes._common import ZERO, fraction_of, total

_PERCENT = 100
# The parent who files is the policy holder; the child or the other parent is; or the child changed over.
_OWN_POLICY = ("mine", "mixed")
_CHILDS_POLICY = ("own", "mixed")


@dataclass(frozen=True)
class Basic:
    """Net basic contributions and the part of them that pays for sick pay (Nr. 3a, not Nr. 3)."""

    net: Euro
    sick_pay_share: Euro


def paid(c: Calc, key: str) -> Euro:
    """An optional amount that cannot be negative."""
    amount = c.amount(key, ZERO)
    if amount < ZERO:
        raise c.unsupported("negative_amount", f"{key} must not be negative", key)
    return amount


def part_of(c: Calc, key: str, whole: Euro) -> Euro:
    """An amount asked as part of another one; needed as soon as the other one is not zero."""
    if whole == ZERO:
        return ZERO
    part = c.amount(key)
    if part < ZERO or part > whole:
        raise c.unsupported("insurance_part_too_high", f"{key} must lie between 0 and {whole}", key)
    return part


def _reduction_rounding(c: Calc) -> Rundung:
    decimals = int(c.param_number("provisions.health_sick_pay_reduction_rounding"))
    if decimals not in (0, 2):
        raise c.unsupported(
            "rule_data_invalid", "provisions.health_sick_pay_reduction_rounding must be 0 or 2"
        )
    if decimals == 0:
        return ab_euro("Administrative practice, assessment notices (reduction rounded down to full euro)")
    return ab_cent("§ 10 Abs. 1 Nr. 3 Satz 4 EStG (reduction rounded down to the cent)")


def sick_pay_share(c: Calc, contributions: Euro) -> Euro:
    """4 % of contributions that give a claim to sick pay; for a net refund the share is refunded as well."""
    rate = c.param_number("provisions.health_insurance_sick_pay_reduction")
    rounding = _reduction_rounding(c)
    if contributions < ZERO:
        return ZERO - fraction_of(ZERO - contributions, rate, _PERCENT, rounding)
    return fraction_of(contributions, rate, _PERCENT, rounding)


def basic_part(
    c: Calc,
    *,
    health: Euro,
    with_sick_pay: Euro,
    care: Euro,
    subsidy: Euro = ZERO,
    refunds: Euro = ZERO,
    refunds_with_sick_pay: Euro = ZERO,
) -> Basic:
    """Contributions minus subsidies (at most down to zero) and refunds; the share for sick pay is taken from
    what is left of the contributions with a claim to sick pay (BMF 24.05.2017, Rz. 101).

    The answers do not say which contributions a subsidy belongs to: it is counted against the health
    insurance without sick pay first, then with sick pay, then against the care insurance.
    """
    without = health - with_sick_pay
    from_without = min(without, subsidy)
    from_with = min(with_sick_pay, subsidy - from_without)
    from_care = min(care, subsidy - from_without - from_with)
    left = health + care - from_without - from_with - from_care - refunds
    share = sick_pay_share(c, with_sick_pay - from_with - refunds_with_sick_pay)
    return Basic(left - share, share)


def prepayment_excess(c: Calc, tid: str) -> Euro:
    """Contributions for later years beyond three times the contributions of this year (Nr. 3 Satz 5).

    They count in the year they are paid for. Health and care insurance are compared separately
    (BMF 24.05.2017, Rz. 136 to 149).
    """
    if not c.flag(f"tp.{tid}.insurance_prepaid", False):
        return ZERO
    factor = c.param_number("provisions.prepayment_limit_factor")
    result = ZERO
    for prepaid_key, annual_key in (
        (f"tp.{tid}.insurance_prepaid_health", f"tp.{tid}.insurance_annual_health"),
        (f"tp.{tid}.insurance_prepaid_care", f"tp.{tid}.insurance_annual_care"),
    ):
        prepaid = paid(c, prepaid_key)
        if prepaid > ZERO:
            annual = c.amount(annual_key)
            limit = annual.mal(factor, ab_cent("§ 10 Abs. 1 Nr. 3 Satz 5 EStG (three times, exact)"))
            result = result + max(ZERO, prepaid - limit)
    return result


def own_statutory(c: Calc, tid: str, later: Euro = ZERO) -> Basic:
    """Statutory health and care insurance paid by oneself; `later` belongs to other years (Satz 5)."""
    health = paid(c, f"tp.{tid}.statutory_health_paid")
    care = paid(c, f"tp.{tid}.statutory_care_paid")
    refunds = paid(c, f"tp.{tid}.statutory_refunds")
    subsidy = paid(c, f"tp.{tid}.statutory_subsidy")
    claim = c.text(f"tp.{tid}.statutory_sick_pay") if health > ZERO else "none"
    if claim not in ("none", "all", "part"):
        raise c.unsupported("unknown_choice", "Unknown answer on sick pay", f"tp.{tid}.statutory_sick_pay")
    with_sick_pay = {
        "none": lambda: ZERO,
        "all": lambda: health,
        "part": lambda: part_of(c, f"tp.{tid}.statutory_health_with_sick_pay", health),
    }[claim]()
    refunded = ZERO if claim == "none" else part_of(c, f"tp.{tid}.statutory_refunds_with_sick_pay", refunds)
    if later > health + care:
        raise c.unsupported(
            "prepayment_too_high",
            "More was prepaid for later years than paid in total (§ 10 Abs. 1 Nr. 3 Satz 5 EStG)",
            f"tp.{tid}.insurance_prepaid_health",
        )
    from_health = min(health, later)
    health = health - from_health
    return basic_part(
        c,
        health=health,
        with_sick_pay=min(with_sick_pay, health),
        care=care - (later - from_health),
        subsidy=subsidy,
        refunds=refunds,
        refunds_with_sick_pay=refunded,
    )


def _foreign(c: Calc, tid: str) -> tuple[Basic, Euro]:
    """Basic part and additional cover of a foreign insurance; both zero where nothing may be deducted.

    § 10 Abs. 2 Satz 1 Nr. 2: insurers from the EU or EEA or licensed in Germany, and social insurers
    anywhere.
    Nr. 1: nothing that belongs to tax-free income, except wages from the EU, the EEA or Switzerland that
    a treaty exempts and for which the other state gives no relief.
    """
    nothing = Basic(ZERO, ZERO), ZERO
    health = paid(c, f"tp.{tid}.foreign_health")
    care = paid(c, f"tp.{tid}.foreign_care")
    refunds = paid(c, f"tp.{tid}.foreign_refunds")
    extra = paid(c, f"tp.{tid}.foreign_extra")
    insurer_key = f"tp.{tid}.foreign_insurer"
    if not c.has_fact(insurer_key) and health + care + refunds + extra == ZERO:
        return nothing
    insurer = c.text(insurer_key)
    if insurer == "global":
        raise c.unsupported(
            "foreign_global_contribution",
            "One contribution for all branches of social insurance: the split is published per state and "
            "year (BMF 24.05.2017, Rz. 205)",
            insurer_key,
        )
    if insurer in ("other", "nobody"):
        return nothing
    if insurer not in ("social", "private_eu"):
        raise c.unsupported("unknown_choice", "Unknown kind of foreign insurer", insurer_key)
    link_key = f"tp.{tid}.foreign_insurance_tax_free"
    link = c.text(link_key)
    if link == "partly":
        raise c.unsupported(
            "contributions_partly_tax_free",
            "Contributions on income that is partly tax-free have to be divided "
            "(§ 10 Abs. 2 Satz 1 Nr. 1 EStG)",
            link_key,
        )
    if link == "other":
        return nothing
    if link not in ("no", "eu"):
        raise c.unsupported("unknown_choice", "Unknown link to tax-free income", link_key)
    without = part_of(c, f"tp.{tid}.foreign_health_without_sick_pay", health)
    refunds_without = part_of(c, f"tp.{tid}.foreign_refunds_without_sick_pay", refunds)
    basic = basic_part(
        c,
        health=health,
        with_sick_pay=health - without,
        care=care,
        refunds=refunds,
        refunds_with_sick_pay=refunds - refunds_without,
    )
    return basic, extra


def foreign_sick_pay_share(c: Calc, tid: str) -> Euro:
    return _foreign(c, tid)[0].sick_pay_share


@node("foreign_health_provisions", entity="taxpayer", citation="§ 10 Abs. 1 Nr. 3, Abs. 2 Satz 1 EStG")
def foreign_health_provisions(c: Calc) -> Euro:
    """Basic health and care insurance with a foreign insurer, minus refunds and the share for sick pay."""
    return _foreign(c, c.entity_id)[0].net


def child_policy(c: Calc, cid: str) -> str:
    key = f"child.{cid}.insurance_policy"
    policy = c.text(key, "none")
    if policy not in ("none", "mine", "other_parent", "own", "mixed", "foreign"):
        raise c.unsupported("unknown_choice", "Unknown policy holder of the child", key)
    return policy


def has_claim(c: Calc, cid: str) -> bool:
    """Child allowance or child benefit for at least one month."""
    return bool(c.assessment.links_of_child(cid)) and c.get("child_months", cid) > 0


def _child_basic(c: Calc, cid: str) -> Euro:
    policy = child_policy(c, cid)
    if policy == "none":
        return ZERO
    prefix = f"child.{cid}"
    result = ZERO
    if policy in _OWN_POLICY or (policy == "other_parent" and has_claim(c, cid)):
        result = (
            paid(c, f"{prefix}.insurance_health")
            + paid(c, f"{prefix}.insurance_care")
            - paid(c, f"{prefix}.insurance_refunds")
        )
    if not has_claim(c, cid):
        return result
    if policy in _CHILDS_POLICY:
        health = paid(c, f"{prefix}.own_insurance_health")
        refunds = paid(c, f"{prefix}.own_insurance_refunds")
        with_sick_pay = paid(c, f"{prefix}.own_insurance_sick_pay")
        refunded = paid(c, f"{prefix}.own_insurance_refunds_sick_pay")
        for key, part, whole in (
            ("own_insurance_sick_pay", with_sick_pay, health),
            ("own_insurance_refunds_sick_pay", refunded, refunds),
        ):
            if part > whole:
                raise c.unsupported(
                    "insurance_part_too_high", f"{prefix}.{key} is more than {whole}", f"{prefix}.{key}"
                )
        result = (
            result
            + basic_part(
                c,
                health=health,
                with_sick_pay=with_sick_pay,
                care=paid(c, f"{prefix}.own_insurance_care"),
                subsidy=paid(c, f"{prefix}.own_insurance_subsidy"),
                refunds=refunds,
                refunds_with_sick_pay=refunded,
            ).net
        )
    if policy in ("foreign", "mixed"):
        health = paid(c, f"{prefix}.foreign_insurance_health")
        with_sick_pay = part_of(c, f"{prefix}.foreign_insurance_sick_pay", health)
        result = result + basic_part(c, health=health, with_sick_pay=with_sick_pay, care=ZERO).net
    return result


@node("dependants_health_provisions", citation="§ 10 Abs. 1 Nr. 3 Satz 1 bis 3 EStG")
def dependants_health_provisions(c: Calc) -> Euro:
    """Basic health and care insurance of children and other insured persons.

    As the policy holder the taxpayer deducts the contributions whoever is insured (BMF 24.05.2017, Rz. 81).
    The contributions of a child that is the policy holder itself (Satz 2), or for whom the other parent is
    (Satz 3), count if the taxpayer bore them and there is a claim to child allowance or child benefit.
    """
    children = total(_child_basic(c, cid) for cid in c.assessment.child_ids())
    others = paid(c, "hh.others_health") + paid(c, "hh.others_care") - paid(c, "hh.others_refunds")
    return children + others


def dependants_extra(c: Calc) -> Euro:
    """Cover beyond the basic insurance (Nr. 3a) for persons insured in a policy of the taxpayer."""
    return paid(c, "hh.others_extra") + total(
        paid(c, f"child.{cid}.insurance_extra")
        for cid in c.assessment.child_ids()
        if child_policy(c, cid) in _OWN_POLICY
    )


@node("further_insurance", entity="taxpayer", citation="§ 10 Abs. 1 Nr. 3a EStG")
def further_insurance(c: Calc) -> Euro:
    """Own insurance of Nr. 3a apart from the unemployment insurance on the wage certificate.

    Contracts from before 2005: pension insurance with a lump sum option and endowment insurance count with
    88 %
    (§ 10 Abs. 1 Nr. 2 Buchst. b Satz 2 EStG as of 31.12.2004), pension insurance without the option in full.
    """
    tid = c.entity_id
    result = total(
        paid(c, f"tp.{tid}.{name}")
        for name in (
            "other_insurance",
            "extra_statutory_health",
            "extra_private_health",
            "disability_insurance",
            "private_unemployment_insurance",
        )
    )
    result = result + _foreign(c, tid)[1]
    if c.flag(f"tp.{tid}.old_life_insurance", False):
        rate = prozent(c.param_number("provisions.old_endowment_rate"))
        result = (
            result
            + paid(c, f"tp.{tid}.old_endowment_insurance").mal(rate, ab_cent("88 % (cents cut off)"))
            + paid(c, f"tp.{tid}.old_pension_insurance")
        )
    return result
