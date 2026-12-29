"""Holidays and working days, checked by hand against the calendars of 2025 and 2026."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient
from opensteuer_app.working_days import STATES, WorkingDays, easter_sunday, public_holidays, working_days


def _days(year: int, *days: str) -> set[date]:
    return {date(year, int(month), int(day)) for day, month in (text.split(".") for text in days)}


NATIONWIDE = {
    2025: _days(2025, "1.1", "18.4", "21.4", "1.5", "29.5", "9.6", "3.10", "25.12", "26.12"),
    2026: _days(2026, "1.1", "3.4", "6.4", "1.5", "14.5", "25.5", "3.10", "25.12", "26.12"),
}


@pytest.mark.parametrize(
    ("year", "expected"),
    [
        (2024, "2024-03-31"),
        (2025, "2025-04-20"),
        (2026, "2026-04-05"),
        (2027, "2027-03-28"),
        (2038, "2038-04-25"),
    ],
)
def test_easter(year: int, expected: str) -> None:
    assert easter_sunday(year).isoformat() == expected


@pytest.mark.parametrize(
    ("year", "state", "own"),
    [
        (2025, "BW", ("6.1", "19.6", "1.11")),
        (2025, "BY", ("6.1", "19.6", "15.8", "1.11")),
        (2025, "SN", ("31.10", "19.11")),
        # 8 May was a holiday in Berlin in 2025 only.
        (2025, "BE", ("8.3", "8.5")),
        (2025, "HE", ("19.6",)),
        (2026, "BW", ("6.1", "4.6", "1.11")),
        (2026, "BY", ("6.1", "4.6", "15.8", "1.11")),
        (2026, "SN", ("31.10", "18.11")),
        (2026, "BE", ("8.3",)),
        (2026, "HH", ("31.10",)),
        (2026, "NW", ("4.6", "1.11")),
        (2026, "TH", ("20.9", "31.10")),
        (2026, "MV", ("8.3", "31.10")),
        (2026, "SL", ("4.6", "15.8", "1.11")),
        (2026, "ST", ("6.1", "31.10")),
    ],
)
def test_holidays_of_the_states(year: int, state: str, own: tuple[str, ...]) -> None:
    assert public_holidays(year, state) == NATIONWIDE[year] | _days(year, *own)


def test_every_state_has_the_nationwide_holidays() -> None:
    for state in STATES:
        assert public_holidays(2026, state) >= NATIONWIDE[2026]


@pytest.mark.parametrize(
    ("year", "state", "expected"),
    # 261 days from Monday to Friday in both years, less the holidays that do not fall on a weekend.
    [(2025, "BW", 250), (2025, "BY", 249), (2025, "SN", 250), (2025, "BE", 251), (2026, "BW", 252)],
)
def test_a_full_year(year: int, state: str, expected: int) -> None:
    assert working_days(year, state, days_per_week=5) == WorkingDays(expected, expected, 0)


def test_leave_illness_and_home_office() -> None:
    found = working_days(2025, "BW", days_per_week=5, home_per_week=2, vacation=30, sick=5)
    assert found == WorkingDays(250, 129, 86)


def test_a_part_of_the_year() -> None:
    # March 2025 has 21 days from Monday to Friday, April 22 less Good Friday and Easter Monday.
    assert working_days(2025, "BW", days_per_week=5, first_month=3, last_month=4).workdays == 41


def test_other_weeks() -> None:
    # Three of five days: 250 * 3 / 5. With six days 52 Saturdays more, one of them All Saints' Day.
    assert working_days(2025, "BW", days_per_week=3).workdays == 150
    assert working_days(2025, "BW", days_per_week=6).workdays == 301


def test_more_leave_than_work_leaves_nothing() -> None:
    assert working_days(2025, "BW", days_per_week=1, vacation=60) == WorkingDays(50, 0, 0)


def test_the_api_proposes_the_days(client: TestClient) -> None:
    body = {"year": 2025, "state": "BW", "days_per_week": 5, "home_per_week": 2, "vacation": 30, "sick": 5}
    answer = client.post("/commute/days", json=body)
    assert answer.json() == {"workdays": 250, "commuting_days": 129, "home_office_days": 86}
    for wrong in ({"state": "XX"}, {"home_per_week": 6}, {"first_month": 5, "last_month": 4}, {"year": 2022}):
        assert client.post("/commute/days", json=body | wrong).status_code == 422
