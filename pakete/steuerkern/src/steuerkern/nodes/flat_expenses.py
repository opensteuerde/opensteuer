"""Flat expense rates for some freelancers instead of the actual expenses (EStH H 18.2; BMF 06.04.2023, BStBl
I S. 669 and 671). See docs/engine/e3k-business-leftovers.md."""

from __future__ import annotations

from decimal import Decimal

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, geteilt_durch, kaufmaennisch_cent
from steuerkern.nodes._common import ZERO, days_in_year, fraction_of, total, whole_number
from steuerkern.nodes._home_office import cash_accounting_sources, uses_flat_expenses
from steuerkern.nodes.assets import money

ACTIVITIES = ("none", "writer", "side_job", "childminder")
RECEIPTS = ("eur_revenue", "eur_revenue_tax_free", "eur_other_income")
MAX_CHILDREN = 50
MAX_WEEK_HOURS = 168
MAX_PLACE_MONTHS = 120
ROUNDING = kaufmaennisch_cent("BMF 06.04.2023: no rounding prescribed, commercial rounding to the cent")


def _activity(c: Calc, sid: str) -> str:
    activity = c.text(f"src.{sid}.eur_flat_activity", "none")
    if activity not in ACTIVITIES:
        raise c.unsupported(
            "unknown_choice",
            f"Source {sid}: unknown activity for the flat expense rates",
            f"src.{sid}.eur_flat_activity",
        )
    return activity


def _receipts(c: Calc, sid: str) -> Euro:
    return total(money(c, f"src.{sid}.{name}") for name in RECEIPTS)


def _capped(c: Calc, sid: str, kind: str) -> Euro:
    """Percentage of the receipts; the cap counts once a year for all activities of this kind."""
    percent = c.param_number(f"business.flat_{kind}_percent")
    left = c.param_amount(f"business.flat_{kind}_cap")
    owner = next(s.taxpayer_id for s in c.assessment.sources if s.id == sid)
    activity = _activity(c, sid)
    for other in cash_accounting_sources(c, owner):
        if other != sid and not uses_flat_expenses(c, other):
            continue
        if _activity(c, other) != activity:
            continue
        amount = min(left, fraction_of(_receipts(c, other), percent, 100, ROUNDING))
        if other == sid:
            return amount
        left = left - amount
    return ZERO


def _childcare(c: Calc, sid: str) -> Euro:
    """Per child: rate x agreed weekly hours (at most 40) / 40 x (months + single days / 20). Free places:
    rate x (months - occupied days / 20). At most the receipts."""
    month_days = c.param_number("business.flat_childcare_days_per_month")
    full = c.param_number("business.flat_childcare_hours")
    rate = c.param_amount("business.flat_childcare_monthly")
    result = ZERO
    for n in range(1, whole_number(c, f"src.{sid}.eur_care_children", MAX_CHILDREN, required=True) + 1):
        hours = c.number(f"src.{sid}.eur_care_child_{n}_hours")
        if not 0 <= hours <= MAX_WEEK_HOURS:
            raise c.unsupported(
                "number_out_of_range",
                f"Source {sid}, child {n}: the weekly hours must be between 0 and 168",
                f"src.{sid}.eur_care_child_{n}_hours",
            )
        months = whole_number(c, f"src.{sid}.eur_care_child_{n}_months", 12, required=True)
        days = whole_number(c, f"src.{sid}.eur_care_child_{n}_days", days_in_year(c.year))
        times = months * month_days + days
        result = result + fraction_of(rate, min(hours, full) * times, full * month_days, ROUNDING)
    places = whole_number(c, f"src.{sid}.eur_care_free_months", MAX_PLACE_MONTHS)
    occupied = whole_number(c, f"src.{sid}.eur_care_free_occupied_days", MAX_PLACE_MONTHS * 31)
    free = max(Decimal(0), places - geteilt_durch(Decimal(occupied), month_days))
    result = result + c.param_amount("business.flat_childcare_free_place").mal(free, ROUNDING)
    return min(result, _receipts(c, sid))


@node("flat_expenses", entity="source", citation="§ 4 Abs. 4, § 18 Abs. 1 Nr. 1 EStG")
def flat_expenses(c: Calc) -> Euro:
    """Flat expenses of the source: 30 percent (at most 3,600 EUR) for main work as writer or journalist, 25
    percent (at most 900 EUR for all side jobs) for scientific, artistic, writing, teaching or examining side
    jobs, 400 EUR per child and month for childminders. 0 without such an activity.

    They replace all actual expenses. Not supported with regular VAT: whether the receipts count with or
    without VAT and whether VAT payments stay deductible beside the rate is not stated.
    """
    sid = c.entity_id
    activity = _activity(c, sid)
    if activity == "none":
        return ZERO
    if not c.flag(f"src.{sid}.eur_flat_conditions_met"):
        return ZERO
    if not c.flag(f"src.{sid}.eur_small_business"):
        raise c.unsupported(
            "flat_expenses_with_vat",
            f"Source {sid}: the flat expense rates together with regular VAT are not described in the "
            "instructions of the tax administration; use the actual expenses",
            f"src.{sid}.eur_flat_activity",
        )
    if activity == "childminder":
        return _childcare(c, sid)
    return _capped(c, sid, activity)


__all__ = ["flat_expenses"]
