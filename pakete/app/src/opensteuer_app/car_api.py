"""`/assessments/{id}/company-car/{source}`: what the correction of a company car brings, with the calculation
the tax office asks for. Nothing is stored here; the answers are facts like any other
(docs/engine/e4e-company-car.md)."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from steuerkern.engine import Engine, Status
from steuerkern.form_lines import form_engine
from steuerkern.geld import Euro, geteilt_durch
from steuerkern.nodes.company_car import CarLine, CarSheet
from steuerkern.parameters import load_parameters
from steuerkern.regeln import RegelFehler, RegelJahrFehlt

from opensteuer_app import service
from opensteuer_app.refusals import refusal_view
from opensteuer_app.submission import nationwide_holidays
from opensteuer_app.what_if import changed
from opensteuer_app.working_days import STATES, public_holidays

__all__ = ["create_router"]


class _Answers(BaseModel):
    """The answers in the form, by the last part of the key; None takes one away."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    answers: dict[
        Annotated[str, Field(pattern=r"^company_car(_[a-z0-9_]+)?$")],
        bool | Annotated[str, Field(max_length=5000)] | None,
    ] = Field(default={}, max_length=100)


def _line(line: CarLine) -> dict[str, Any]:
    return {
        "first": line.first,
        "last": line.last,
        "private": str(line.private.betrag),
        "commute": str(line.commute.betrag),
        "trips": line.trips,
        "by_trips": str(line.by_trips.betrag) if line.by_trips is not None else None,
        "paid": str(line.paid.betrag),
        "deducted": str(line.deducted.betrag),
        "taxed": str(line.taxed().betrag),
        "right": str(line.right().betrag),
    }


def _holidays(year: int, state: str | None) -> list[str]:
    days = public_holidays(year, state) if state in STATES else nationwide_holidays(year)
    return [day.isoformat() for day in sorted(days)]


def _rates(year: int) -> dict[str, str]:
    """What the words on the page say about the two ways to work out the benefit."""
    parameters = load_parameters(year)
    month, trip, most = (
        Decimal(str(parameters.get(f"employment.company_car_{name}").value))
        for name in ("commute_percent", "trip_percent", "max_trips")
    )
    return {
        "month_percent": str(month),
        "trip_percent": str(trip),
        "trips_per_month": str(int(geteilt_durch(month, trip))),
        "max_trips": str(most),
    }


def _balance(engine: Engine) -> Euro | None:
    found = engine.value("balance")
    return found.value.total if found.status <= Status.PLACEHOLDER else None


def _view(
    session: Session, assessment_id: int, source: str, answers: dict[str, bool | str | None]
) -> dict[str, Any]:
    row = service.get_assessment(session, assessment_id)
    entities = service.entities_of(session, assessment_id)
    entity = next((e for e in entities if e.ref == source and e.source_kind == "employment"), None)
    if entity is None:
        raise service.Problem(404, "Entity not found")
    stored = service.build_assessment(session, row)
    owner = next(s.taxpayer_id for s in stored.sources if s.id == source)
    case = changed(session, row, stored, {f"src.{source}.{name}": given for name, given in answers.items()})
    engine = form_engine(case)
    found = engine.value("form_company_car", owner)
    state = next((str(f.value) for f in case.facts if f.key == f"tp.{owner}.state"), None)
    view: dict[str, Any] = {
        "reduction": None,
        "saving": None,
        "lines": [],
        "refusal": None,
        # For filling in the days; the place of work may be in another state, so the person checks them.
        "holidays": _holidays(row.year, state),
        "rates": _rates(row.year),
    }
    if found.refusal is not None:
        return {**view, "refusal": refusal_view(service.catalogue_of(row.year), found.refusal)}
    if found.status > Status.PLACEHOLDER:
        return view
    sheet: CarSheet = found.value
    with_car = _balance(engine)
    # As if the certificates were taken as they are, for all cars of the person.
    none: dict[str, object] = {
        f"src.{sid}.company_car": False for sid in case.sources_of(owner, "employment")
    }
    without = _balance(form_engine(changed(session, row, case, none)))
    return {
        **view,
        "reduction": str(sheet.reduction.betrag),
        # The tax saved; None while the case has no result yet.
        "saving": str((without - with_car).betrag) if with_car is not None and without is not None else None,
        "lines": [_line(line) for line in sheet.lines if line.source == source],
    }


def create_router(get_session: Callable[[], Any]) -> APIRouter:
    router = APIRouter(prefix="/assessments/{assessment_id}/company-car/{source}")
    Db = Depends(get_session, scope="function")

    @router.post("")
    def show(assessment_id: int, source: str, body: _Answers, session: Session = Db) -> dict[str, Any]:
        """With the answers of the form on top of the stored ones."""
        try:
            return _view(session, assessment_id, source, body.answers)
        except (RegelJahrFehlt, RegelFehler):
            raise service.Problem(422, "No tax rules for this year") from None

    return router
