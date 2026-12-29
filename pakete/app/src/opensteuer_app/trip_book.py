"""The business trips of a case, one book for each employer or business (docs/app/e4d-trips.md).

A book stands beside the answers: it holds the trips and writes the yearly answers a person could type in
instead. It remembers what it wrote last, so answers that were changed elsewhere are noticed and asked about.
"""

from __future__ import annotations

import json
import re
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from opensteuer_app.database import AssessmentRow, FactRow, TripBookRow
from opensteuer_app.trip_rules import Book, problem_of

__all__ = [
    "delete_books",
    "export_books",
    "forget_deleted",
    "import_books",
    "is_own",
    "load_book",
    "save_book",
    "ways_of",
]

# Nights of professional drivers in their vehicle have a question of their own.
_OWN = re.compile(r"business_travel|travel_(?!driver)\w+|trip_abroad_\w+")
_YES = "business_travel"


def is_own(name: str) -> bool:
    """Whether the trips fill this answer about a source, by the last part of its key."""
    return _OWN.fullmatch(name) is not None


def _read(row: TripBookRow) -> dict[str, Any]:
    found: dict[str, Any] = json.loads(row.content, parse_float=Decimal)
    return found


def _rows(session: Session, assessment_id: int) -> list[TripBookRow]:
    return list(
        session.scalars(
            select(TripBookRow).where(TripBookRow.assessment_id == assessment_id).order_by(TripBookRow.id)
        )
    )


def load_book(session: Session, assessment_id: int, source: str) -> Book:
    row = next((r for r in _rows(session, assessment_id) if r.source_ref == source), None)
    return Book() if row is None else Book.model_validate_json(row.content)


def save_book(session: Session, assessment_id: int, source: str, book: Book) -> None:
    row = next((r for r in _rows(session, assessment_id) if r.source_ref == source), None)
    if row is None:
        session.add(
            TripBookRow(assessment_id=assessment_id, source_ref=source, content=book.model_dump_json())
        )
    else:
        row.content = book.model_dump_json()
    session.flush()


def delete_books(session: Session, assessment_id: int, source: str | None = None) -> None:
    """Of one source, or of the whole case."""
    where = [TripBookRow.assessment_id == assessment_id]
    if source is not None:
        where.append(TripBookRow.source_ref == source)
    session.execute(delete(TripBookRow).where(*where))


def ways_of(session: Session, assessment_id: int) -> dict[str, str]:
    """How the trips are entered, for the sources where the person has chosen."""
    ways = {row.source_ref: _read(row)["way"] for row in _rows(session, assessment_id)}
    return {source: way for source, way in ways.items() if way is not None}


def forget_deleted(session: Session, assessment_id: int) -> None:
    """Who takes back the tile about business trips deletes all answers, and with them the trips."""
    rows = _rows(session, assessment_id)
    if not rows:
        return
    live = set(
        session.scalars(
            select(FactRow.key).where(
                FactRow.assessment_id == assessment_id,
                FactRow.superseded_by.is_(None),
                FactRow.tombstone.is_(False),
            )
        )
    )
    for row in rows:
        written = _read(row)["written"].keys() - {_YES}
        if written and not any(f"src.{row.source_ref}.{name}" in live for name in written):
            session.delete(row)
    session.flush()


def export_books(session: Session, assessment_id: int) -> dict[str, Any]:
    """For the case file."""
    return {row.source_ref: _read(row) for row in _rows(session, assessment_id)}


def import_books(session: Session, assessment: AssessmentRow, content: Any, sources: set[str]) -> None:
    """Raises `ValueError` if a book is not valid, holds a trip that cannot be or names an unknown source."""
    if not isinstance(content, dict) or not content.keys() <= sources:
        raise ValueError("The trips name an unknown source")
    for source, data in content.items():
        book = Book.model_validate(data)
        if any(problem_of(trip, book.trips, assessment.year) for trip in book.trips):
            raise ValueError("A trip is not valid")
        if len({trip.id for trip in book.trips}) < len(book.trips):
            raise ValueError("Two trips have the same id")
        if not all(is_own(name) for name in (*book.written, *book.before)):
            raise ValueError("The trips fill unknown answers")
        save_book(session, assessment.id, source, book)
