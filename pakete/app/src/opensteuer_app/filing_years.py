"""Which earlier years can still be filed, and until when.

One function for the first questions, the overview and the savings page. Days come from the rule files of the
year, never from a list of years (docs/app/e5a-saving-tips.md).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session
from steuerkern.parameters import load_parameters

from opensteuer_app import takeover
from opensteuer_app.database import AssessmentRow
from opensteuer_app.filing import submission_note
from opensteuer_app.overview import filing_state, next_working_day

__all__ = ["earlier_years", "years_of_people"]


def _last_day(year: int) -> date:
    return next_working_day(date(year, 12, 31))


def earlier_years(
    years: Sequence[int],
    today: date,
    started: dict[int, int] | None = None,
    filed: dict[int, bool] | None = None,
) -> dict[str, Any]:
    """The years of the app that have ended, newest first, and until when each can still be filed.

    `voluntary`: last day without a duty to file. `mandatory`: last day on time with one; `mandatory_last`:
    until then the tax office can still assess a return that is late. `started` has the case of a year,
    `filed` what the person said. `closed`: this year and all before it are over for voluntary returns."""
    found: list[dict[str, Any]] = []
    for year in sorted(years, reverse=True):
        state = filing_state(year, today)
        if state is None or state["running"]:
            continue
        parameters = load_parameters(year)
        period = int(parameters.get("filing.voluntary_years").value)  # type: ignore[arg-type]
        delay = int(parameters.get("filing.assessment_start_delay_years").value)  # type: ignore[arg-type]
        last = _last_day(year + period + delay)
        end = date.fromisoformat(state["voluntary"])
        found.append(
            {
                "year": year,
                "voluntary": state["voluntary"],
                "voluntary_over": state["voluntary_over"],
                "days_left": max(0, (end - today).days),
                "mandatory": state["mandatory"],
                "mandatory_over": state["mandatory_over"],
                "mandatory_last": last.isoformat(),
                "late_fee_month": str(parameters.get("filing.late_fee_month_minimum").value),
                "case": (started or {}).get(year),
                "filed": (filed or {}).get(year),
            }
        )
    period = int(load_parameters(min(years)).get("filing.voluntary_years").value)  # type: ignore[arg-type]
    closed = today.year
    while today <= _last_day(closed + period):
        closed -= 1
    return {"closed": closed, "years": found}


def years_of_people(
    session: Session, row: AssessmentRow, years: Sequence[int], today: date
) -> dict[str, Any]:
    """`earlier_years` for the people of a case. What they said about a year stands in `interview.filed_years`
    of any of their cases, as `{"2024": true}`; a return sent from here counts as filed."""
    started: dict[int, int] = {}
    filed: dict[int, bool] = {}
    for other in takeover.years_of(session, row):
        started.setdefault(other.year, other.id)
        said = json.loads(other.interview or "{}", parse_float=Decimal).get("filed_years")
        if isinstance(said, dict):
            filed |= {
                int(year): said[year] for year in said if year.isdigit() and isinstance(said[year], bool)
            }
    for other in takeover.years_of(session, row):
        if submission_note(session, other) is not None:
            filed[other.year] = True
    return earlier_years(years, today, started, filed)
