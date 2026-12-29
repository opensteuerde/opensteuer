"""Costs under § 33 EStG besides illness: care, disability, funeral, others; the part that goes to § 35a.

Lawsuit costs (§ 33 Abs. 2 Satz 4) and diet food (Satz 3) are excluded by law; the questions say so.
"""

from __future__ import annotations

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent
from steuerkern.nodes._common import (
    MONTHS_PER_YEAR,
    ZERO,
    expenses_halved,
    fraction_of,
    months_fact,
    shared_amount,
    total,
    whole_number,
)

_MAX_DAYS = 30  # days of a month that is not counted as a whole one
_CHOICES = ("other_person", "costs", "lump_sum")


def positive_amount(c: Calc, key: str) -> Euro:
    """An optional household amount as it counts for this assessment; a negative one is refused."""
    if c.amount(key, ZERO) < ZERO:
        raise c.unsupported("negative_amount", f"{key} must not be negative", key)
    return shared_amount(c, key)


def _after_refunds(c: Calc, costs: str, *reductions: str) -> Euro:
    return max(ZERO, positive_amount(c, costs) - total(positive_amount(c, key) for key in reductions))


def single_costs_chosen(c: Calc, tid: str) -> bool:
    """Whether the person with a disability lump sum claims the single costs instead (§ 33b Abs. 1 Satz 2).

    The answer is required as soon as own care costs are entered, because one excludes the other.
    """
    key = f"tp.{tid}.disability_single_costs"
    return c.flag(key) if c.amount(f"tp.{tid}.care_own_costs", ZERO) > ZERO else c.flag(key, False)


def care_choice(c: Calc) -> str:
    """The care lump sum replaces the care costs of the same person (§ 33b Abs. 6 Satz 1)."""
    choice = c.text("hh.care_others_choice")
    if choice not in _CHOICES:
        raise c.unsupported("unknown_choice", "hh.care_others_choice: unknown value", "hh.care_others_choice")
    return choice


@node(
    "household_saving",
    entity="taxpayer",
    citation="§ 33 Abs. 1 EStG",
)
def household_saving(c: Calc) -> Euro:
    """Saving of a person in a care home who gave up the own household (Haushaltsersparnis).

    1/12 of the maximum of § 33a Abs. 1 Satz 1 for each full month and 1/360 for each further day. Each
    spouse has an own saving (BFH 04.10.2017, VI R 22/16). 0 while the own household still exists.
    """
    prefix = f"tp.{c.entity_id}."
    if c.amount(prefix + "care_own_costs", ZERO) == ZERO or not c.flag(
        prefix + "care_own_household_given_up"
    ):
        return ZERO
    months = months_fact(c, prefix + "care_own_home_months", required=True)
    days = whole_number(c, prefix + "care_own_home_days", _MAX_DAYS)
    if months == MONTHS_PER_YEAR and days:
        raise c.unsupported(
            "number_out_of_range",
            f"{prefix}care_own_home_days: twelve full months leave no further days",
            prefix + "care_own_home_days",
        )
    maximum = c.param_amount("burdens.support_max")
    per_year = c.param_number("burdens.household_saving_days_per_year")
    return fraction_of(
        maximum, months, MONTHS_PER_YEAR, ab_cent("R 33.3 Abs. 2 Satz 3 EStR (1/12, exact)")
    ) + fraction_of(maximum, days, per_year, ab_cent("R 33.3 Abs. 2 Satz 3 EStR (1/360, exact)"))


@node("own_care_costs", entity="taxpayer", citation="§ 33 Abs. 1, § 33b Abs. 1 EStG")
def own_care_costs(c: Calc) -> Euro:
    """Costs of the own care after refunds and household saving.

    0 if the person claims the disability lump sum: it covers these costs (R 33.3 Abs. 4 EStR).
    """
    prefix = f"tp.{c.entity_id}."
    for key in (prefix + "care_own_costs", prefix + "care_own_refunds"):
        if c.amount(key, ZERO) < ZERO:
            raise c.unsupported("negative_amount", f"{key} must not be negative", key)
    costs = c.amount(prefix + "care_own_costs", ZERO)
    if costs == ZERO:
        return ZERO
    if expenses_halved(c):
        raise c.unsupported(
            "care_costs_halved_between_spouses",
            "Own care costs with the joint application of § 26a Abs. 2 Satz 2 EStG are not supported yet: "
            "half of the costs of the other spouse is not known",
            "hh.separate_expenses_halved",
        )
    if c.get("disability_lump_sum") > ZERO:
        return ZERO
    return max(ZERO, costs - c.amount(prefix + "care_own_refunds", ZERO) - c.get("household_saving"))


