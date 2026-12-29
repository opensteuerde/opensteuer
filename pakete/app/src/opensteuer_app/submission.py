"""A return that was sent to the tax office: the frozen result, the notice and the comparison of both.

The comparison is mechanical (ADR-0006): it names the figures that differ and the last day for an
objection, never whether an objection makes sense.
"""

from __future__ import annotations

import calendar
import re
from datetime import date, timedelta
from decimal import Decimal
from functools import cache
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from steuerkern.geld import Euro
from steuerkern.parameters import ParameterMissing, load_parameters

from opensteuer_app.database import SubmissionRow
from opensteuer_app.working_days import STATES, public_holidays

__all__ = [
    "FIGURES",
    "Notice",
    "Submission",
    "comparison",
    "is_locked",
    "nationwide_holidays",
    "notice_deadline",
    "read_submission",
    "write_submission",
]

# The main figures of an income tax notice, in its order.
FIGURES = ("taxable_income", "assessed_income_tax", "solidarity_surcharge", "church_tax", "balance")
_AMOUNT = re.compile(r"-?\d{1,10}(\.\d{1,2})?")


def _amount(value: str) -> str:
    if not _AMOUNT.fullmatch(value):
        raise ValueError("not an amount")
    return str(Decimal(value).quantize(Decimal("0.01")))


# As calculated: the engine keeps its own number of decimals.
Exact = Annotated[str, Field(pattern=r"^-?\d{1,15}(\.\d{1,12})?$")]
Amount = Annotated[str, AfterValidator(_amount)]
Figure = Literal["taxable_income", "assessed_income_tax", "solidarity_surcharge", "church_tax", "balance"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Notice(_Model):
    """Figures as printed in the notice; a positive balance is a payment."""

    dated: date
    figures: dict[Figure, Amount]


class Step(_Model):
    """One line of the calculation as it was shown when the return was sent."""

    label: str
    entity: str | None
    block: Literal["income", "tax", "balance"]
    op: Literal["add", "subtract", "equals"]
    amount: Exact


class Submission(_Model):
    sent_on: date
    route: Literal["online", "paper"]
    figures: dict[Figure, Exact]
    citations: dict[Figure, str]
    steps: list[Step]
    reopened: bool = False
    notice: Notice | None = None


def _row(session: Session, assessment_id: int) -> SubmissionRow | None:
    return session.scalar(select(SubmissionRow).where(SubmissionRow.assessment_id == assessment_id))


def read_submission(session: Session, assessment_id: int) -> Submission | None:
    row = _row(session, assessment_id)
    return None if row is None else Submission.model_validate_json(row.data)


def write_submission(session: Session, assessment_id: int, value: Submission | None) -> None:
    row = _row(session, assessment_id)
    if value is None:
        if row is not None:
            session.delete(row)
        return
    if row is None:
        row = SubmissionRow(assessment_id=assessment_id)
        session.add(row)
    row.data = value.model_dump_json()
    session.flush()


def is_locked(session: Session, assessment_id: int) -> bool:
    """Sent and not opened again: answers must not change unasked."""
    found = read_submission(session, assessment_id)
    return found is not None and not found.reopened


@cache
def nationwide_holidays(year: int) -> frozenset[date]:
    return frozenset.intersection(*(public_holidays(year, state) for state in STATES))


def _next_working_day(day: date) -> date:
    """§ 108 Abs. 3 AO. A holiday of a single state is not counted: the day shown may be too early, never
    too late."""
    while day.weekday() >= 5 or day in nationwide_holidays(day.year):
        day += timedelta(days=1)
    return day


def _months_later(day: date, months: int) -> date:
    years, month = divmod(day.month - 1 + months, 12)
    year = day.year + years
    return date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))


def notice_deadline(tax_year: int, dated: date) -> dict[str, str] | None:
    """Day of announcement and last day for an objection; None for notices before the rule applies."""
    try:
        parameters = load_parameters(tax_year)
        days = parameters.get("filing.notice_announcement_days")
        from_year = parameters.get("filing.notice_announcement_from_year")
        months = parameters.get("filing.objection_months")
    except ParameterMissing:
        return None
    if dated.year < int(from_year.value):  # type: ignore[arg-type]
        return None
    announced = _next_working_day(dated + timedelta(days=int(days.value)))  # type: ignore[arg-type]
    last = _next_working_day(_months_later(announced, int(months.value)))  # type: ignore[arg-type]
    return {
        "announced": announced.isoformat(),
        "announced_citation": days.citation,
        "objection": last.isoformat(),
        "objection_citation": months.citation,
    }


def comparison(submission: Submission) -> list[dict[str, Any]]:
    """The typed figures of the notice beside ours. Differences below one euro count as rounding."""
    if submission.notice is None:
        return []
    rows = []
    for figure in FIGURES:
        theirs = submission.notice.figures.get(figure)
        if theirs is None:
            continue
        ours = Euro(submission.figures[figure])
        delta = Euro(theirs) - ours
        rows.append(
            {
                "figure": figure,
                "ours": str(ours.betrag),
                "notice": theirs,
                "delta": str(delta.betrag),
                "same": abs(delta.betrag) < 1,
                "citation": submission.citations.get(figure),
            }
        )
    return rows
