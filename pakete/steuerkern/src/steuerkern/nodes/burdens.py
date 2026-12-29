"""Extraordinary burdens: § 33 (reasonable burden), § 33a Abs. 1 to 3, § 33b EStG."""

from __future__ import annotations

from decimal import Decimal

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent, auf_euro, geteilt_durch
from steuerkern.nodes._common import (
    ZERO,
    children_with_claim,
    expenses_halved,
    fraction_of,
    is_joint,
    months_fact,
    series,
    table,
    total,
    uses_splitting,
    whole_number,
)
from steuerkern.nodes._country import child_amount_share, country_group_share
from steuerkern.nodes._residence import limited_liability
from steuerkern.nodes.other_burdens import care_choice, single_costs_chosen
from steuerkern.nodes.support_limit import affordable_support

_PERCENT = 100  # unit conversion of the percentage rates
_HALF = 2  # § 33b Abs. 5 Satz 2, § 33a Abs. 2 Satz 4 EStG: default split between the parents
_MONTHS = 12  # months of a year
_MAX_SHARING = 1000  # upper bound of persons sharing a care lump sum (plausibility only)
_MAX_SUPPORTED_PERSONS = 10  # upper bound of supported persons listed (plausibility only)


@node("children_for_reasonable_burden", citation="§ 33 Abs. 3 Satz 1 Nr. 2, 3 EStG")
def children_for_reasonable_burden(c: Calc) -> int:
    """Number of children with an allowance or child benefit claim.

    A child counts when it is linked to a taxpayer and has months with child status (child_months > 0).
    """
    return len(children_with_claim(c))


@node("reasonable_burden", citation="§ 33 Abs. 3 EStG; BFH 19.01.2017 VI R 75/14; rounded down to cents")
def reasonable_burden(c: Calc) -> Euro:
    """Zumutbare Belastung, computed in steps: each band of the total income at its own rate.

    The tariff row is chosen by the number of children (3 or more, 1 or 2) and otherwise by splitting
    (joint filing) or basic tariff. The amount is rounded down to cents in the taxpayer's favour.
    """
    first, second = series(c, "burdens.reasonable_burden_income_thresholds")
    rates = table(c, "burdens.reasonable_burden_rates")
    count = c.get("children_for_reasonable_burden")
    if count >= c.param_number("burdens.reasonable_burden_many_children_count"):
        row = "three_or_more_children"
    elif count >= 1:
        row = "one_or_two_children"
    else:
        row = "no_children_splitting" if uses_splitting(c) else "no_children_basic"
    low, middle, high = rates[row]
    income = max(ZERO, c.get("total_income")).betrag
    bands = (
        min(income, first),
        max(Decimal(0), min(income, second) - first),
        max(Decimal(0), income - second),
    )
    percent = bands[0] * low + bands[1] * middle + bands[2] * high
    return Euro.gerundet(geteilt_durch(percent, _PERCENT), ab_cent("§ 33 Abs. 3 EStG (BFH VI R 75/14)"))


def _person_lump_sum(c: Calc, prefix: str) -> Euro:
    """Disability lump sum of a person (`tp.<id>` or `child.<id>`) by GdB or helpless/blind marks."""
    if c.flag(f"{prefix}.disability_helpless_or_blind", False):
        return c.param_amount("burdens.disability_lump_sum_helpless_blind")
    degree = c.number(f"{prefix}.disability_degree", Decimal(0))
    if degree == 0:
        return ZERO
    lump_sums = table(c, "burdens.disability_lump_sums")
    # The valid degrees are the keys of the table (20 to 100 in steps of ten, § 33b Abs. 3 Satz 3 EStG).
    if degree != degree.to_integral_value() or str(int(degree)) not in lump_sums:
        raise c.unsupported(
            "disability_degree_invalid",
            f"{prefix}.disability_degree is not a valid degree of disability "
            f"(valid: {', '.join(lump_sums)}; § 152 Abs. 1 Satz 4 SGB IX)",
            f"{prefix}.disability_degree",
        )
    return Euro(lump_sums[str(int(degree))])


