"""FastAPI application: JSON over HTTP, English paths. No authentication (self-hosting on localhost)."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator, Sequence
from dataclasses import fields, is_dataclass
from datetime import date
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import Body, Depends, FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker
from starlette.middleware.trustedhost import TrustedHostMiddleware
from steuerkern import calculate
from steuerkern.engine import Engine
from steuerkern.geld import Euro
from steuerkern.model import Carryforward
from steuerkern.regeln import RegelFehler, RegelJahrFehlt

from opensteuer_app import (
    access,
    advice,
    assistant,
    bank_api,
    bank_book,
    calendar_import,
    car_api,
    commute,
    connect,
    crypto_api,
    crypto_book,
    disclaimer,
    documents,
    earned,
    explanations,
    filing,
    filing_years,
    laundry,
    library,
    service,
    takeover,
    trip_api,
    trip_book,
    updates,
)
from opensteuer_app.assist.blocks import balance_of
from opensteuer_app.assist.history import AnswerMarks
from opensteuer_app.assist.settings import settings_file
from opensteuer_app.catalogue import available_years, parameter_view
from opensteuer_app.database import (
    AssessmentRow,
    CarryforwardRow,
    ChildLinkRow,
    ClaimRow,
    EntityRow,
    FactRow,
    HouseholdRow,
    SubmissionRow,
    make_session_factory,
    update_tables,
)
from opensteuer_app.forms import build_forms, load_forms
from opensteuer_app.overview import build_overview, empty_overview, filing_state, usual_year
from opensteuer_app.refusals import refusal_view, refusal_views
from opensteuer_app.replaced_answers import replace_stored
from opensteuer_app.rule_data import per_data_set
from opensteuer_app.trip_rules import Hand
from opensteuer_app.what_if import what_if as calculate_changed

__all__ = ["create_app"]

_log = logging.getLogger(__name__)


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HouseholdIn(_Body):
    name: str


class AssessmentIn(_Body):
    year: int
    filing: Literal["single", "joint", "separate"]
    label: str = ""


class AssessmentPatch(_Body):
    label: str | None = None
    interview: dict[str, Any] | None = None


class OtherYearIn(_Body):
    """`person`: the one of a couple who files alone now; `partner`: name of somebody who joins."""

    year: int
    filing: Literal["single", "joint", "separate"] | None = None
    person: str | None = None
    partner: str | None = None
    label: str | None = None


class PeopleIn(_Body):
    label: str
    people: dict[str, str] = {}


class LinkIn(_Body):
    taxpayer_id: str
    relation: Literal["own", "foster", "step_or_grandparent"] = "own"


class EntityIn(_Body):
    kind: Literal["taxpayer", "child", "source"]
    id: str
    label: str | None = None
    taxpayer_id: str | None = None
    source_kind: (
        Literal["employment", "business", "self_employed", "pension", "rental", "agriculture"] | None
    ) = None
    links: list[LinkIn] = []


class FactIn(_Body):
    value: bool | int | str
    origin: str = "user"


class FactChange(_Body):
    key: str
    value: bool | int | str | None
    origin: str = "user"
    # An assistant says so before it takes the place of what the person answered.
    replace: bool = False


class ItemIn(_Body):
    """Entry `n` of the list whose length is the answer `key`."""

    key: str
    n: int
    origin: Hand = "user"


class ChangesIn(_Body):
    """What one step of the interview stores: entities first, then facts and addresses (None
    removes), then removals."""

    add: list[EntityIn] = []
    facts: list[FactChange] = []
    addresses: dict[str, str | None] = {}
    remove: list[str] = []
    remove_items: list[ItemIn] = []
    interview: dict[str, Any] | None = None


class ScenariosIn(_Body):
    """Other answers to calculate with, one set for each scenario; None takes an answer away."""

    scenarios: Annotated[list[dict[str, bool | int | str | None]], Field(min_length=1, max_length=20)]


class AskedAdvice(_Body):
    id: str
    # Person it is about, or "hh".
    owner: str


class SavingIn(_Body):
    advice: list[AskedAdvice] = Field(max_length=100)


class ClaimIn(_Body):
    entity_id: str | None = None
    value: bool | str = True


@per_data_set
def _catalogue_json(year: int) -> bytes:
    """Kept as text: it is large, the first thing every page asks for, and always the same."""
    return bytes(JSONResponse(jsonable_encoder(service.catalogue_of(year).as_payload())).body)


def _statute_citation(catalogue: Any, name: str, engine_citation: str) -> str:
    """Statute references only: the catalogue override, else the parts that start with a section sign."""
    text = catalogue.nodes.get(name)
    if text is not None and text.citation:
        return text.citation
    parts = [part.strip() for part in engine_citation.split(";") if part.strip().startswith("§")]
    return re.sub(r"\bto\b", "bis", "; ".join(parts))


def _plain(value: Any) -> Any:
    """JSON form of an engine value: money and decimals as strings, dataclasses as objects."""
    if isinstance(value, Euro):
        return str(value.betrag)
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.name.lower()
    if is_dataclass(value) and not isinstance(value, type):
        result = {f.name: _plain(getattr(value, f.name)) for f in fields(value)}
        if hasattr(value, "total"):
            result["total"] = _plain(value.total)
        return result
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, list | tuple | set | frozenset):
        return [_plain(v) for v in value]
    return value


def _entity_view(row: EntityRow) -> dict[str, Any]:
    return {
        "id": row.ref,
        "kind": row.kind,
        "label": row.label,
        "taxpayer_id": row.taxpayer_ref,
        "source_kind": row.source_kind,
        "address": row.address,
    }


def _assessment_view(session: Session, row: AssessmentRow) -> dict[str, Any]:
    return {
        "id": row.id,
        "household_id": row.household_id,
        "year": row.year,
        "filing": row.filing,
        "label": row.label,
        "interview": json.loads(row.interview or "{}", parse_float=Decimal),
        "previous": json.loads(row.previous, parse_float=Decimal) if row.previous else None,
        "entities": [_entity_view(e) for e in service.entities_of(session, row.id)],
        "child_links": [
            {"child_id": link.child_ref, "taxpayer_id": link.taxpayer_ref, "relation": link.relation}
            for link in service.links_of(session, row.id)
        ],
        "submission": filing.submission_note(session, row),
        # How the business trips are entered, by source.
        "trips": trip_book.ways_of(session, row.id),
    }


def _question_of(catalogue: Any, text: str) -> dict[str, Any]:
    key, _, rest = text.partition(" (")
    return catalogue.question(key, rest.rstrip(")") or None)


def _add_entity(session: Session, assessment: AssessmentRow, body: EntityIn) -> EntityRow:
    if not service.ID_PATTERN.match(body.id):
        raise service.Problem(422, "The id must be lower case letters, digits and hyphens")
    return service.add_entity(
        session,
        assessment,
        kind=body.kind,
        ref=body.id,
        label=body.label,
        taxpayer_ref=body.taxpayer_id,
        source_kind=body.source_kind,
        links=[(link.taxpayer_id, link.relation) for link in body.links],
    )


def _delete_assessment(session: Session, row: AssessmentRow) -> None:
    crypto_book.delete_books(session, row.id)
    bank_book.delete_book(session, row.id)
    trip_book.delete_books(session, row.id)
    for table in (FactRow, ClaimRow, CarryforwardRow, ChildLinkRow, EntityRow, SubmissionRow):
        session.execute(delete(table).where(table.assessment_id == row.id))
    session.delete(row)


LOCAL_HOSTS = ("localhost", "127.0.0.1", "[::1]", "testserver")


def create_app(
    database_url: str = "sqlite:///opensteuer.db",
    allowed_hosts: Sequence[str] = (),
    web_dir: Path | None = None,
    password_file: Path | None = None,
) -> FastAPI:
    """`allowed_hosts` extends the accepted Host headers (protection against DNS rebinding).

    With `password_file` everything asks for the password in it (access.py), under whatever name the
    server is reached: a foreign page that points its name here has no session.
    With `web_dir` the built single page app is served at `/` and the API moves under `/api`.
    """
    hosts = ["*"] if password_file else [*LOCAL_HOSTS, *allowed_hosts]
    door = access.Door(password_file) if password_file else None
    api = _create_api(database_url, hosts, door, allowed_hosts)
    if web_dir is None:
        return api
    root = web_dir.resolve()
    if not root.joinpath("index.html").is_file():
        raise ValueError(f"{web_dir} does not contain a built web app (index.html missing)")
    app = FastAPI(title="opensteuer", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)
    app.mount("/api", api)

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        target = root.joinpath(path).resolve()
        if path and target.is_file() and target.is_relative_to(root):
            return FileResponse(target)
        return FileResponse(root.joinpath("index.html"))

    return app


def _create_api(
    database_url: str, hosts: Sequence[str], door: access.Door | None, allowed_hosts: Sequence[str]
) -> FastAPI:
    factory: sessionmaker[Session] = make_session_factory(database_url)
    store = updates.Store(updates.rules_folder(database_url))
    marks = AnswerMarks()

    def start() -> None:
        store.start()
        with factory.begin() as session:
            replace_stored(session)

    def reopen() -> None:
        """Goes on with the file that now lies at the place of the database (browser.py).

        Whatever the app holds in memory and must not outlive its data has to be renewed here. The browser
        edition gives everybody the same memory to start from, so that goes for every secret as well.
        """
        engine = factory.kw["bind"]
        engine.dispose()
        update_tables(engine)
        marks.renew()
        start()

    start()
    app = FastAPI(
        title="opensteuer",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        dependencies=[Depends(updates.pin_request(store, factory))],
    )
    app.state.engine, app.state.reopen = factory.kw["bind"], reopen
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)

    if door is not None:
        app.add_middleware(access.Guard, door=door)
    app.include_router(access.create_router(door, allowed_hosts))

    def get_session() -> Iterator[Session]:
        with factory() as session:
            try:
                yield session
                session.commit()
            except Exception:
                session.rollback()
                raise

    # Commits before the response leaves; the default ends the session after it, so that a client could
    # get its answer before its own data is there.
    Db = Depends(get_session, scope="function")

    @app.exception_handler(service.Problem)
    async def _problem(_: Request, error: service.Problem) -> JSONResponse:
        fields = {"fields": error.fields} if error.fields else {}
        return JSONResponse({"detail": error.detail, **fields}, status_code=error.status)

    @app.exception_handler(updates.UpdateProblem)
    async def _update_problem(_: Request, error: updates.UpdateProblem) -> JSONResponse:
        _log.warning("Update refused (%s): %s", error.code, error)
        return JSONResponse({"detail": error.code}, status_code=error.status)

    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        # Only location and message: the submitted value (`input`) is never echoed back.
        detail = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in error.errors()]
        return JSONResponse({"detail": detail}, status_code=422)

    # -- households and assessments --------------------------------------------------------------
    @app.post("/households", status_code=201)
    def create_household(body: HouseholdIn, session: Session = Db) -> dict[str, Any]:
        row = HouseholdRow(name=body.name)
        session.add(row)
        session.flush()
        return {"id": row.id, "name": row.name}

    @app.get("/households")
    def list_households(session: Session = Db) -> list[dict[str, Any]]:
        return [
            {"id": h.id, "name": h.name}
            for h in session.scalars(select(HouseholdRow).order_by(HouseholdRow.id))
        ]

    @app.post("/households/{household_id}/assessments", status_code=201)
    def create_assessment(household_id: int, body: AssessmentIn, session: Session = Db) -> dict[str, Any]:
        household = service.get_household(session, household_id)
        service.catalogue_of(body.year)
        row = AssessmentRow(household_id=household.id, year=body.year, filing=body.filing, label=body.label)
        session.add(row)
        session.flush()
        return _assessment_view(session, row)

    @app.get("/households/{household_id}/assessments")
    def list_assessments(household_id: int, session: Session = Db) -> list[dict[str, Any]]:
        service.get_household(session, household_id)
        rows = session.scalars(
            select(AssessmentRow).where(AssessmentRow.household_id == household_id).order_by(AssessmentRow.id)
        )
        return [_assessment_view(session, r) for r in rows]

    @app.get("/assessments/{assessment_id}")
    def get_assessment(assessment_id: int, session: Session = Db) -> dict[str, Any]:
        return _assessment_view(session, service.get_assessment(session, assessment_id))

    @app.patch("/assessments/{assessment_id}")
    def patch_assessment(assessment_id: int, body: AssessmentPatch, session: Session = Db) -> dict[str, Any]:
        row = service.get_assessment(session, assessment_id)
        if body.label is not None:
            row.label = body.label
        if body.interview is not None:
            row.interview = json.dumps(body.interview)
        return _assessment_view(session, row)

    @app.delete("/assessments/{assessment_id}", status_code=204)
    def delete_assessment(assessment_id: int, session: Session = Db) -> None:
        _delete_assessment(session, service.get_assessment(session, assessment_id))

    @app.post("/assessments/{assessment_id}/years", status_code=201)
    def start_other_year(assessment_id: int, body: OtherYearIn, session: Session = Db) -> dict[str, Any]:
        """A case of the same people for another year, with their lasting data and without any amount."""
        source = service.get_assessment(session, assessment_id)
        return _assessment_view(session, takeover.start_other_year(session, source, **body.model_dump()))

    @app.patch("/assessments/{assessment_id}/people")
    def rename_people(assessment_id: int, body: PeopleIn, session: Session = Db) -> dict[str, Any]:
        """Changes the names of these people in all their years."""
        row = service.get_assessment(session, assessment_id)
        takeover.rename_people(session, row, body.label, body.people)
        return _assessment_view(session, row)

    @app.delete("/assessments/{assessment_id}/people", status_code=204)
    def delete_people(assessment_id: int, session: Session = Db) -> None:
        """Deletes all years of these people."""
        years = takeover.years_of(session, service.get_assessment(session, assessment_id))
        household_id = years[0].household_id
        for row in years:
            _delete_assessment(session, row)
        session.flush()
        left = select(AssessmentRow).where(AssessmentRow.household_id == household_id)
        if session.scalars(left).first() is None:
            session.delete(service.get_household(session, household_id))

    @app.post("/assessments/{assessment_id}/changes")
    def store_changes(assessment_id: int, body: ChangesIn, session: Session = Db) -> dict[str, Any]:
        """Everything one step stores, in one transaction: a single invalid part leaves nothing behind.

        Answers with the case and its facts, so that the client needs no further request to go on.
        """
        row = service.get_open_assessment(session, assessment_id)
        for entity in body.add:
            _add_entity(session, row, entity)

        def store(key: str, change: FactChange) -> None:
            service.change_fact(session, row, key, change.value, change.origin, replace=change.replace)

        service.for_each_key(((change.key, change) for change in body.facts), store)
        for ref, address in body.addresses.items():
            service.set_address(session, row, ref, address)
        for ref in body.remove:
            service.delete_entity(session, row, ref)
        for item in body.remove_items:
            takeover.remove_item(session, row, item.key, item.n, item.origin)
        if body.interview is not None:
            row.interview = json.dumps(body.interview)
        session.flush()
        trip_book.forget_deleted(session, row.id)
        trip_api.follow_company_car(session, row.id, {change.key: change.origin for change in body.facts})
        return {"assessment": _assessment_view(session, row), "facts": service.facts_view(session, row)}

    # -- entities ---------------------------------------------------------------------------------
    @app.post("/assessments/{assessment_id}/entities", status_code=201)
    def add_entity(assessment_id: int, body: EntityIn, session: Session = Db) -> dict[str, Any]:
        row = service.get_open_assessment(session, assessment_id)
        return _entity_view(_add_entity(session, row, body))

    @app.delete("/assessments/{assessment_id}/entities/{entity_id}", status_code=204)
    def delete_entity(assessment_id: int, entity_id: str, session: Session = Db) -> None:
        service.delete_entity(session, service.get_open_assessment(session, assessment_id), entity_id)

    # -- facts ------------------------------------------------------------------------------------
    @app.put("/assessments/{assessment_id}/facts/{key}")
    def put_fact(assessment_id: int, key: str, body: FactIn, session: Session = Db) -> dict[str, Any]:
        row = service.put_fact(
            session, service.get_open_assessment(session, assessment_id), key, body.value, body.origin
        )
        trip_api.follow_company_car(session, assessment_id, {key: body.origin})
        return {"key": key, "origin": row.origin, "id": row.id}

    @app.delete("/assessments/{assessment_id}/facts/{key}", status_code=204)
    def delete_fact(assessment_id: int, key: str, origin: str = "user", session: Session = Db) -> None:
        service.delete_fact(session, service.get_open_assessment(session, assessment_id), key, origin)
        trip_api.follow_company_car(session, assessment_id, {key: origin})

    @app.get("/assessments/{assessment_id}/facts")
    def list_facts(assessment_id: int, session: Session = Db) -> list[dict[str, Any]]:
        return service.facts_view(session, service.get_assessment(session, assessment_id))

    # -- claims and carry-forwards ------------------------------------------------------------------
    @app.put("/assessments/{assessment_id}/claims/{kind}", status_code=204)
    def put_claim(assessment_id: int, kind: str, body: ClaimIn, session: Session = Db) -> None:
        service.put_claim(
            session, service.get_open_assessment(session, assessment_id), kind, body.entity_id, body.value
        )

    @app.delete("/assessments/{assessment_id}/claims/{kind}", status_code=204)
    def delete_claim(assessment_id: int, kind: str, entity: str | None = None, session: Session = Db) -> None:
        service.delete_claim(session, service.get_open_assessment(session, assessment_id), kind, entity)

    @app.put("/assessments/{assessment_id}/carryforwards", status_code=204)
    def put_carryforwards(
        assessment_id: int, items: Annotated[list[Carryforward], Body()], session: Session = Db
    ) -> None:
        service.replace_carryforwards(session, service.get_open_assessment(session, assessment_id), items)

    # -- result, derivation ---------------------------------------------------------------------------
    @app.get("/assessments/{assessment_id}/result")
    def result(assessment_id: int, session: Session = Db) -> dict[str, Any]:
        row = service.get_assessment(session, assessment_id)
        catalogue = service.catalogue_of(row.year)
        try:
            outcome = calculate(service.build_assessment(session, row), trace=False)
        except (RegelJahrFehlt, RegelFehler):
            raise service.Problem(422, f"No tax rules for year {row.year}") from None
        return {
            "status": outcome.status.label,
            "balance": _plain(outcome.values.get("balance")),
            "values": {name: _plain(value) for name, value in outcome.values.items()},
            "missing": [_question_of(catalogue, text) for text in outcome.missing],
            "unsupported": refusal_views(catalogue, outcome.refusals),
            "parameters_unchecked": list(outcome.parameters_unchecked),
        }

    @app.get("/assessments/{assessment_id}/overview")
    def overview(assessment_id: int, session: Session = Db) -> dict[str, Any]:
        row = service.get_assessment(session, assessment_id)
        catalogue = service.catalogue_of(row.year)
        try:
            assessment = service.build_assessment(session, row)
        except service.Problem:
            return empty_overview(row.year)  # not all people entered yet
        try:
            engine = Engine(assessment, trace=True)
            return build_overview(engine, catalogue, _statute_citation)
        except (RegelJahrFehlt, RegelFehler):
            raise service.Problem(422, f"No tax rules for year {row.year}") from None

    @app.post("/assessments/{assessment_id}/saving")
    def saving(assessment_id: int, body: SavingIn, session: Session = Db) -> dict[str, Any]:
        """What the asked advice would bring in this case; a calculation, nothing is stored."""
        row = service.get_assessment(session, assessment_id)
        try:
            return advice.saving(session, row, [(item.id, item.owner) for item in body.advice])
        except (RegelJahrFehlt, RegelFehler):
            raise service.Problem(422, f"No tax rules for year {row.year}") from None

    @app.post("/assessments/{assessment_id}/what-if")
    def what_if(assessment_id: int, body: ScenariosIn, session: Session = Db) -> list[dict[str, Any]]:
        """The result with other answers, one scenario after the other; nothing is stored."""
        row = service.get_assessment(session, assessment_id)
        catalogue = service.catalogue_of(row.year)
        results = [calculate_changed(session, row, dict(changes)) for changes in body.scenarios]
        return [
            {
                "balance": None if (balance := balance_of(result)) is None else str(balance.betrag),
                "missing": [text.partition(" (")[0] for text in result.missing],
                "unsupported": refusal_views(catalogue, result.refusals),
            }
            for result in results
        ]

    @app.get("/assessments/{assessment_id}/earned")
    def earned_so_far(assessment_id: int, session: Session = Db) -> dict[str, Any]:
        """What the answers about expenses brought, by area of life; a calculation, nothing is stored."""
        row = service.get_assessment(session, assessment_id)
        try:
            return earned.earned(session, row)
        except (RegelJahrFehlt, RegelFehler):
            raise service.Problem(422, f"No tax rules for year {row.year}") from None

    @app.get("/assessments/{assessment_id}/forms")
    def forms(assessment_id: int, session: Session = Db) -> dict[str, Any]:
        """The lines of the official forms with their values, also for a case that cannot be computed."""
        row = service.get_assessment(session, assessment_id)
        catalogue = service.catalogue_of(row.year)
        labels = {entity.ref: entity.label for entity in service.entities_of(session, assessment_id)}
        try:
            assessment = service.build_assessment(session, row)
        except service.Problem:
            return {
                "year": row.year,
                "available": (register := load_forms(row.year)) is not None and register.complete,
                "forms": [],
                "sources": [],
            }
        try:
            return build_forms(assessment, catalogue, labels)
        except (RegelJahrFehlt, RegelFehler):
            raise service.Problem(422, f"No tax rules for year {row.year}") from None

    @app.get("/assessments/{assessment_id}/derivation/{node}")
    def derivation(
        assessment_id: int,
        node: str,
        entity: str | None = None,
        context: str = "assessment",
        session: Session = Db,
    ) -> dict[str, Any]:
        """Steps behind a value. `context` tells the assessment from side calculations of the same node,
        e.g. the tax on which the solidarity surcharge is based (§ 51a Abs. 2 EStG)."""
        row = service.get_assessment(session, assessment_id)
        catalogue = service.catalogue_of(row.year)
        engine = Engine(service.build_assessment(session, row), trace=True)
        try:
            steps = engine.derivation(node, entity, context)
        except (KeyError, ValueError):
            raise service.Problem(404, "Unknown node or entity") from None
        return {
            "node": node,
            "steps": [
                {
                    "node": step.ref.name,
                    "entity": step.ref.entity_id,
                    "context": step.ref.context,
                    "label": catalogue.nodes[step.ref.name].label
                    if step.ref.name in catalogue.nodes
                    else None,
                    "explanation": catalogue.nodes[step.ref.name].explanation
                    if step.ref.name in catalogue.nodes
                    else None,
                    "citation": _statute_citation(catalogue, step.ref.name, step.citation),
                    "value": _plain(step.value),
                    "status": step.status.label,
                    "inputs": [
                        {"node": r.name, "entity": r.entity_id, "context": r.context} for r in step.inputs
                    ],
                    "facts": [{"key": key, "origin": origin} for key, origin in step.facts],
                    "parameters": [
                        {"key": key, "checked": checked, **parameter_view(row.year, key)}
                        for key, value, checked in step.parameters
                    ],
                    "missing": list(step.missing),
                    "refusal": refusal_view(catalogue, step.refusal) if step.refusal else None,
                }
                for step in steps
            ],
        }

    # -- exchange, catalogue, start check ----------------------------------------------------------------
    @app.get("/assessments/{assessment_id}/export")
    def export(assessment_id: int, session: Session = Db) -> dict[str, Any]:
        return service.export_case(session, service.get_assessment(session, assessment_id))

    @app.post("/households/{household_id}/import", status_code=201)
    def import_case(
        household_id: int, data: Annotated[dict[str, Any], Body()], session: Session = Db
    ) -> dict[str, Any]:
        row = service.import_case(session, service.get_household(session, household_id), data)
        return _assessment_view(session, row)

    @app.post("/import", status_code=201)
    def import_new_case(
        data: Annotated[dict[str, Any], Body()], name: str = "Imported case", session: Session = Db
    ) -> dict[str, Any]:
        """Creates the household and imports in one transaction, so a rejected file leaves nothing behind.

        A year of people who are here already joins their other years."""
        household = HouseholdRow(name=name)
        session.add(household)
        session.flush()
        row = service.import_case(session, household, data)
        takeover.join_known_people(session, row)
        return _assessment_view(session, row)

    @app.get("/catalogue/{year}")
    def catalogue(year: int) -> Response:
        return Response(_catalogue_json(year), media_type="application/json")

    @app.get("/advice/{year}")
    def advice_of_year(year: int) -> list[dict[str, Any]]:
        return advice.as_payload(year)

    @app.get("/catalogue")
    def catalogue_years() -> dict[str, Any]:
        years = available_years()
        today = date.today()
        return {
            "years": list(years),
            "usual": usual_year(years, today),
            "deadlines": {str(year): filing_state(year, today) for year in years},
        }

    @app.get("/earlier-years")
    def earlier(assessment: int | None = None, session: Session = Db) -> dict[str, Any]:
        """The years that have ended and until when each can still be filed; with a case, what its people have
        started or already filed."""
        years, today = available_years(), date.today()
        if assessment is None:
            return filing_years.earlier_years(years, today)
        return filing_years.years_of_people(
            session, service.get_assessment(session, assessment), years, today
        )

    app.include_router(
        assistant.create_router(factory, _statute_citation, settings_file(database_url), marks)
    )
    app.include_router(explanations.create_router())
    app.include_router(disclaimer.create_router(database_url))
    app.include_router(connect.create_router(database_url))
    app.include_router(commute.create_router())
    app.include_router(laundry.create_router())
    app.include_router(library.create_router())
    app.include_router(updates.create_router(store, get_session))
    app.include_router(documents.create_router())
    app.include_router(calendar_import.create_router())
    app.include_router(filing.create_router(Db, store, _statute_citation))
    app.include_router(crypto_api.create_router(get_session))
    app.include_router(bank_api.create_router(get_session))
    app.include_router(trip_api.create_router(get_session))
    app.include_router(car_api.create_router(get_session))

    return app
