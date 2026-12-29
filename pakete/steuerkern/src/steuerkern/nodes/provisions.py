"""Provision expenses (Vorsorgeaufwendungen): pension, basic health and other insurance, § 10 EStG."""

from __future__ import annotations

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent, prozent
from steuerkern.nodes._common import JOINT_FACTOR, ZERO, is_joint, total
from steuerkern.nodes._residence import limited_liability
from steuerkern.nodes.insurance import (
    Basic,
    dependants_extra,
    foreign_sick_pay_share,
    own_statutory,
    paid,
    prepayment_excess,
    sick_pay_share,
)


def _sources(c: Calc, taxpayer_id: str) -> list[str]:
    return c.assessment.sources_of(taxpayer_id, "employment")


def _exempt_reduction(c: Calc, taxpayer_id: str) -> Euro:
    """Fictitious total contribution to the general pension insurance on wages with a pension of their own.

    § 10 Abs. 3 Satz 3 EStG cuts the cap by the total contribution (employer and employee share) that would
    arise
    on the wages that justify the claim: Nr. 1 Buchst. a for civil servants, judges, professional soldiers and
    similar, Buchst. b for employees outside the statutory pension insurance who were promised a pension
    in connection with the job (managing shareholders, board members; BMF 24.05.2017, Rz. 66 to 68). The
    wages are taken up to the assessment ceiling of the general pension insurance (Rz. 62, 63). Wages without
    current work do not count, nor do pensions. With several employers the wages of that job are asked for.
    """
    exempt = c.flag(f"tp.{taxpayer_id}.civil_servant", False)
    status = c.text(f"tp.{taxpayer_id}.pension_exempt", "none")
    if status not in ("none", "managing", "other"):
        raise c.unsupported("unknown_choice", "Unknown status", f"tp.{taxpayer_id}.pension_exempt")
    if not exempt and status != "none":
        exempt = c.flag(f"tp.{taxpayer_id}.pension_from_job")
    if not exempt:
        return ZERO
    if len(_sources(c, taxpayer_id)) > 1:
        wages = c.amount(f"tp.{taxpayer_id}.pension_exempt_wages")
    else:
        wages = c.get("wages", taxpayer_id) - paid(c, f"tp.{taxpayer_id}.inactive_wages")
    basis = max(ZERO, min(wages, c.param_amount("provisions.pension_assessment_ceiling")))
    return basis.mal(
        prozent(c.param_number("provisions.pension_contribution_rate")),
        ab_cent("§ 10 Abs. 3 Satz 3 EStG (no rounding stated, cents kept)"),
    )


@node("pension_provisions", citation="§ 10 Abs. 1 Nr. 2, Abs. 3 EStG")
def pension_provisions(c: Calc) -> Euro:
    """Old-age provision: contributions of employee and employer, occupational schemes, voluntary
    contributions
    and basic pension, minus refunds and subsidies, up to the cap.

    The cap is doubled for joint filing and cut for people with a pension of their own (Satz 3, see
    `_exempt_reduction`). The tax-free employer share (line 22) is deducted from the capped amount
    (§ 10 Abs. 3 Satz 5), so it is neutral as long as the cap is not reached. Refunds above the contributions
    leave nothing to deduct; the rest is corrected in the year of the payment (BMF 24.05.2017, Rz. 203).
    """
    contributions = ZERO
    employer = ZERO
    for tid in c.assessment.taxpayer_ids():
        contributions = (
            contributions
            + (ZERO if limited_liability(c) else c.amount(f"tp.{tid}.basic_pension_contributions", ZERO))
            + paid(c, f"tp.{tid}.occupational_scheme")
            + paid(c, f"tp.{tid}.voluntary_pension_contributions")
            - paid(c, f"tp.{tid}.pension_refunds")
        )
        for sid in _sources(c, tid):
            contributions = contributions + c.amount(f"src.{sid}.pension_employee", ZERO)
            share = c.amount(f"src.{sid}.pension_employer", ZERO)
            contributions = contributions + share
            employer = employer + share
    cap = c.param_amount("provisions.pension_contributions_max")
    if is_joint(c):
        cap = Euro.gerundet(cap.betrag * JOINT_FACTOR, ab_cent("§ 10 Abs. 3 Satz 2 EStG (doubling is exact)"))
    for tid in c.assessment.taxpayer_ids():
        cap = cap - _exempt_reduction(c, tid)
    return max(ZERO, min(contributions, max(ZERO, cap)) - employer)