def _person_travel_lump_sum(c: Calc, prefix: str) -> Euro:
    """Travel lump sum of a person: 4,500 for aG, Bl, TBl, H; 900 for GdB 80, or 70 with G (§ 33 Abs. 2a)."""
    degree = c.number(f"{prefix}.disability_degree", Decimal(0))
    if c.flag(f"{prefix}.disability_helpless_or_blind", False) or c.flag(
        f"{prefix}.disability_mark_ag", False
    ):
        return c.param_amount("burdens.disability_travel_lump_sum_severe")
    minimum = c.param_number("burdens.disability_travel_min_degree")
    minimum_with_g = c.param_number("burdens.disability_travel_min_degree_with_mark_g")
    if degree >= minimum or (degree >= minimum_with_g and c.flag(f"{prefix}.disability_mark_g", False)):
        return c.param_amount("burdens.disability_travel_lump_sum")
    return ZERO


def _agreed_percent(c: Calc, child_id: str, taxpayer_id: str, name: str) -> Decimal | None:
    """The split between two parents who each have half, if they jointly applied for another one."""
    key = f"link.{child_id}.{taxpayer_id}.{name}"
    if is_joint(c) or c.get("child_allowance_share", child_id) != 1 or not c.has_fact(key):
        return None
    return Decimal(whole_number(c, key, _PERCENT, required=True))


def _child_part(c: Calc, child_id: str, amount: Euro, *, claimed: bool, split: str) -> Euro:
    """The part of a child's lump sum that falls to this taxpayer (§ 33b Abs. 5 Satz 2, 3).

    `claimed`: the answer whether the parent claims it. Each parent gets half or the agreed part (`split`,
    percent), or the whole amount if the other parent has no claim (share 2) or the child allowance was
    transferred to this parent (Satz 2; BMF 28.06.2013). Joint filing: the couple gets the whole
    amount, divided evenly if the child is linked to both spouses.
    """
    links = [link for link in c.assessment.links_of_child(child_id) if link.taxpayer_id == c.entity_id]
    if not links or c.get("child_months", child_id) == 0 or amount == ZERO:
        return ZERO
    if not claimed:
        return ZERO
    if c.flag(f"child.{child_id}.abroad", False):
        raise c.unsupported(
            "child_abroad_disability",
            f"Child {child_id}: the disability lump sum of a child living abroad (§ 33b Abs. 5 EStG) is not "
            "supported yet",
            f"child.{child_id}.abroad",
        )
    percent = _agreed_percent(c, child_id, c.entity_id, split)
    if percent is not None:
        return fraction_of(amount, percent, _PERCENT, ab_cent("§ 33b Abs. 5 Satz 3 EStG (agreed split)"))
    share = _HALF if c.get("child_transfer_months", child_id) else c.get("child_allowance_share", child_id)
    recipients = len(c.assessment.links_of_child(child_id)) if is_joint(c) else 1
    return fraction_of(amount, share, _HALF * recipients, ab_cent("§ 33b Abs. 5 Satz 2 EStG (half each)"))


def _disability_claimed(c: Calc, child_id: str, amount: Euro) -> bool:
    """The transfer is a claim of the parent: without the fact it is unknown whether it is made."""
    linked = any(link.taxpayer_id == c.entity_id for link in c.assessment.links_of_child(child_id))
    if amount == ZERO or not linked or c.get("child_months", child_id) == 0:
        return False
    return c.flag(f"link.{child_id}.{c.entity_id}.disability_allowance_transfer")


@node("disability_lump_sum", entity="taxpayer", citation="§ 33b Abs. 1 to 3 EStG")
def disability_lump_sum(c: Calc) -> Euro:
    """Disability lump sum of the taxpayer: 7,400 for helpless or blind, otherwise by GdB 20 to 100.

    0 if the person claims the single costs instead (Abs. 1 Satz 2).
    """
    amount = _person_lump_sum(c, f"tp.{c.entity_id}")
    return ZERO if amount == ZERO or single_costs_chosen(c, c.entity_id) else amount


