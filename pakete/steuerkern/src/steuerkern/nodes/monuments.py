"""Monuments, buildings in redevelopment areas and cultural assets (§§ 7h, 7i, 10f, 10g EStG).

Rented buildings: increased depreciation of certified works. Own home and cultural assets without income:
deduction like special expenses. See docs/engine/e3l-agriculture.md.
"""

from __future__ import annotations

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, kaufmaennisch_cent
from steuerkern.nodes._common import ZERO, fraction_of, ticked, total, whole_number
from steuerkern.nodes.assets import money

MAX_WORKS = 10
# Conditions of §§ 10f, 10g EStG that are not met: certificate, building in Germany, lived in, no other
# aid for the same cost, one building in a lifetime (Abs. 3), used for research or open to visitors.
OBSTACLES = ("no_certificate", "not_in_germany", "not_lived_in", "other_aid", "further_building", "not_open")
OWN_KINDS = ("home_building", "home_maintenance", "cultural_asset")
ROUNDING = kaufmaennisch_cent(
    "§§ 7h, 7i, 10f, 10g EStG: no rounding prescribed, commercial rounding to the cent"
)


def _works(c: Calc, sid: str) -> list[tuple[Euro, int]]:
    """(certified cost, completion year) of the works on a rented building that are finished."""
    count = whole_number(c, f"src.{sid}.rental_monument_works", MAX_WORKS)
    if count == 0:
        return []
    if c.text(f"src.{sid}.rental_property_type") != "building":
        raise c.unsupported(
            "monument_not_building",
            "§§ 7h and 7i EStG apply to buildings only",
            f"src.{sid}.rental_property_type",
        )
    if c.flag(f"src.{sid}.rental_special", False) or c.flag(f"src.{sid}.rental_declining", False):
        raise c.unsupported(
            "monument_combined",
            "Increased depreciation for monuments together with § 7b (§ 7a Abs. 5 EStG) or with declining "
            "depreciation, which is for new buildings only",
            f"src.{sid}.rental_{'special' if c.flag(f'src.{sid}.rental_special', False) else 'declining'}",
        )
    if not c.flag(f"src.{sid}.rental_monument_conditions_met"):
        raise c.unsupported(
            "monument_conditions_missing",
            "Works on a monument without certificate or conditions: enter them as repairs or as building "
            "cost, not as monument works",
            f"src.{sid}.rental_monument_conditions_met",
        )
    works = []
    for n in range(1, count + 1):
        cost = money(c, f"src.{sid}.rental_monument_{n}_cost", None)
        year = whole_number(c, f"src.{sid}.rental_monument_{n}_completion_year", c.year, required=True)
        works.append((cost, year))
    return works


def _taken(c: Calc, cost: Euro, completed: int, last: int) -> Euro:
    """Depreciation from the year of completion to `last`, full amounts each year."""
    first_years = int(c.param_number("rare-reductions.monument_first_years"))
    second_years = int(c.param_number("rare-reductions.monument_second_years"))
    years = max(0, last - completed + 1)
    percent = min(years, first_years) * c.param_number("rare-reductions.monument_first_rate") + min(
        max(0, years - first_years), second_years
    ) * c.param_number("rare-reductions.monument_second_rate")
    return fraction_of(cost, percent, 100, ROUNDING)


@node(
    "rental_monument_depreciation", entity="source", citation="§ 7h Abs. 1 bis 3, § 7i Abs. 1 bis 3, § 9 EStG"
)
def rental_monument_depreciation(c: Calc) -> Euro:
    """Increased depreciation of certified works: 9 % for eight years, then 7 % for four years.

    Always the highest rate: amounts not claimed cannot be made up later (EStR R 7h Abs. 3). The full amount
    also counts in the year the building is sold (BFH 18.06.1996, IX R 40/95).
    """
    sid = c.entity_id
    works = _works(c, sid)
    end = f"src.{sid}.rental_end_date"
    if works and c.has_fact(end) and c.day(end).year < c.year:
        return ZERO
    return total(_taken(c, cost, year, c.year) - _taken(c, cost, year, c.year - 1) for cost, year in works)


@node("rental_monument_book_value", entity="source", citation="§ 23 Abs. 3 Satz 1 und 4, § 7h, § 7i EStG")
def rental_monument_book_value(c: Calc) -> Euro:
    """Cost of the certified works minus the depreciation up to this year, for the gain of a sale."""
    return total(cost - _taken(c, cost, year, c.year) for cost, year in _works(c, c.entity_id))


@node("monument_deduction", citation="§ 10f Abs. 1 und 2, § 10g Abs. 1 EStG")
def monument_deduction(c: Calc) -> Euro:
    """Own home that is a monument or in a redevelopment area, and cultural assets without income: 9 % of the
    cost in the year of completion and the nine following years, deducted like special expenses."""
    result = ZERO
    for n in range(1, whole_number(c, "hh.monuments", MAX_WORKS) + 1):
        if c.text(f"hh.monument_{n}_kind") not in OWN_KINDS:
            raise c.unsupported(
                "unknown_choice", f"hh.monument_{n}_kind is not a known kind", f"hh.monument_{n}_kind"
            )
        cost = money(c, f"hh.monument_{n}_cost", None)
        completed = whole_number(c, f"hh.monument_{n}_completion_year", c.year, required=True)
        if c.year - completed >= c.param_number("rare-reductions.own_use_years"):
            continue
        if c.flag(f"hh.monument_{n}_income_use"):
            raise c.unsupported(
                "monument_income_use",
                f"Monument {n} is used for income for the first time: whether the tenth of the cost that the "
                "yearly rates leave out belongs to the rest (§ 10f Abs. 2 Satz 3, § 10g EStG) is not "
                "published",
                f"hh.monument_{n}_income_use",
            )
        if not ticked(c, f"hh.monument_{n}_obstacles", OBSTACLES):
            result = result + fraction_of(cost, c.param_number("rare-reductions.own_use_rate"), 100, ROUNDING)
    return result
