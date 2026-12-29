"""Public holidays of the German states and the days worked in a year (docs/app/e4b-commute-helper.md).

Only whole days are counted here; what a day is worth is decided by the engine.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

__all__ = ["STATES", "WorkingDays", "easter_sunday", "public_holidays", "working_days"]

# First and last weekday that is counted (Monday is 0): Monday to Friday, or to Saturday with six days a week.
_FIVE_DAY_WEEK = 5
STATES = (
    "BW", "BY", "BE", "BB", "HB", "HH", "HE", "MV", "NI", "NW", "RP", "SL", "SN", "ST", "SH", "TH",
)  # fmt: skip
# (month, day) and the states, from the holiday acts of the states as in force since 2023.
_FIXED = {
    (1, 6): {"BW", "BY", "ST"},
    (3, 8): {"BE", "MV"},
    # In Bavaria only in places with more Catholics than Protestants (Art. 1 Abs. 1 Nr. 2 FTG): most of them.
    (8, 15): {"BY", "SL"},
    (9, 20): {"TH"},
    (10, 31): {"BB", "HB", "HH", "MV", "NI", "SN", "ST", "SH", "TH"},
    (11, 1): {"BW", "BY", "NW", "RP", "SL"},
}
_NATIONWIDE = ((1, 1), (5, 1), (10, 3), (12, 25), (12, 26))
# Days after Easter Sunday: Good Friday, Easter Monday, Ascension, Whit Monday.
_NATIONWIDE_AFTER_EASTER = (-2, 1, 39, 50)
_CORPUS_CHRISTI_AFTER_EASTER = 60
# Only some municipalities of Saxony and Thuringia have it, so it is not counted there.
_CORPUS_CHRISTI = {"BW", "BY", "HE", "NW", "RP", "SL"}
# Holidays of a single year: 80 years since the end of the war.
_ONCE = {date(2025, 5, 8): {"BE"}}


@dataclass(frozen=True)
class WorkingDays:
    """`workdays` are the days without holidays; what remains after leave and illness is split in two."""

    workdays: int
    commuting_days: int
    home_office_days: int


def easter_sunday(year: int) -> date:
    """Gregorian Easter (Meeus, Jones and Butcher)."""
    golden = year % 19
    century, rest = divmod(year, 100)
    skipped = (century - (century + 8) // 25 + 1) // 3
    moon = (19 * golden + century - century // 4 - skipped + 15) % 30
    weekday = (32 + 2 * (century % 4) + 2 * (rest // 4) - moon - rest % 4) % 7
    late = (golden + 11 * moon + 22 * weekday) // 451
    month, day = divmod(moon + weekday - 7 * late + 114, 31)
    return date(year, month, day + 1)


def public_holidays(year: int, state: str) -> frozenset[date]:
    """The public holidays from Monday to Saturday. Holidays that always are a Sunday are left out."""
    if state not in STATES:
        raise ValueError("Unknown state")
    easter = easter_sunday(year)
    days = {date(year, month, day) for month, day in _NATIONWIDE}
    days |= {easter + timedelta(days=after) for after in _NATIONWIDE_AFTER_EASTER}
    days |= {date(year, month, day) for (month, day), states in _FIXED.items() if state in states}
    days |= {day for day, states in _ONCE.items() if day.year == year and state in states}
    if state in _CORPUS_CHRISTI:
        days.add(easter + timedelta(days=_CORPUS_CHRISTI_AFTER_EASTER))
    if state == "SN":
        # Day of repentance: the Wednesday before 23 November.
        before = date(year, 11, 22)
        days.add(before - timedelta(days=(before.weekday() - 2) % 7))
    return frozenset(days)


def working_days(
    year: int,
    state: str,
    *,
    days_per_week: int,
    home_per_week: int = 0,
    first_month: int = 1,
    last_month: int = 12,
    vacation: int = 0,
    sick: int = 0,
) -> WorkingDays:
    """Which weekdays somebody with fewer than five days works is not asked, so their share of the days from
    Monday to Friday counts. Half days are rounded in favour of the home office."""
    if not 1 <= days_per_week <= 6 or not 0 <= home_per_week <= days_per_week:
        raise ValueError("The days per week do not fit")
    if not 1 <= first_month <= last_month <= 12:
        raise ValueError("The months do not fit")
    week = max(days_per_week, _FIVE_DAY_WEEK)
    holidays = public_holidays(year, state)
    day, count = date(year, first_month, 1), 0
    while day.year == year and day.month <= last_month:
        if day.weekday() < week and day not in holidays:
            count += 1
        day += timedelta(days=1)
    workdays = count * days_per_week // week
    left = max(0, workdays - vacation - sick)
    home = (2 * left * home_per_week + days_per_week) // (2 * days_per_week)
    return WorkingDays(workdays, left - home, home)