@node("child_disability_transfer", entity="taxpayer", citation="§ 33b Abs. 5 EStG")
def child_disability_transfer(c: Calc) -> Euro:
    """Disability lump sums of children, transferred to the parents with an allowance or benefit claim.

    Half to each parent or the agreed split (`disability_share_percent`), the whole amount if the other
    parent has no claim or for joint filing.
    """
    result = ZERO
    for cid in c.assessment.child_ids():
        amount = _person_lump_sum(c, f"child.{cid}")
        claimed = _disability_claimed(c, cid, amount)
        result = result + _child_part(c, cid, amount, claimed=claimed, split="disability_share_percent")
    return result


@node("child_survivors_transfer", entity="taxpayer", citation="§ 33b Abs. 4, 5 EStG")
def child_survivors_transfer(c: Calc) -> Euro:
    """Survivors lump sums of children, transferred and split like the disability lump sum.

    Spouses assessed jointly get the whole amount as soon as one of them claims it.
    """
    amount = c.param_amount("burdens.survivors_lump_sum")
    result = ZERO
    for cid in c.assessment.child_ids():
        claimed = any(
            c.flag(f"link.{cid}.{link.taxpayer_id}.survivors_allowance_transfer", False)
            for link in c.assessment.links_of_child(cid)
        )
        result = result + _child_part(c, cid, amount, claimed=claimed, split="disability_share_percent")
    return result


@node("care_lump_sum", entity="taxpayer", citation="§ 33b Abs. 6 EStG")
def care_lump_sum(c: Calc) -> Euro:
    """Care lump sum, 0 if the care costs of the same person are claimed instead (Satz 1)."""
    claim = c.get("care_lump_sum_claim")
    if claim > ZERO and c.amount("hh.care_others_costs", ZERO) > ZERO and care_choice(c) == "costs":
        return ZERO
    return claim


@node("care_lump_sum_claim", entity="taxpayer", citation="§ 33b Abs. 6 EStG")
def care_lump_sum_claim(c: Calc) -> Euro:
    """Care lump sum for caring for a person at home, by care grade, divided among the carers.

    Grade 1 gets nothing; grade 2 gets 600, 3 gets 1,100, 4 and 5 get 1,800. A helpless person (mark H) gives
    1,800 with any grade or none, not in addition to the amount by grade.
    """
    tid = c.entity_id
    lump_sums = table(c, "burdens.care_lump_sums")
    grade = whole_number(c, f"tp.{tid}.care_grade", max(int(key) for key in lump_sums))
    sharing = whole_number(c, f"tp.{tid}.care_persons_sharing", _MAX_SHARING, default=1)
    helpless = c.flag(f"tp.{tid}.care_mark_h", False)
    if grade == 0 and not helpless:
        return ZERO
    if sharing < 1:
        raise c.unsupported(
            "number_out_of_range",
            f"tp.{tid}.care_persons_sharing must be at least 1",
            f"tp.{tid}.care_persons_sharing",
        )
    amount = c.param("burdens.care_lump_sum_helpless") if helpless else lump_sums.get(str(grade))
    if amount is None:
        return ZERO
    return fraction_of(Euro(amount), 1, sharing, ab_cent("§ 33b Abs. 6 Satz 4 EStG (divided by heads)"))


@node("disability_travel_lump_sum", entity="taxpayer", citation="§ 33 Abs. 2a EStG")
def disability_travel_lump_sum(c: Calc) -> Euro:
    """Travel lump sum of the taxpayer plus the share of transferred children's lump sums.

    It enters the costs of § 33 and is reduced by the reasonable burden together with them (Satz 7).
    """
    tid = c.entity_id
    own = _person_travel_lump_sum(c, f"tp.{tid}")
    children = ZERO
    for cid in c.assessment.child_ids():
        amount = _person_travel_lump_sum(c, f"child.{cid}")
        claimed = _disability_claimed(c, cid, amount)
        children = children + _child_part(c, cid, amount, claimed=claimed, split="travel_share_percent")
    return own + children


