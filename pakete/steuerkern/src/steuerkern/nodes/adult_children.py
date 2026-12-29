"""Months in which a child from 18 on counts (§ 32 Abs. 4 Satz 1 Nr. 1, 2, Satz 2, 3 EStG)."""

from __future__ import annotations

import calendar
from collections.abc import Iterator
from datetime import date

from steuerkern.engine import Calc


def _period(c: Calc, start_key: str, end_key: str) -> tuple[date, date] | None:
    """A stated period; the first day decides whether there is one, the last day belongs to it."""
    if not c.has_fact(start_key):
        return None
    start, end = c.day(start_key), c.day(end_key)
    if end < start:
        raise c.unsupported("period_reversed", f"{end_key} lies before {start_key}", end_key)
    return start, end


def _whole_months_between(end: date, start: date) -> int:
    """Full calendar months between two sections (R 32.6 EStR: not counted to the day)."""
    return (start.year - end.year) * 12 + start.month - end.month - 1


def training_periods(c: Calc, child_id: str) -> list[tuple[date, date]]:
    """Sections of training, service or search for a training place, with the breaks that count.

    A break of at most four full calendar months between two sections belongs to them (Nr. 2 Buchst. b);
    of a longer one no month counts.
    """
    prefix = f"child.{child_id}."
    if c.flag(prefix + "training_all_year"):
        return [(date(c.year, 1, 1), date(c.year, 12, 31))]
    found = [
        _period(c, prefix + "training_from", prefix + "training_to"),
        _period(c, prefix + "training_2_from", prefix + "training_2_to"),
    ]
    periods = sorted(period for period in found if period is not None)
    if len(periods) == 2:
        (first, first_end), (second, second_end) = periods
        gap = _whole_months_between(first_end, second)
        if gap <= c.param_number("children.child_transition_max_months"):
            return [(first, max(first_end, second_end))]
    return periods


def _harmful_work(c: Calc, child_id: str) -> tuple[date | None, list[tuple[date, date]]]:
    """Day on which the first training was finished and the periods of work above 20 hours a week."""
    prefix = f"child.{child_id}."
    if not c.flag(prefix + "first_training_done"):
        return None, []
    finished = c.day(prefix + "first_training_date")
    if not c.flag(prefix + "work_over_20"):
        return finished, []
    first = _period(c, prefix + "work_from", prefix + "work_to")
    if first is None:
        c.day(prefix + "work_from")  # required: without it the periods are unknown
    second = _period(c, prefix + "work_2_from", prefix + "work_2_to")
    return finished, [period for period in (first, second) if period is not None]


def _days(year: int, month: int) -> Iterator[date]:
    for day in range(1, calendar.monthrange(year, month)[1] + 1):
        yield date(year, month, day)


def _within(day: date, periods: list[tuple[date, date]]) -> bool:
    return any(start <= day <= end for start, end in periods)


def training_months(c: Calc, child_id: str, months: set[int]) -> set[int]:
    """Those of `months` with at least one day on which Nr. 2 holds and Satz 2 does not exclude the child.

    Monthly principle (R 32.3 EStR, DA-KG A 20.4): one day is enough. After the first completed training
    each day with work above 20 hours a week is lost.
    """
    if not months:
        return set()
    periods = training_periods(c, child_id)
    if not periods:
        return set()
    finished, work = _harmful_work(c, child_id)

    def counts(day: date) -> bool:
        return _within(day, periods) and not (finished is not None and day > finished and _within(day, work))

    return {month for month in months if any(counts(day) for day in _days(c.year, month))}


def job_seeking_months(c: Calc, child_id: str, months: set[int]) -> set[int]:
    """Those of `months` (under 21) with a day registered as seeking work without a job (Nr. 1)."""
    if not months:
        return set()
    period = _period(c, f"child.{child_id}.job_seeking_from", f"child.{child_id}.job_seeking_to")
    if period is None:
        return set()
    return {month for month in months if any(_within(day, [period]) for day in _days(c.year, month))}