_STATUTORY = "employer_subsidy_statutory"
_PRIVATE = "employer_subsidy_private"
_CARE = "employer_subsidy_care"


def _employer_subsidy(c: Calc, sid: str, name: str) -> Euro:
    """Tax-free employer subsidy on the wage certificate, Nr. 24 a (statutory), b (private), c (care)."""
    if not c.flag(f"src.{sid}.employer_subsidy", False):
        return ZERO
    return paid(c, f"src.{sid}.{name}")


def _own_basic(c: Calc, tid: str) -> Basic:
    """All own basic contributions in Germany: certificates, private and self-paid statutory insurance.

    The share for sick pay is 4 % of the contributions that are left after subsidies and refunds
    (BMF 24.05.2017, Rz. 101). A refund counts against the statutory insurance of the certificates with sick
    pay if there is one and no private insurance; it is asked in one sum.
    """
    private = paid(c, f"tp.{tid}.private_basic_health")
    refunds = c.amount(f"tp.{tid}.health_refunds", ZERO)
    to_assign = refunds if private == ZERO else ZERO
    net, share, subsidised = ZERO, ZERO, ZERO
    care_and_private = private
    for sid in _sources(c, tid):
        subsidy = _employer_subsidy(c, sid, _STATUTORY)
        health = max(ZERO, c.amount(f"src.{sid}.health_employee", ZERO) - subsidy)
        if health > ZERO and c.flag(f"src.{sid}.health_sick_pay"):
            refunded = min(health, to_assign)
            to_assign = to_assign - refunded
            share = share + sick_pay_share(c, health - refunded)
        net = net + health
        care_and_private = care_and_private + c.amount(f"src.{sid}.care_employee", ZERO)
        subsidised = subsidised + _employer_subsidy(c, sid, _PRIVATE) + _employer_subsidy(c, sid, _CARE)
    subsidised = subsidised + paid(c, f"tp.{tid}.private_subsidy")
    later = prepayment_excess(c, tid)
    from_private = min(private, later)
    net = net + max(ZERO, care_and_private - from_private - subsidised) - share - refunds
    statutory = own_statutory(c, tid, later - from_private)
    return Basic(net + statutory.net, share + statutory.sick_pay_share)


@node("basic_health_provisions", entity="taxpayer", citation="§ 10 Abs. 1 Nr. 3 EStG")
def basic_health_provisions(c: Calc) -> Euro:
    """Own basic health and long-term care contributions minus subsidies and refunds.

    Statutory health contributions are reduced by 4 % if they give a claim to sick pay (§ 10 Abs. 1 Nr. 3
    Buchst. a Satz 4). The reduction is rounded down to a full euro (parameter
    `provisions.health_sick_pay_reduction_rounding` = 0 decimal places, administrative practice observed in
    assessment notices, unchecked) or to the cent (2); other values are NotSupported.
    A negative result is a refund larger than the contributions, see `excess_health_refund`.
    """
    return _own_basic(c, c.entity_id).net + c.get("foreign_health_provisions")


@node("sick_pay_contributions", entity="taxpayer", citation="§ 10 Abs. 1 Nr. 3 Satz 4, Nr. 3a EStG")
def sick_pay_contributions(c: Calc) -> Euro:
    """The 4 % of own health contributions that pay for sick pay: no basic insurance, but Nr. 3a (Rz. 121)."""
    return _own_basic(c, c.entity_id).sick_pay_share + foreign_sick_pay_share(c, c.entity_id)


