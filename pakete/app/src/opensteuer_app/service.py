"""Use cases on the database: entities, append-only facts, claims, carry-forwards, the engine input and
the case exchange format. Errors are `Problem` (HTTP status and a message that never repeats input values).
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session
from steuerkern.model import (
    CLAIM_KINDS,
    ORIGIN_PRIORITY,
    Assessment,
    Carryforward,
    Child,
    ChildLink,
    Claim,
    Fact,
    IncomeSource,
    Taxpayer,
    resolve_facts,
)

from opensteuer_app import bank_book, crypto_book, trip_book
from opensteuer_app.catalogue import Catalogue, load_catalogue
from opensteuer_app.database import (
    AssessmentRow,
    CarryforwardRow,
    ChildLinkRow,
    ClaimRow,
    EntityRow,
    FactRow,
    HouseholdRow,
    write_fact,
)
from opensteuer_app.disclaimer import disclaimer_text
from opensteuer_app.replaced_answers import translate
from opensteuer_app.submission import Submission, is_locked, read_submission, write_submission

__all__ = ["CASE_FORMAT", "Problem", "build_assessment", "export_case", "import_case"]

ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
CASE_FORMAT = "opensteuer-case"
MAX_ADDRESS = 200


class Problem(Exception):
    def __init__(self, status: int, detail: str, fields: dict[str, str] | None = None) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail
        # What is wrong with each answer, by its key, where several came at once.
        self.fields = fields


def for_each_key[T](items: Iterable[tuple[str, T]], do: Callable[[str, T], object]) -> None:
    """Does all of them and then says everything that is wrong, not only the first thing."""
    problems: dict[str, Problem] = {}
    for key, item in items:
        try:
            do(key, item)
        except Problem as problem:
            problems.setdefault(key, problem)
    if problems:
        first = next(iter(problems.values()))
        raise Problem(first.status, first.detail, {key: p.detail for key, p in problems.items()})


def get_household(session: Session, household_id: int) -> HouseholdRow:
    row = session.get(HouseholdRow, household_id)
    if row is None:
        raise Problem(404, "Household not found")
    return row


def get_assessment(session: Session, assessment_id: int) -> AssessmentRow:
    row = session.get(AssessmentRow, assessment_id)
    if row is None:
        raise Problem(404, "Assessment not found")
    return row


def get_open_assessment(session: Session, assessment_id: int) -> AssessmentRow:
    """For writing answers: a return that was sent has to be opened again first."""
    row = get_assessment(session, assessment_id)
    if is_locked(session, assessment_id):
        raise Problem(409, "The return was sent; open it again before changing answers")
    return row


def catalogue_of(year: int) -> Catalogue:
    try:
        return load_catalogue(year)
    except LookupError:
        raise Problem(422, f"No question catalogue for year {year}") from None


def entities_of(session: Session, assessment_id: int) -> list[EntityRow]:
    return list(
        session.scalars(
            select(EntityRow).where(EntityRow.assessment_id == assessment_id).order_by(EntityRow.id)
        )
    )


def links_of(session: Session, assessment_id: int) -> list[ChildLinkRow]:
    return list(
        session.scalars(
            select(ChildLinkRow).where(ChildLinkRow.assessment_id == assessment_id).order_by(ChildLinkRow.id)
        )
    )


# -- entities -------------------------------------------------------------------------------------------


def add_entity(
    session: Session,
    assessment: AssessmentRow,
    *,
    kind: str,
    ref: str,
    label: str | None,
    taxpayer_ref: str | None,
    source_kind: str | None,
    links: list[tuple[str, str]],
    address: str | None = None,
) -> EntityRow:
    existing = {e.ref: e for e in entities_of(session, assessment.id)}
    if ref in existing:
        raise Problem(409, "An entity with this id already exists")
    taxpayers = [e for e in existing.values() if e.kind == "taxpayer"]
    if kind == "taxpayer":
        if len(taxpayers) >= (2 if assessment.filing == "joint" else 1):
            raise Problem(409, f"Filing {assessment.filing} allows no further taxpayer")
    elif kind == "source":
        owner = existing.get(taxpayer_ref or "")
        if owner is None or owner.kind != "taxpayer":
            raise Problem(422, "A source needs the id of an existing taxpayer")
        if source_kind is None:
            raise Problem(422, "A source needs a source_kind")
    elif kind == "child":
        for taxpayer_id, _ in links:
            if existing.get(taxpayer_id) is None or existing[taxpayer_id].kind != "taxpayer":
                raise Problem(422, "A child link points to an unknown taxpayer")
    if kind != "source" and (taxpayer_ref or source_kind):
        raise Problem(422, "taxpayer_ref and source_kind belong to sources only")
    row = EntityRow(
        assessment_id=assessment.id,
        kind=kind,
        ref=ref,
        label=label,
        taxpayer_ref=taxpayer_ref,
        source_kind=source_kind,
    )
    _write_address(row, address)
    session.add(row)
    if kind == "child":
        for taxpayer_id, relation in links:
            session.add(
                ChildLinkRow(
                    assessment_id=assessment.id, child_ref=ref, taxpayer_ref=taxpayer_id, relation=relation
                )
            )
    session.flush()
    return row


def _write_address(row: EntityRow, address: str | None) -> None:
    line = " ".join((address or "").split())
    if line and row.kind == "child":
        raise Problem(422, "Only a taxpayer or a source has an address")
    if len(line) > MAX_ADDRESS:
        raise Problem(422, "The address is too long")
    row.address = line or None


def set_address(session: Session, assessment: AssessmentRow, ref: str, address: str | None) -> None:
    """Home of a taxpayer or place of work of an employer; None or an empty text removes it."""
    row = next((e for e in entities_of(session, assessment.id) if e.ref == ref), None)
    if row is None:
        raise Problem(404, "Entity not found")
    _write_address(row, address)


def _refs_of_key(key: str) -> list[str]:
    parts = key.split(".")
    if parts[0] == "link":
        return parts[1:3]
    return parts[1:2] if parts[0] != "hh" else []


def delete_entity(session: Session, assessment: AssessmentRow, ref: str) -> None:
    entities = entities_of(session, assessment.id)
    target = next((e for e in entities if e.ref == ref), None)
    if target is None:
        raise Problem(404, "Entity not found")
    links = links_of(session, assessment.id)
    if any(c.entity_ref == ref for c in _claims_of(session, assessment.id)):
        raise Problem(409, "A claim still refers to this entity")
    if target.kind == "taxpayer":
        if any(c.taxpayer_ref == ref for c in _carryforwards_of(session, assessment.id)):
            raise Problem(409, "The taxpayer still has carry-forwards")
        if any(e.kind == "source" and e.taxpayer_ref == ref for e in entities):
            raise Problem(409, "The taxpayer still has income sources")
        if any(link.taxpayer_ref == ref for link in links):
            raise Problem(409, "The taxpayer is still linked to a child")
    for link in links:
        if link.child_ref == ref:
            session.delete(link)
    for row in current_rows(session, assessment.id):
        if not row.tombstone and ref in _refs_of_key(row.key):
            write_fact(session, assessment.id, row.key, "null", row.origin, tombstone=True)
    crypto_book.delete_books(session, assessment.id, ref)
    bank_book.forget_person(session, assessment.id, ref)
    trip_book.delete_books(session, assessment.id, ref)
    if assessment.previous:
        previous = json.loads(assessment.previous, parse_float=Decimal)
        previous["values"] = {k: v for k, v in previous["values"].items() if ref not in _refs_of_key(k)}
        assessment.previous = json.dumps(previous)
    session.delete(target)
    session.flush()


# -- facts (append only) --------------------------------------------------------------------------------


def current_rows(session: Session, assessment_id: int) -> list[FactRow]:
    return list(
        session.scalars(
            select(FactRow)
            .where(FactRow.assessment_id == assessment_id, FactRow.superseded_by.is_(None))
            .order_by(FactRow.id)
        )
    )


def resolved_rows(session: Session, assessment_id: int) -> list[FactRow]:
    """The row in effect for each answered key; keys with contradicting answers are left out."""
    rows = [r for r in current_rows(session, assessment_id) if not r.tombstone]
    facts = tuple(
        Fact(key=r.key, value=json.loads(r.value, parse_float=Decimal), origin=r.origin) for r in rows
    )  # type: ignore[arg-type]
    chosen = {key: fact.origin for key, fact in resolve_facts(facts).items() if not fact.conflict}
    return [r for r in rows if chosen.get(r.key) == r.origin]


def history_rows(session: Session, assessment_id: int) -> list[FactRow]:
    return list(
        session.scalars(select(FactRow).where(FactRow.assessment_id == assessment_id).order_by(FactRow.id))
    )


def _claims_of(session: Session, assessment_id: int) -> list[ClaimRow]:
    return list(session.scalars(select(ClaimRow).where(ClaimRow.assessment_id == assessment_id)))


def _carryforwards_of(session: Session, assessment_id: int) -> list[CarryforwardRow]:
    return list(
        session.scalars(select(CarryforwardRow).where(CarryforwardRow.assessment_id == assessment_id))
    )


def check_key(session: Session, assessment: AssessmentRow, key: str) -> tuple[Any, Any]:
    """The catalogue entry for the key, after checking that the entities it names exist."""
    found = catalogue_of(assessment.year).match(key)
    if found is None:
        raise Problem(422, "Unknown fact key")
    entities = {e.ref: e.kind for e in entities_of(session, assessment.id)}
    for group, ref in found.groups.items():
        if group in ("taxpayer", "child", "source") and entities.get(ref) != group:
            raise Problem(422, f"The {group} named in the key does not exist")
    if found.entry.entity == "link" and not any(
        link.child_ref == found.groups["child"] and link.taxpayer_ref == found.groups["taxpayer"]
        for link in links_of(session, assessment.id)
    ):
        raise Problem(422, "The child is not linked to this taxpayer")
    return found.entry, found.groups


# Answers of the person: typed or tapped, and said aloud in the voice interview.
OWN_WORD = ("user", "voice")
ASSISTANT = "assistant"
KEPT = "The person gave another answer; it is only changed with replace"


def _own_word(session: Session, assessment: AssessmentRow, key: str) -> FactRow | None:
    return next(
        (
            row
            for row in current_rows(session, assessment.id)
            if row.key == key and row.origin in OWN_WORD and not row.tombstone
        ),
        None,
    )


def put_fact(
    session: Session,
    assessment: AssessmentRow,
    key: str,
    value: bool | int | str,
    origin: str,
    *,
    replace: bool = False,
) -> FactRow:
    """`replace`: an assistant may take the place of what the person answered. Without it that is refused."""
    if origin not in ORIGIN_PRIORITY:
        raise Problem(422, "Unknown origin")
    entry, _ = check_key(session, assessment, key)
    try:
        normalised = entry.check_value(value)
    except ValueError as error:
        raise Problem(422, str(error)) from None
    if origin == ASSISTANT and (own := _own_word(session, assessment, key)) is not None:
        if own.value == json.dumps(normalised):
            return own  # it stays the word of the person
        if not replace:
            raise Problem(409, KEPT)
    if origin in (*OWN_WORD, ASSISTANT):
        # The last word counts, typed, said or entered by the assistant; two would contradict each other.
        # Without `replace` a word of the person that came in this very moment stays, and it ranks higher.
        weaker = (*OWN_WORD, ASSISTANT) if origin != ASSISTANT or replace else ()
        for row in current_rows(session, assessment.id):
            if row.key == key and row.origin in weaker and row.origin != origin and not row.tombstone:
                write_fact(session, assessment.id, key, "null", row.origin, tombstone=True)
    return write_fact(session, assessment.id, key, json.dumps(normalised), origin, tombstone=False)


def delete_fact(session: Session, assessment: AssessmentRow, key: str, origin: str) -> None:
    live = [
        r
        for r in current_rows(session, assessment.id)
        if r.key == key and r.origin == origin and not r.tombstone
    ]
    if not live:
        raise Problem(404, "No such answer")
    write_fact(session, assessment.id, key, "null", origin, tombstone=True)


def change_fact(
    session: Session,
    assessment: AssessmentRow,
    key: str,
    value: bool | int | str | None,
    origin: str,
    *,
    replace: bool = False,
) -> None:
    """Stores a value; None removes the fact of every origin, so that no hidden value stays in effect."""
    if value is not None:
        put_fact(session, assessment, key, value, origin, replace=replace)
        return
    check_key(session, assessment, key)
    if origin == ASSISTANT and not replace and _own_word(session, assessment, key) is not None:
        raise Problem(409, KEPT)
    for row in current_rows(session, assessment.id):
        if row.key == key and not row.tombstone:
            write_fact(session, assessment.id, key, "null", row.origin, tombstone=True)


def facts_view(session: Session, assessment: AssessmentRow) -> list[dict[str, Any]]:
    rows = history_rows(session, assessment.id)
    live = [
        Fact(key=r.key, value=json.loads(r.value, parse_float=Decimal), origin=r.origin)
        for r in rows
        if _is_live(r)
    ]
    resolved = resolve_facts(tuple(live))
    by_key: dict[str, list[FactRow]] = {}
    for row in rows:
        by_key.setdefault(row.key, []).append(row)
    view: list[dict[str, Any]] = []
    for key in sorted(by_key):
        current = resolved.get(key)
        view.append(
            {
                "key": key,
                "current": None
                if current is None or current.conflict
                else {"value": _plain(current.value), "origin": current.origin},
                "conflict": bool(current and current.conflict),
                "history": [
                    {
                        "id": r.id,
                        "value": None if r.tombstone else json.loads(r.value, parse_float=Decimal),
                        "origin": r.origin,
                        "deleted": r.tombstone,
                        "created_at": r.created_at.isoformat(),
                        "created_by": r.created_by,
                        "superseded_by": r.superseded_by,
                    }
                    for r in by_key[key]
                ],
            }
        )
    return view


def _is_live(row: FactRow) -> bool:
    return row.superseded_by is None and not row.tombstone


def _plain(value: Any) -> Any:
    return str(value) if isinstance(value, Decimal) else value


# -- claims and carry-forwards --------------------------------------------------------------------------


def put_claim(
    session: Session, assessment: AssessmentRow, kind: str, entity_ref: str | None, value: bool | str
) -> None:
    if kind not in CLAIM_KINDS:
        raise Problem(422, "Unknown claim kind")
    if entity_ref is not None and entity_ref not in {e.ref for e in entities_of(session, assessment.id)}:
        raise Problem(422, "The claim names an entity that does not exist")
    delete_claim(session, assessment, kind, entity_ref, missing_ok=True)
    session.add(
        ClaimRow(assessment_id=assessment.id, kind=kind, entity_ref=entity_ref, value=json.dumps(value))
    )
    session.flush()


def delete_claim(
    session: Session,
    assessment: AssessmentRow,
    kind: str,
    entity_ref: str | None,
    *,
    missing_ok: bool = False,
) -> None:
    rows = session.scalars(
        select(ClaimRow).where(
            ClaimRow.assessment_id == assessment.id, ClaimRow.kind == kind, ClaimRow.entity_ref == entity_ref
        )
    ).all()
    if not rows and not missing_ok:
        raise Problem(404, "No such claim")
    for row in rows:
        session.delete(row)
    session.flush()


def replace_carryforwards(session: Session, assessment: AssessmentRow, items: list[Carryforward]) -> None:
    taxpayers = {e.ref for e in entities_of(session, assessment.id) if e.kind == "taxpayer"}
    if any(item.taxpayer_id not in taxpayers for item in items):
        raise Problem(422, "A carry-forward names an unknown taxpayer")
    for row in session.scalars(select(CarryforwardRow).where(CarryforwardRow.assessment_id == assessment.id)):
        session.delete(row)
    for item in items:
        session.add(
            CarryforwardRow(
                assessment_id=assessment.id,
                taxpayer_ref=item.taxpayer_id,
                pot=item.pot,
                amount=str(item.amount),
                origin=item.origin,
            )
        )
    session.flush()


# -- engine input and exchange format -------------------------------------------------------------------


def build_assessment(session: Session, row: AssessmentRow) -> Assessment:
    entities = entities_of(session, row.id)
    facts = tuple(
        Fact(key=r.key, value=json.loads(r.value, parse_float=Decimal), origin=r.origin)  # type: ignore[arg-type]
        for r in current_rows(session, row.id)
        if not r.tombstone
    )
    claims = tuple(
        Claim(kind=c.kind, entity_id=c.entity_ref, value=json.loads(c.value, parse_float=Decimal))
        for c in session.scalars(
            select(ClaimRow).where(ClaimRow.assessment_id == row.id).order_by(ClaimRow.id)
        )
    )
    carry = tuple(
        Carryforward(taxpayer_id=c.taxpayer_ref, pot=c.pot, amount=Decimal(c.amount), origin=c.origin)  # type: ignore[arg-type]
        for c in session.scalars(
            select(CarryforwardRow)
            .where(CarryforwardRow.assessment_id == row.id)
            .order_by(CarryforwardRow.id)
        )
    )
    try:
        return Assessment(
            year=row.year,
            filing=row.filing,  # type: ignore[arg-type]
            taxpayers=tuple(Taxpayer(id=e.ref) for e in entities if e.kind == "taxpayer"),
            children=tuple(Child(id=e.ref) for e in entities if e.kind == "child"),
            child_links=tuple(
                ChildLink(child_id=link.child_ref, taxpayer_id=link.taxpayer_ref, relation=link.relation)  # type: ignore[arg-type]
                for link in links_of(session, row.id)
            ),
            sources=tuple(
                IncomeSource(id=e.ref, taxpayer_id=e.taxpayer_ref or "", kind=e.source_kind)  # type: ignore[arg-type]
                for e in entities
                if e.kind == "source"
            ),
            facts=facts,
            claims=claims,
            carryforwards=carry,
        )
    except ValidationError:
        needed = 2 if row.filing == "joint" else 1
        raise Problem(409, f"The assessment needs {needed} taxpayer(s) before it can be calculated") from None


class Remembered(BaseModel):
    """What a case keeps of the other year it was started from (takeover.py); shown, never calculated with."""

    model_config = ConfigDict(extra="forbid")

    year: int
    values: dict[str, bool | str] = {}
    carryforwards: list[Carryforward] = []
    complete: bool = True


def _remembered(session: Session, row: AssessmentRow, data: Any) -> str:
    """The checked JSON text of `previous` in a case file."""
    try:
        previous = Remembered.model_validate(data)
        for key, value in previous.values.items():
            entry, _ = check_key(session, row, key)
            previous.values[key] = entry.check_value(value)
    except ValueError:  # also a ValidationError
        raise Problem(422, "Invalid case at: labels.previous") from None
    return previous.model_dump_json()


class _RawCase(BaseModel):
    """The `assessment` part of a case file. Unlike `Assessment` it admits work in progress (for example a
    joint filing with one taxpayer so far); consistency is enforced while the rows are created."""

    model_config = ConfigDict(extra="forbid")

    year: int
    filing: Literal["single", "joint", "separate"]
    taxpayers: list[Taxpayer] = []
    children: list[Child] = []
    child_links: list[ChildLink] = []
    sources: list[IncomeSource] = []
    facts: list[Fact] = []
    claims: list[Claim] = []
    carryforwards: list[Carryforward] = []
    holdings: list[Any] = []


def export_case(session: Session, row: AssessmentRow) -> dict[str, Any]:
    """Raw dump of the stored case; it is not validated as an `Assessment`, so work in progress exports."""
    entities = entities_of(session, row.id)
    household = session.get(HouseholdRow, row.household_id)
    sent = read_submission(session, row.id)
    labels = {e.ref: e.label for e in entities if e.label}
    facts = [
        {"key": r.key, "value": _plain(json.loads(r.value, parse_float=Decimal)), "origin": r.origin}
        for r in current_rows(session, row.id)
        if not r.tombstone
    ]
    return {
        "format": CASE_FORMAT,
        "version": 1,
        "disclaimer": disclaimer_text(),
        "labels": {
            "household": household.name if household else "",
            "assessment": row.label,
            "interview": json.loads(row.interview or "{}", parse_float=Decimal),
            "entities": labels,
            "addresses": {e.ref: e.address for e in entities if e.address},
            "submission": None if sent is None else sent.model_dump(mode="json"),
        }
        | ({"previous": json.loads(row.previous, parse_float=Decimal)} if row.previous else {}),
        "assessment": {
            "year": row.year,
            "filing": row.filing,
            "taxpayers": [{"id": e.ref} for e in entities if e.kind == "taxpayer"],
            "children": [{"id": e.ref} for e in entities if e.kind == "child"],
            "child_links": [
                {"child_id": k.child_ref, "taxpayer_id": k.taxpayer_ref, "relation": k.relation}
                for k in links_of(session, row.id)
            ],
            "sources": [
                {"id": e.ref, "taxpayer_id": e.taxpayer_ref, "kind": e.source_kind}
                for e in entities
                if e.kind == "source"
            ],
            "facts": facts,
            "claims": [
                {"kind": c.kind, "entity_id": c.entity_ref, "value": json.loads(c.value, parse_float=Decimal)}
                for c in _claims_of(session, row.id)
            ],
            "carryforwards": [
                {"taxpayer_id": c.taxpayer_ref, "pot": c.pot, "amount": c.amount, "origin": c.origin}
                for c in _carryforwards_of(session, row.id)
            ],
            "holdings": [],
        },
        "crypto": crypto_book.export_books(session, row.id),
        "bank_certificates": bank_book.export_book(session, row.id),
        "trips": trip_book.export_books(session, row.id),
    }


def import_case(session: Session, household: HouseholdRow, data: dict[str, Any]) -> AssessmentRow:
    if data.get("format") != CASE_FORMAT or data.get("version") != 1:
        raise Problem(422, "Not an opensteuer case file of version 1")
    try:
        case = _RawCase.model_validate(data.get("assessment"))
    except ValidationError as error:
        places = ", ".join(".".join(str(part) for part in e["loc"]) for e in error.errors())
        raise Problem(422, f"Invalid case at: {places}") from None
    if case.holdings:
        raise Problem(422, "Holdings are not supported yet")
    catalogue_of(case.year)
    labels = data.get("labels") if isinstance(data.get("labels"), dict) else {}
    entity_labels = labels.get("entities") if isinstance(labels.get("entities"), dict) else {}
    addresses = labels.get("addresses") if isinstance(labels.get("addresses"), dict) else {}
    label = labels.get("assessment")
    interview = labels.get("interview") if isinstance(labels.get("interview"), dict) else {}
    row = AssessmentRow(
        household_id=household.id,
        year=case.year,
        filing=case.filing,
        label=label if isinstance(label, str) else "",
        interview=json.dumps(interview),
    )
    session.add(row)
    session.flush()

    def text(ref: str) -> str | None:
        value = entity_labels.get(ref)
        return value if isinstance(value, str) else None

    def address(ref: str) -> str | None:
        value = addresses.get(ref)
        return value if isinstance(value, str) else None

    for taxpayer in case.taxpayers:
        add_entity(
            session,
            row,
            kind="taxpayer",
            ref=taxpayer.id,
            label=text(taxpayer.id),
            taxpayer_ref=None,
            source_kind=None,
            links=[],
            address=address(taxpayer.id),
        )
    for child in case.children:
        links = [(link.taxpayer_id, link.relation) for link in case.child_links if link.child_id == child.id]
        add_entity(
            session,
            row,
            kind="child",
            ref=child.id,
            label=text(child.id),
            taxpayer_ref=None,
            source_kind=None,
            links=links,
        )
    for source in case.sources:
        add_entity(
            session,
            row,
            kind="source",
            ref=source.id,
            label=text(source.id),
            taxpayer_ref=source.taxpayer_id,
            source_kind=source.kind,
            links=[],
            address=address(source.id),
        )
    given = {fact.key for fact in case.facts}
    for fact in case.facts:
        value = str(fact.value) if isinstance(fact.value, Decimal) else fact.value
        if not isinstance(value, bool | str):
            value = value.isoformat()
        new = translate(case.year, fact.key, value)
        if new is not None and (new[0] == fact.key or new[0] not in given):
            put_fact(session, row, *new, fact.origin, replace=True)
    for claim in case.claims:
        put_claim(
            session,
            row,
            claim.kind,
            claim.entity_id,
            claim.value if isinstance(claim.value, bool | str) else str(claim.value),
        )
    replace_carryforwards(session, row, list(case.carryforwards))
    if labels.get("submission") is not None:
        try:
            write_submission(session, row.id, Submission.model_validate(labels["submission"]))
        except ValidationError:
            raise Problem(422, "Invalid case at: labels.submission") from None
    try:
        crypto_book.import_books(session, row.id, data.get("crypto") or {}, {t.id for t in case.taxpayers})
    except ValueError:
        raise Problem(422, "Invalid case at: crypto") from None
    try:
        bank_book.import_book(session, row.id, data.get("bank_certificates"), {t.id for t in case.taxpayers})
    except ValueError:
        raise Problem(422, "Invalid case at: bank_certificates") from None
    try:
        trip_book.import_books(session, row, data.get("trips") or {}, {s.id for s in case.sources})
    except ValueError:
        raise Problem(422, "Invalid case at: trips") from None
    if labels.get("previous") is not None:
        row.previous = _remembered(session, row, labels["previous"])
    return row