@node("illness_burden", citation="§ 33 Abs. 1, 2a, 3 EStG")
def illness_burden(c: Calc) -> Euro:
    """All costs under § 33 (node `burden_costs`) above the reasonable burden."""
    return max(ZERO, c.get("burden_costs") - c.get("reasonable_burden"))


@node("education_allowance", citation="§ 33a Abs. 2, 3 EStG")
def education_allowance(c: Calc) -> Euro:
    """Training allowance for an adult child living away, 1,200 EUR per year, 1/12 per month.

    The months are the claimed away months, at most the months in which the child is of age and has
    child status through education. Half for each parent or the agreed split (`education_share_percent`,
    Abs. 2 Satz 5), the whole amount for joint filing or when the other parent has no claim (share 2).
    """
    yearly = c.param_amount("burdens.training_allowance")
    result = ZERO
    for cid in c.assessment.child_ids():
        away = whole_number(c, f"child.{cid}.education_away_months", _MONTHS)
        if away == 0 or not c.assessment.links_of_child(cid):
            continue
        months = min(away, c.get("child_education_months", cid))
        share = c.get("child_allowance_share", cid)
        reduced = yearly.mal(
            child_amount_share(c, cid, eu_full=True),
            ab_cent("§ 33a Abs. 2 Satz 2 EStG (country group, cut to the cent)"),
        )
        percent = _agreed_percent(
            c, cid, c.assessment.links_of_child(cid)[0].taxpayer_id, "education_share_percent"
        )
        numerator, parts = (months * share, _HALF) if percent is None else (months * percent, _PERCENT)
        result = result + fraction_of(
            reduced, numerator, _MONTHS * parts, ab_cent("§ 33a Abs. 3 EStG (1/12 per month)")
        )
    return result


@node("survivors_lump_sum", entity="taxpayer", citation="§ 33b Abs. 4 EStG")
def survivors_lump_sum(c: Calc) -> Euro:
    """Survivors lump sum (370 EUR) for ongoing survivors' benefits (fact `survivors_pension`).

    The conditions on the kind of benefit (Nr. 1 to 3) are part of the question.
    """
    if c.flag(f"tp.{c.entity_id}.survivors_pension", False):
        return c.param_amount("burdens.survivors_lump_sum")
    return ZERO


def _non_negative(c: Calc, key: str) -> Euro:
    amount = c.amount(key, ZERO)
    if amount < ZERO:
        raise c.unsupported("negative_amount", f"{key} must not be negative", key)
    return amount