def _basic_sum(c: Calc) -> Euro:
    own = total(c.get("basic_health_provisions", tid) for tid in c.assessment.taxpayer_ids())
    return own + c.get("dependants_health_provisions")


@node("excess_health_refund", citation="§ 10 Abs. 4b Satz 2, 3 EStG")
def excess_health_refund(c: Calc) -> Euro:
    """Refunds of basic health and care insurance above the contributions of the year, added to the income.

    They are first offset within Nr. 3, for spouses assessed jointly across both (§ 26b).
    """
    if limited_liability(c):
        return ZERO  # § 50 Abs. 1 Satz 4 EStG excludes § 10 Abs. 4b
    return max(ZERO, ZERO - _basic_sum(c))


def _has_health_cost_support(c: Calc, tid: str) -> bool:
    """Whether the reduced cap of § 10 Abs. 4 Satz 2 EStG applies to the taxpayer.

    The fact `tp.<id>.health_cost_support` decides if present (Beihilfe, employer subsidy, social
    security contributions paid by third parties). Without it, statutory health contributions on a wage
    statement (`src.<id>.health_employee` > 0) stand for the employer subsidy. Otherwise the node is
    incomplete: an employment source alone says nothing about the subsidy. A civil servant has the claim to
    Beihilfe by status. A tax-free subsidy of the employer, the pension insurance or others settles it as
    well (Satz 2, § 3 Nr. 14, 57 and 62).
    """
    if paid(c, f"tp.{tid}.statutory_subsidy") + paid(c, f"tp.{tid}.private_subsidy") > ZERO or any(
        _employer_subsidy(c, sid, name) > ZERO
        for sid in _sources(c, tid)
        for name in (_STATUTORY, _PRIVATE, _CARE)
    ):
        return True
    key = f"tp.{tid}.health_cost_support"
    if c.has_fact(key):
        return c.flag(key)
    if c.flag(f"tp.{tid}.civil_servant", False):
        return True  # Beihilfe: claim to reimbursement of health costs without own expense
    if any(c.amount(f"src.{sid}.health_employee", ZERO) > ZERO for sid in _sources(c, tid)):
        return True
    return c.flag(key)


@node("other_provisions", citation="§ 10 Abs. 1 Nr. 3, 3a, Abs. 4 EStG")
def other_provisions(c: Calc) -> Euro:
    """Basic health insurance plus other insurance (Nr. 3a) within the cap of Abs. 4.

    Cap per taxpayer: 1,900 EUR for taxpayers who have a claim to reimbursement or assumption of health
    costs without own expense or whose health insurance is subsidised tax-free (Abs. 4 Satz 2), else
    2,800 EUR (see `_has_health_cost_support`); for joint filing the sum of both caps (Satz 3). Basic health
    insurance is always deducted in full (Satz 4); Nr. 3a (unemployment insurance, liability, accident
    and similar, also the 4 % for sick pay, BMF 24.05.2017, Rz. 121) only up to the cap that
    Nr. 3 leaves free.
    """
    basic = max(ZERO, _basic_sum(c))
    other = dependants_extra(c)
    cap = ZERO
    for tid in c.assessment.taxpayer_ids():
        other = other + c.get("further_insurance", tid) + c.get("sick_pay_contributions", tid)
        for sid in _sources(c, tid):
            other = other + c.amount(f"src.{sid}.unemployment_employee", ZERO)
    if other <= ZERO:
        return basic  # Satz 4: in full whatever the cap is, so nobody has to be asked for it
    for tid in c.assessment.taxpayer_ids():
        key = (
            "other_provisions_cap_reduced"
            if _has_health_cost_support(c, tid)
            else "other_provisions_cap_full"
        )
        cap = cap + c.param_amount(f"provisions.{key}")
    if basic >= cap:
        return basic
    return min(cap, basic + other)
