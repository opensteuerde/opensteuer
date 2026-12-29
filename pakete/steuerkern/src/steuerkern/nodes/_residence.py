"""Months with a home in Germany and limited tax liability. Not a node module.

Spec: docs/engine/e3r-foreign-church.md."""

from __future__ import annotations

from datetime import date

from steuerkern.engine import Calc
from steuerkern.geld import Euro, ab_cent
from steuerkern.nodes._common import MONTHS_PER_YEAR, fraction_of, whole_number

_WHOLE_YEAR = frozenset(range(1, MONTHS_PER_YEAR + 1))
_DAYS_PER_MONTH = 30
_DAYS_PER_YEAR = 360


def limited_liability(c: Calc) -> bool:
    """Limited tax liability (§ 1 Abs. 4 EStG): lives abroad all year and does not apply for § 1 Abs. 3."""
    return any(
        c.flag(f"tp.{tid}.lives_abroad", False) and c.flag(f"tp.{tid}.limited_liability", False)
        for tid in c.assessment.taxpayer_ids()
    )


def residence_period(c: Calc, tid: str) -> tuple[date, date]:
    """First and last day with a home in Germany in a year with a move (Anlage WA-ESt, lines 4 and 5)."""
    first, last = c.day(f"tp.{tid}.residence_from"), c.day(f"tp.{tid}.residence_until")
    if not first <= last or first.year != c.year or last.year != c.year:
        raise c.unsupported(
            "residence_period_wrong",
            f"tp.{tid}: the period with a home in Germany must lie in the assessment year",
            f"tp.{tid}.residence_from",
        )
    return first, last


def liable_months(c: Calc) -> frozenset[int]:
    """Months in which a parent of this assessment is liable without limits on at least one day (R 32.3 EStR:
    no allowances outside that period, also not in a year of § 2 Abs. 7 Satz 3)."""
    if limited_liability(c):
        return frozenset()
    months: frozenset[int] = frozenset()
    for tid in c.assessment.taxpayer_ids():
        if not c.flag(f"tp.{tid}.part_year_residence", False):
            return _WHOLE_YEAR
        first, last = residence_period(c, tid)
        months |= frozenset(range(first.month, last.month + 1))
    return months


def lump_sum_in_months(c: Calc, tid: str, amount: Euro) -> Euro:
    """A lump sum of an employee, with limited liability only for the time with wages (§ 50 Abs. 1 Satz 6).

    A month counts one twelfth, a day of a month that was not full 1/360 (the days of § 39b Abs. 2 EStG).
    """
    if not limited_liability(c) or not c.assessment.sources_of(tid, "employment"):
        return amount
    months = whole_number(c, f"tp.{tid}.limited_wage_months", MONTHS_PER_YEAR, required=True)
    days = whole_number(c, f"tp.{tid}.limited_wage_days", _DAYS_PER_YEAR)
    return fraction_of(
        amount,
        min(months * _DAYS_PER_MONTH + days, _DAYS_PER_YEAR),
        _DAYS_PER_YEAR,
        ab_cent("§ 50 Abs. 1 Satz 6 EStG (no rounding stated, cents kept)"),
    )