@node("care_costs_for_others", citation="§ 33 Abs. 1, § 33b Abs. 6 Satz 1 EStG")
def care_costs_for_others(c: Calc) -> Euro:
    """Care costs paid for somebody else after refunds, without housing and food (§ 33a Abs. 1).

    0 if the care lump sum is claimed for the same person: one replaces the other.
    """
    costs = _after_refunds(c, "hh.care_others_costs", "hh.care_others_refunds")
    if costs == ZERO:
        return ZERO
    if any(c.get("care_lump_sum_claim", tid) > ZERO for tid in c.assessment.taxpayer_ids()):
        return ZERO if care_choice(c) == "lump_sum" else costs
    return costs


@node("disability_costs", citation="§ 33 Abs. 1 EStG")
def disability_costs(c: Calc) -> Euro:
    """Costs caused by a disability the lump sum does not cover (R 33b Abs. 1 EStR), such as rebuilding."""
    return _after_refunds(c, "hh.disability_costs", "hh.disability_refunds")


@node("funeral_costs", citation="§ 33 Abs. 1, 2 EStG")
def funeral_costs(c: Calc) -> Euro:
    """Funeral costs above the estate and the payments because of the death (H 33.1 - H 33.4 EStH)."""
    if c.amount("hh.funeral_costs", ZERO) == ZERO:
        return ZERO
    c.amount("hh.funeral_estate")  # required: without it the part above the estate is unknown
    return _after_refunds(c, "hh.funeral_costs", "hh.funeral_refunds", "hh.funeral_estate")


@node("other_burden_costs", citation="§ 33 Abs. 1, 2 EStG")
def other_burden_costs(c: Calc) -> Euro:
    """Other unavoidable costs after refunds, for example after a flood."""
    return _after_refunds(c, "hh.other_burden_costs", "hh.other_burden_refunds")


@node("burden_costs", citation="§ 33 Abs. 1, 2a EStG")
def burden_costs(c: Calc) -> Euro:
    """All costs under § 33 before the reasonable burden. The travel lump sums belong to them (Abs. 2a)."""
    people = c.assessment.taxpayer_ids()
    return (
        shared_amount(c, "hh.illness_costs")
        + total(c.get("disability_travel_lump_sum", tid) for tid in people)
        + total(c.get("own_care_costs", tid) for tid in people)
        + c.get("care_costs_for_others")
        + c.get("disability_costs")
        + c.get("funeral_costs")
        + c.get("other_burden_costs")
    )


def burden_services(c: Calc) -> dict[str, Euro]:
    """Costs inside the burdens that § 35a covers as well, by the kind of its three limits."""
    if not c.flag("hh.burden_services", False):
        return {"minijob": ZERO, "services": ZERO, "craftsmen": ZERO}
    found = {
        kind: positive_amount(c, f"hh.burden_{kind}_costs") for kind in ("minijob", "services", "craftsmen")
    }
    care = total(c.get("own_care_costs", tid) for tid in c.assessment.taxpayer_ids()) + c.get(
        "care_costs_for_others"
    )
    building = care + c.get("disability_costs") + c.get("other_burden_costs")
    if found["minijob"] + found["services"] > care or total(found.values()) > building:
        raise c.unsupported(
            "burden_services_above_costs",
            "The costs under hh.burden_*_costs exceed the counted costs of care, "
            "disability and other burdens that contain them",
            "hh.burden_services_costs" if found["services"] > ZERO else "hh.burden_craftsmen_costs",
        )
    return found


@node("burden_services_share", citation="§ 35a Abs. 5 Satz 1 EStG")
def burden_services_share(c: Calc) -> Euro:
    """Costs in the burdens that go to § 35a because the reasonable burden swallows them.

    The reasonable burden falls first on the costs that § 35a covers as well (BMF 09.11.2016, Rn. 32; BFH
    16.12.2020, VI R 46/18).
    """
    services = total(burden_services(c).values())
    if services == ZERO:
        return ZERO
    return min(services, c.get("reasonable_burden"), c.get("burden_costs"))
