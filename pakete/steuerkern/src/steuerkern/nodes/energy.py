"""Energy efficiency measures in an owner-occupied home (§ 35c EStG): the claim before the tax limit.

The reduction itself (limited to the tax that is left) is the node `energy_reduction` in `tax.py`.
"""

from __future__ import annotations

from steuerkern.engine import Calc
from steuerkern.geld import Euro, ab_cent, prozent
from steuerkern.nodes._common import ZERO, expenses_halved, fraction_of, total, whole_number

_MAX_OBJECTS = 10  # upper bound of listed objects (plausibility only)
_MAX_PARTS = 10_000  # upper bound of the parts of the ownership share (plausibility only)
_MAX_YEAR = 2100  # upper bound of the completion year (plausibility only)
_FIRST_YEARS = 2  # the completion year and the next year have the first rate (Satz 1)
_LAST_YEAR_OFFSET = 2  # the second year after completion has the lower rate


def _non_negative(c: Calc, key: str) -> Euro:
    amount = c.amount(key, ZERO)
    if amount < ZERO:
        raise c.unsupported("negative_amount", f"{key} must not be negative", key)
    return amount


def _own_part(c: Calc, key: str) -> tuple[int, int]:
    """Share of the object that counts for this assessment, as numerator and denominator.

    Co-owners get costs and caps by their share (Abs. 6; BMF 21.08.2025, Rn. 31, 33, 34); spouses assessed
    jointly count together. The joint application of § 26a Abs. 2 Satz 2 halves the reduction of the couple.
    """
    parts, whole = 1, 1
    if c.flag(key + "co_owned", False):
        if c.flag(key + "ownership_changed", False):
            raise c.unsupported(
                "energy_ownership_changed",
                "A share in the object that changed hands within the three years (divorce, sale, gift or "
                "inheritance) is not supported yet",
                key + "ownership_changed",
            )
        whole = whole_number(c, key + "share_whole", _MAX_PARTS, required=True)
        parts = whole_number(c, key + "share_own", _MAX_PARTS, required=True)
        if not 0 < parts <= whole:
            raise c.unsupported(
                "energy_share_invalid",
                f"{key}share_own must lie between 1 and {key}share_whole",
                key + "share_own",
            )
    return (parts, whole * 2) if expenses_halved(c) else (parts, whole)


def _own_use(c: Calc, key: str, amount: Euro) -> Euro:
    """The part of the costs for the area used as the own home (BMF 21.08.2025, Rn. 14, 15)."""
    if amount == ZERO or not c.has_fact(key + "total_area"):
        return amount
    if c.flag(key + "co_owned", False):
        raise c.unsupported(
            "energy_area_and_share",
            "Splitting the costs by area in an object with several owners (BMF 21.08.2025, Rn. 35) is not "
            "supported yet",
            key + "total_area",
        )
    whole, own = c.number(key + "total_area"), c.number(key + "own_area")
    if not 0 < own <= whole:
        raise c.unsupported(
            "energy_area_invalid",
            f"{key}own_area must lie between 0 and {key}total_area",
            key + "own_area",
        )
    return fraction_of(amount, own, whole, ab_cent("BMF 21.08.2025, Rn. 14 (by floor area)"))


def _object_claim(c: Calc, number: int) -> Euro:
    """Reduction before the tax limit for one object in the assessment year.

    7 % of the costs in the year of completion and the next year (at most 14,000 EUR each), 6 % in the
    second year after (at most 12,000 EUR); the energy consultant's costs give 50 % in the year of
    completion, within the yearly cap (BMF 21.08.2025, Rn. 56). In total at most 40,000 EUR per object
    including the claims of earlier years. Costs and caps count by the own share (`_own_part`), the costs also
    by the area used as the own home. Nothing is left if the same work had another tax benefit, a
    subsidised loan or a tax-free grant (Abs. 3; `other_support`).
    """
    key = f"hh.energy_{number}_"
    parts, whole = _own_part(c, key)
    share = ab_cent("§ 35c Abs. 6, § 26a Abs. 2 EStG (own share, cents rounded down)")
    completed = whole_number(c, key + "completion_year", _MAX_YEAR, required=True)
    costs = fraction_of(_own_use(c, key, _non_negative(c, key + "costs")), parts, whole, share)
    audit = fraction_of(_own_use(c, key, _non_negative(c, key + "audit_costs")), parts, whole, share)
    prior = _non_negative(c, key + "prior_claims")
    if completed > c.year:
        raise c.unsupported(
            "energy_completed_later",
            f"{key}completion_year lies after the assessment year",
            key + "completion_year",
        )
    if not (c.flag(key + "certificate") and c.flag(key + "conditions_met")):
        return ZERO
    if c.flag(key + "other_support", False):
        return ZERO
    age = c.year - completed
    rounding = ab_cent("§ 35c Abs. 1 EStG (no rounding stated, cents kept)")
    if age < _FIRST_YEARS:
        rate, cap = "energy_rate_first_years", "energy_cap_first_years"
    elif age == _LAST_YEAR_OFFSET:
        rate, cap = "energy_rate_third_year", "energy_cap_third_year"
    else:
        return ZERO
    amount = costs.mal(prozent(c.param_number(f"reductions.{rate}")), rounding)
    if age == 0:
        amount = amount + audit.mal(prozent(c.param_number("reductions.energy_audit_rate")), rounding)
    yearly = fraction_of(c.param_amount(f"reductions.{cap}"), parts, whole, share)
    object_cap = fraction_of(c.param_amount("reductions.energy_cap_total"), parts, whole, share)
    return min(amount, yearly, max(ZERO, object_cap - prior))


def energy_claim(c: Calc) -> Euro:
    """Sum of the reductions of all listed objects before the limit by the tax."""
    count = whole_number(c, "hh.energy_objects", _MAX_OBJECTS)
    return total(_object_claim(c, number) for number in range(1, count + 1))
