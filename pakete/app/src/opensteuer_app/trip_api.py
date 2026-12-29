"""`/assessments/{id}/trips/{source}`: business trips one by one, in place of the yearly totals.

Every change answers with the whole list, what each trip brings and all facts, so that the client needs no
further request. `/preview` shows what a trip would bring and stores nothing. Spec: docs/app/e4d-trips.md.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from secrets import token_hex
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from steuerkern.geld import Euro

from opensteuer_app import service, trip_book
from opensteuer_app.trip_rules import (
    MAX_PLACES,
    ZERO,
    Day,
    Hand,
    Outcome,
    Trip,
    TripIn,
    facts_of,
    long_stays,
    outcome_of,
    problem_of,
    stays_from_january,
)

__all__ = ["create_router", "follow_company_car"]

# Sources that ask the yearly questions about trips; only an employer pays meals, money back or a company car.
_KINDS = {"employment", "business", "self_employed", "agriculture"}
MAX_TRIPS = 500


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class _WayIn(_Body):
    origin: Hand = "user"
    way: Literal["trips", "totals"]
    # The person agreed that the trips replace what was typed in.
    replace: bool = False


class _CarIn(_Body):
    company_car: bool


class _TripsIn(_Body):
    origin: Hand = "user"
    trips: Annotated[list[TripIn], Field(min_length=1, max_length=MAX_TRIPS)]
    replace: bool = False


class _TripChange(_Body):
    origin: Hand = "user"
    trip: TripIn
    replace: bool = False


class _PreviewIn(_Body):
    trip: TripIn
    # The trip that is being changed.
    id: str | None = None


class _Trips:
    """The trips for one source, with the answers they fill."""

    def __init__(
        self, session: Session, assessment_id: int, source: str, *, change: bool, origin: Hand = "user"
    ) -> None:
        get = service.get_open_assessment if change else service.get_assessment
        self.session, self.source, self.origin = session, source, origin
        self.row = get(session, assessment_id)
        entity = next((e for e in service.entities_of(session, assessment_id) if e.ref == source), None)
        if entity is None or entity.source_kind not in _KINDS:
            raise service.Problem(404, "Entity not found")
        self.employed = entity.source_kind == "employment"
        self.book = trip_book.load_book(session, assessment_id, source)
        self.company_car = self._company_car()

    @property
    def car_key(self) -> str:
        """The question about the company car stands early in the topic "Arbeit"."""
        return f"src.{self.source}.company_car"

    def _company_car(self) -> bool | None:
        """Whether there is a company car for such trips; None while nobody has said so."""
        if not self.employed:
            return None
        facts = service.facts_view(self.session, self.row)
        given = next(
            (f["current"]["value"] for f in facts if f["key"] == self.car_key and f["current"]), None
        )
        return given if isinstance(given, bool) else None

    # -- the answers --------------------------------------------------------------------------------------

    def answers(self) -> dict[str, bool | str]:
        """What is stored in the yearly questions, by the last part of the key."""
        prefix = f"src.{self.source}."
        return {
            fact["key"].removeprefix(prefix): fact["current"]["value"]
            for fact in service.facts_view(self.session, self.row)
            if fact["key"].startswith(prefix)
            and fact["current"] is not None
            and trip_book.is_own(fact["key"].removeprefix(prefix))
        }

    def typed(self) -> dict[str, bool | str]:
        """Answers that do not come from the trips. A bare 0 or "no" is nothing anybody would miss."""
        now, written = self.answers(), self.book.written
        found = {name: value for name, value in now.items() if value != written.get(name)}
        gone = {name: value for name, value in written.items() if name not in now}
        return {
            name: value
            for name, value in {**gone, **found}.items()
            if name != "business_travel" and (written or value not in (False, "0", "0.00"))
        }

    def store(self, name: str, value: bool | str | None) -> None:
        # `typed` has asked whether anything of the person may go.
        key = f"src.{self.source}.{name}"
        service.change_fact(self.session, self.row, key, value, self.origin, replace=True)

    def write(self) -> None:
        """Brings the answers in line with the trips."""
        outcomes = self.outcomes()
        facts = facts_of(outcomes, self.company_car)
        if int(str(facts.get("trip_abroad_items", "0"))) > MAX_PLACES:
            raise service.Problem(422, "too_many_places")
        before = self.answers()
        for name in before:
            # The tile has said yes to the question whether there were trips at all.
            if name not in facts and name != "business_travel":
                self.store(name, None)
        for name, value in facts.items():
            if before.get(name) != value:
                self.store(name, value)
        now = self.answers()
        self.book.written = {name: now[name] for name in facts if name in now}

    def outcomes(self) -> list[Outcome]:
        return outcome_of(self.book.trips, self.row.year, self.company_car)

    # -- changes ------------------------------------------------------------------------------------------

    def choose(self, body: _WayIn) -> None:
        if body.way == "trips":
            typed = self.typed()
            if typed and not body.replace:
                raise service.Problem(409, "existing_needed")
            if typed:
                self.book.before = {k: v for k, v in self.answers().items() if k != "business_travel"}
            self.book.way = "trips"
            self.write()
            return
        self.book.way = "totals"
        if not self.book.trips and self.book.before:
            for name, value in self.book.before.items():
                self.store(name, value)
            self.book.before = {}

    def may_change(self, *, replace: bool) -> None:
        if self.book.way != "trips":
            raise service.Problem(409, "totals")
        if self.typed() and not replace:
            raise service.Problem(409, "existing_needed")

    def checked(self, new: TripIn, trip_id: str | None = None) -> Trip:
        given = new.km or new.meals or new.car_needed or Euro(new.refund) != ZERO
        if not self.employed and given:
            raise service.Problem(422, "employer_only")
        trip = Trip(id=trip_id or token_hex(6), origin=self.origin, **new.model_dump())
        if problem := problem_of(trip, self.book.trips, self.row.year):
            raise service.Problem(422, problem)
        return trip

    def add(self, trips: list[TripIn]) -> None:
        for new in trips:
            self.book.trips.append(self.checked(new))
        if len(self.book.trips) > MAX_TRIPS:
            raise service.Problem(422, "too_many")

    def position(self, trip_id: str, *, replace: bool) -> int:
        """Where the trip stands that is to change; an assistant asks before it is one of the person."""
        at = next((i for i, trip in enumerate(self.book.trips) if trip.id == trip_id), None)
        if at is None:
            raise service.Problem(404, "No such trip")
        if self.origin == service.ASSISTANT and self.book.trips[at].origin == "user" and not replace:
            raise service.Problem(409, service.KEPT)
        return at

    # -- what the client sees -----------------------------------------------------------------------------

    def view(self) -> dict[str, Any]:
        outcomes, trips, year = self.outcomes(), self.book.trips, self.row.year
        total = ZERO
        for outcome in outcomes:
            total = total + outcome.amount
        return {
            "way": self.book.way,
            "employed": self.employed,
            "company_car": self.company_car,
            "trips": [_shown(outcome) for outcome in outcomes],
            # As in the engine: too much money back never makes the costs negative.
            "total": str(max(ZERO, total).betrag),
            "long_stays": long_stays(trips, year),
            "from_january": stays_from_january(trips, year),
            # Whether answers would be replaced that the trips did not write.
            "typed": bool(self.typed()),
        }

    def stored(self) -> dict[str, Any]:
        trip_book.save_book(self.session, self.row.id, self.source, self.book)
        return {"view": self.view(), "facts": service.facts_view(self.session, self.row)}


def follow_company_car(session: Session, assessment_id: int, changed: Mapping[str, str]) -> None:
    """The kilometres of the own car count only without a company car, so the trips follow a changed answer.
    Figures that somebody typed in since then stay; the list says that they differ. `changed`: whose hand
    changed which key; what the trips write then comes from the same hand."""
    sources = {key.split(".")[1]: origin for key, origin in changed.items() if key.endswith(".company_car")}
    for source, way in trip_book.ways_of(session, assessment_id).items():
        if source not in sources or way != "trips":
            continue
        hand: Hand = "assistant" if sources[source] == service.ASSISTANT else "user"
        trips = _Trips(session, assessment_id, source, change=True, origin=hand)
        if not trips.typed():
            trips.write()
            trip_book.save_book(session, assessment_id, source, trips.book)


def _day(day: Day) -> dict[str, Any]:
    return {
        "date": day.date.isoformat(),
        "kind": day.kind,
        "country": day.country,
        "amount": str(day.amount.betrag),
        "meals": sorted(day.meals),
        "why": day.why if day.kind == "none" else None,
    }


def _shown(outcome: Outcome) -> dict[str, Any]:
    return {
        "trip": outcome.trip.model_dump(mode="json"),
        "stayed": outcome.trip.stayed(),
        "days": [_day(day) for day in outcome.days],
        "food": str(outcome.food.betrag),
        "car": str(outcome.car.betrag),
        "amount": str(outcome.amount.betrag),
    }


def create_router(get_session: Callable[[], Any]) -> APIRouter:
    router = APIRouter(prefix="/assessments/{assessment_id}/trips/{source}")
    # Commits before the response leaves, see api.py.
    Db = Depends(get_session, scope="function")

    @router.get("")
    def show(assessment_id: int, source: str, session: Session = Db) -> dict[str, Any]:
        return _Trips(session, assessment_id, source, change=False).view()

    @router.put("/way")
    def choose(assessment_id: int, source: str, body: _WayIn, session: Session = Db) -> dict[str, Any]:
        """Trip by trip, or the totals of the year. Nothing is lost: the trips stay, and so do the numbers."""
        trips = _Trips(session, assessment_id, source, change=True, origin=body.origin)
        trips.choose(body)
        return trips.stored()

    @router.put("/company-car")
    def company_car(assessment_id: int, source: str, body: _CarIn, session: Session = Db) -> dict[str, Any]:
        trips = _Trips(session, assessment_id, source, change=True)
        if not trips.employed:
            raise service.Problem(422, "employer_only")
        trips.may_change(replace=False)
        service.change_fact(session, trips.row, trips.car_key, body.company_car, "user")
        trips.company_car = body.company_car
        trips.write()
        return trips.stored()

    @router.post("/preview")
    def preview(assessment_id: int, source: str, body: _PreviewIn, session: Session = Db) -> dict[str, Any]:
        """What the trip brings beside the others; nothing is stored."""
        trips = _Trips(session, assessment_id, source, change=False)
        new = trips.checked(body.trip, body.id)
        trips.book.trips = [trip for trip in trips.book.trips if trip.id != new.id] + [new]
        return next(_shown(outcome) for outcome in trips.outcomes() if outcome.trip.id == new.id)

    @router.post("", status_code=201)
    def add(assessment_id: int, source: str, body: _TripsIn, session: Session = Db) -> dict[str, Any]:
        trips = _Trips(session, assessment_id, source, change=True, origin=body.origin)
        trips.may_change(replace=body.replace)
        trips.add(body.trips)
        trips.write()
        return trips.stored()

    @router.put("/{trip_id}")
    def change(
        assessment_id: int, source: str, trip_id: str, body: _TripChange, session: Session = Db
    ) -> dict[str, Any]:
        trips = _Trips(session, assessment_id, source, change=True, origin=body.origin)
        trips.may_change(replace=body.replace)
        trips.book.trips[trips.position(trip_id, replace=body.replace)] = trips.checked(body.trip, trip_id)
        trips.write()
        return trips.stored()

    @router.delete("/{trip_id}")
    def remove(
        assessment_id: int,
        source: str,
        trip_id: str,
        replace: bool = False,
        origin: Hand = "user",
        session: Session = Db,
    ) -> dict[str, Any]:
        trips = _Trips(session, assessment_id, source, change=True, origin=origin)
        trips.may_change(replace=replace)
        del trips.book.trips[trips.position(trip_id, replace=replace)]
        trips.write()
        return trips.stored()

    return router
