"""Answers to questions that were replaced (docs/engine/e4c-lay-answers.md).

An old answer is taken over only where the new question has exactly the same meaning. Everything else is
dropped, so that the new question is open and asked again; no answer is guessed. Used once for each stored
answer when a database is opened, and for the facts of an imported case file.
"""

from __future__ import annotations

import json
import re
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session
from steuerkern.nodes._country import find_place, find_state

from opensteuer_app.catalogue import available_years, places
from opensteuer_app.database import AssessmentRow, FactRow, write_fact

__all__ = ["replace_stored", "translate"]

# Old yes/no question, the check list in its place, and the old answer that means "nothing of this".
_CHECK_LISTS = (
    (re.compile(r"(tp\.[^.]+\.abroad_)special_cases"), "rare_cases", False),
    (re.compile(r"(tp\.[^.]+\.participation_\d+_)special_cases"), "rare_cases", False),
    (re.compile(r"(tp\.[^.]+\.abroad_\d+_)exempt_denied"), "untaxed_reasons", False),
    (re.compile(r"(hh\.monument_\d+_)conditions_met"), "obstacles", True),
)
# Calculated from the net income now.
_CALCULATED = re.compile(r"hh\.support_\d+_within_sacrifice_limit")
_STATES = re.compile(
    r"(tp\.[^.]+\.(residence|abroad_\d+)|hh\.support_\d+|child\.[^.]+\.residence|src\.[^.]+\.pension_abroad)_state"
)
_TRAVEL_PLACES = re.compile(r"src\.[^.]+\.(trip_abroad_\d+_place|dhh_state)")


def translate(year: int, key: str, value: bool | str) -> tuple[str, bool | str] | None:
    """The answer in the form of today, or None if the question has to be asked again."""
    if _CALCULATED.fullmatch(key):
        return None
    for pattern, name, harmless in _CHECK_LISTS:
        if found := pattern.fullmatch(key):
            return (found.group(1) + name, "none") if value is harmless else None
    for pattern, table, find in (
        (_STATES, "country-groups.group_of_state", find_state),
        (_TRAVEL_PLACES, "travel-abroad.meal_allowances", find_place),
    ):
        if pattern.fullmatch(key):
            # Typed names became a list; a name that the list does not know was refused before as well.
            place = find(places(year, table), str(value))
            return None if place is None else (key, place)
    return key, value


def replace_stored(session: Session) -> None:
    """Rewrites the answers in effect; the old ones stay in the history."""
    rows = session.execute(
        select(FactRow, AssessmentRow.year)
        .join(AssessmentRow, AssessmentRow.id == FactRow.assessment_id)
        .where(FactRow.superseded_by.is_(None), FactRow.tombstone.is_(False))
        .order_by(FactRow.id)
    ).all()
    current = {(row.assessment_id, row.key, row.origin) for row, _ in rows}
    for row, year in rows:
        value = json.loads(row.value, parse_float=Decimal)
        if year not in available_years() or (new := translate(year, row.key, value)) == (row.key, value):
            continue
        if new is None or new[0] != row.key:
            write_fact(session, row.assessment_id, row.key, "null", row.origin, tombstone=True)
        if new is not None and (new[0] == row.key or (row.assessment_id, new[0], row.origin) not in current):
            write_fact(session, row.assessment_id, new[0], json.dumps(new[1]), row.origin, tombstone=False)