def _support_person(c: Calc, number: int) -> tuple[Euro, Euro]:
    """Own payments for supported person `number` and the part of them that is deductible.

    Cap = basic allowance + contributions for the person's basic health and care insurance, reduced by
    1/12 for every month without support (rounded up to full euros, Abs. 3 Satz 1). Own income and benefits
    of the support months above 624 EUR and training aid reduce it (Abs. 1 Satz 5). The 624 EUR are an
    amount named in Abs. 1, so Abs. 3 Satz 1 reduces them by month too. Several payers split the result by
    their share of all payments (Abs. 1 Satz 7).
    """
    key = f"hh.support_{number}_"
    if expenses_halved(c):
        raise c.unsupported(
            "support_halved_between_spouses",
            "Support payments (§ 33a Abs. 1 EStG) with the half-each application of § 26a Abs. 2 Satz 2 EStG "
            "are not supported yet: the cap per person is not split by the statute",
            "hh.separate_expenses_halved",
        )
    paid = c.amount(key + "paid")
    if paid < ZERO:
        raise c.unsupported("negative_amount", f"{key}paid must not be negative", key + "paid")
    if not c.flag(key + "conditions_met"):
        return paid, ZERO
    months = months_fact(c, key + "months", required=True)
    insurance = _non_negative(c, key + "insurance")
    maximum = c.param_amount("burdens.support_max")
    allowance = c.param_amount("burdens.support_own_income_allowance")
    rounded_up = auf_euro("§ 33a Abs. 3 Satz 1 EStG (rounded up)")
    if c.flag(key + "abroad", False):
        state = c.text(key + "state", "")
        if not state:
            raise c.unsupported(
                "country_missing",
                f"{key}state: name the state where the supported person lives",
                key + "state",
            )
        # BMF 15.10.2025, Rn. 10 to 12 (duty to work).
        if not c.flag(key + "abroad_conditions_met"):
            return paid, ZERO
        share = country_group_share(c, state, key + "state")
        cut = ab_cent("§ 33a Abs. 1 Satz 6 EStG (country group, cut to the cent)")
        base = fraction_of(maximum, months, _MONTHS, rounded_up).mal(share, cut)
        prorated = base + fraction_of(insurance, months, _MONTHS, rounded_up)
        # BMF 15.10.2025, Rn. 36 and example 12: the 624 EUR are reduced by group and by month.
        allowance = fraction_of(allowance.mal(share, cut), months, _MONTHS, cut)
    else:
        prorated = fraction_of(maximum + insurance, months, _MONTHS, rounded_up)
        allowance = fraction_of(allowance, months, _MONTHS, rounded_up)
    own_income = max(ZERO, _non_negative(c, key + "own_income") - allowance)
    available = max(ZERO, prorated - own_income - _non_negative(c, key + "training_aid"))
    everyone = paid + _non_negative(c, key + "paid_by_others")
    if everyone == ZERO:
        return paid, ZERO
    share = fraction_of(
        available,
        paid.betrag,
        everyone.betrag,
        ab_cent("§ 33a Abs. 1 Satz 7 EStG (no rounding stated, cents kept)"),
    )
    return paid, min(paid, share)


@node("support_deduction", citation="§ 33a Abs. 1, 3 EStG")
def support_deduction(c: Calc) -> Euro:
    """Support of persons entitled to maintenance (Anlage Unterhalt), summed over the listed persons.

    `hh.support_paid` is the total of the own payments; if it is positive, `hh.support_persons` and the
    details of each person (`hh.support_<n>_*`) are required and their payments must add up to the total
    (otherwise the data contradict each other: NotSupported). A person abroad gets the country
    group (§ 33a Abs. 1 Satz 6). What the payer cannot afford is cut off (`affordable_support`).
    """
    stated = _non_negative(c, "hh.support_paid")
    count = whole_number(c, "hh.support_persons", _MAX_SUPPORTED_PERSONS, required=stated > ZERO)
    persons = [_support_person(c, number) for number in range(1, count + 1)]
    listed = total(paid for paid, _ in persons)
    if listed != stated:
        raise c.unsupported(
            "support_sum_differs",
            "hh.support_paid differs from the payments of the listed persons",
            "hh.support_paid",
        )
    return affordable_support(c, {n: part for n, (_, part) in enumerate(persons, start=1)})


@node("extraordinary_burdens", citation="§ 33, § 33a, § 33b EStG")
def extraordinary_burdens(c: Calc) -> Euro:
    """Sum of the illness burden, the lump sums, the support deduction and the training allowance.

    The travel lump sum is inside `illness_burden` and is not added a second time. 0 with limited liability
    (§ 50 Abs. 1 Satz 4 EStG).
    """
    if limited_liability(c):
        return ZERO
    lump_sums = total(
        c.get("disability_lump_sum", tid)
        + c.get("child_disability_transfer", tid)
        + c.get("care_lump_sum", tid)
        + c.get("survivors_lump_sum", tid)
        + c.get("child_survivors_transfer", tid)
        for tid in c.assessment.taxpayer_ids()
    )
    return c.get("illness_burden") + lump_sums + c.get("support_deduction") + c.get("education_allowance")
