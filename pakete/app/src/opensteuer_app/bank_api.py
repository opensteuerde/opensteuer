"""`/assessments/{id}/bank-certificates`: read a tax certificate of a bank, confirm it, take it back.

`/read` answers with everything that was found and stores nothing. Only the confirmed lines come back, are
checked again and add up in the questions about capital income. Spec: docs/app/e6a-bank-certificate.md.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from steuerkern.geld import Euro

from opensteuer_app import bank_book, documents, service
from opensteuer_app.bank_book import ZERO, BankBook, Certificate, CertificateIn, Existing
from opensteuer_app.bank_certificate import Found, load_bank_lines, load_tables, read_bank_certificate
from opensteuer_app.database import AssessmentRow

__all__ = ["create_router"]

BOTH = "both"
_PDF = b"%PDF-"
# The PDF header may stand after a few other bytes.
_HEADER_WITHIN = 1024


class _TakeIn(BaseModel):
    """`owner` is a taxpayer or `both`; `existing` says what to do with amounts typed in before."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    certificate: CertificateIn
    owner: str
    existing: Existing | None = None


def _suffixes(year: int) -> list[str]:
    """The questions certificates fill, in the order of the pattern."""
    return list(dict.fromkeys(name for line in load_bank_lines(year).values() for name in line.get("to", {})))


def _label(year: int, suffix: str) -> str:
    entry = service.catalogue_of(year).texts[f"tp.{{taxpayer}}.{suffix}"]
    return str(entry.label)


class _Case:
    """One case with its book, its people and its answers."""

    def __init__(self, session: Session, row: AssessmentRow) -> None:
        self.session, self.row = session, row
        taxpayers = [e for e in service.entities_of(session, row.id) if e.kind == "taxpayer"]
        self.people = {e.ref: e.label or "" for e in taxpayers}
        self.stored: dict[str, Any] = {
            fact["key"]: fact["current"]["value"]
            for fact in service.facts_view(session, row)
            if fact["current"] is not None
        }
        self.book: BankBook = bank_book.load_book(session, row.id)
        self.book.drop_dead(self.stored)

    def amount(self, key: str) -> Euro | None:
        return Euro(self.stored[key]) if key in self.stored else None

    def owners(self, owner: str) -> list[str]:
        if owner == BOTH and self.row.filing == "joint" and len(self.people) == 2:
            return list(self.people)
        if owner not in self.people:
            raise service.Problem(404, "Entity not found")
        return [owner]

    def typed(self, person: str) -> list[dict[str, str]]:
        """Amounts of the person that did not come from a certificate, or were changed afterwards."""
        found = []
        for suffix in _suffixes(self.row.year):
            key = f"tp.{person}.{suffix}"
            value = self.amount(key)
            if value is not None and value != ZERO and str(value.betrag) != self.book.totals.get(key):
                found.append({"label": _label(self.row.year, suffix), "value": str(value.betrag)})
        return found

    def blocked(self, new: CertificateIn) -> str | None:
        """Why this certificate cannot be added to this case."""
        if new.year != self.row.year:
            return "other_year"
        if self.book.same_as(new):
            return "known"
        if self.book.replaced_by(new):
            return "corrected"
        if new.holders > 1 and self.row.filing != "joint":
            return "two_people"
        return bank_book.problem_of(new.lines, new.year)

    def view(self) -> list[dict[str, Any]]:
        return [
            {
                "id": c.id,
                "issuer": c.issuer,
                "period": c.period,
                "part": c.part,
                "owner": c.owner,
                "shares": c.shares,
                "attention": _others(Found(lines=c.lines), self.row.year)[1],
            }
            for c in self.book.certificates
        ]

    # -- changes ------------------------------------------------------------------------------------------

    def write(self, key: str, value: Euro | None) -> None:
        text = None if value is None else str(value.betrag)
        service.change_fact(self.session, self.row, key, text, "user")
        if text is None:
            self.book.totals.pop(key, None)
        else:
            self.book.totals[key] = text

    def take(self, body: _TakeIn) -> None:
        new, people = body.certificate, self.owners(body.owner)
        unknown = {name for name, _ in new.lines} - load_bank_lines(self.row.year).keys()
        if unknown:
            raise service.Problem(422, "unknown_line")
        if problem := self.blocked(new):
            raise service.Problem(409, problem)
        if body.existing is None and any(self.typed(person) for person in people):
            raise service.Problem(409, "existing_needed")
        members = [person for person in self.people if self.stored.get(f"tp.{person}.church_member") is True]
        shares = bank_book.split(bank_book.fields_of(new.lines, new.year), people, members)
        self.book.certificates.append(
            Certificate(
                id=new.sha256[:20],
                sha256=new.sha256,
                issuer=new.issuer,
                period=new.period,
                part=new.part,
                lines=new.lines,
                owner=None if len(people) > 1 else people[0],
                added=datetime.now(UTC).date().isoformat(),
                shares={key: str(amount.betrag) for key, amount in shares.items()},
            )
        )
        if body.existing == "replace":
            sums = self.book.sums()
            for person in people:
                for suffix in _suffixes(self.row.year):
                    key = f"tp.{person}.{suffix}"
                    if key in sums or key in self.stored:
                        self.write(key, sums.get(key))
            # Church tax of a joint account can belong to the other one alone.
            shares = {key: amount for key, amount in shares.items() if key.split(".")[1] not in people}
        for key, amount in shares.items():
            self.write(key, (self.amount(key) or ZERO) + amount)

    def remove(self, certificate_id: str) -> list[str]:
        """Takes the amounts away again; answers changed since then stay and are named."""
        gone = next((c for c in self.book.certificates if c.id == certificate_id), None)
        if gone is None:
            raise service.Problem(404, "No such certificate")
        self.book.certificates.remove(gone)
        sums = self.book.sums()
        kept: list[str] = []
        for key, share in gone.shares.items():
            value = self.amount(key)
            if value is None or str(value.betrag) != self.book.totals.get(key):
                if Euro(share) != ZERO:
                    kept.append(_label(self.row.year, key.split(".")[-1]))
                continue
            left = value - Euro(share)
            self.write(key, None if left == ZERO and key not in sums else left)
            if key not in sums:
                # What is left was typed in.
                self.book.totals.pop(key, None)
        return list(dict.fromkeys(kept))

    def answer(self, **more: Any) -> dict[str, Any]:
        bank_book.save_book(self.session, self.row.id, self.book)
        return {"certificates": self.view(), "facts": service.facts_view(self.session, self.row), **more}


# -- what was read ----------------------------------------------------------------------------------------


def _shown(line: dict[str, Any], amount: str | None) -> dict[str, Any]:
    return {"name": line["name"], "zeile": line.get("zeile"), "amount": amount}


def _fields(found: Found, year: int) -> list[dict[str, Any]]:
    """Every question with its new amount and the printed lines it comes from."""
    lines = load_bank_lines(year)
    amounts = bank_book.fields_of(found.lines, year)
    fields = []
    for suffix in _suffixes(year):
        if suffix not in amounts:
            continue
        parts = [
            {**_shown(lines[name], amount), "minus": lines[name]["to"][suffix] == "-"}
            for name, amount in found.lines
            if suffix in lines[name].get("to", {})
        ]
        # A line of 0 explains nothing beside others.
        telling = [part for part in parts if Euro(part["amount"]) != ZERO] or parts[:1]
        fields.append(
            {
                "suffix": suffix,
                "label": _label(year, suffix),
                "value": str(amounts[suffix].betrag),
                "parts": telling,
            }
        )
    return fields


def _others(found: Found, year: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Known lines that fill no question: those nobody needs, and those the person has to look at."""
    lines, tables = load_bank_lines(year), load_tables()
    aside, attention = [], []
    for name, amount in found.lines:
        line = lines[name]
        if Euro(amount) == ZERO or ("to" in line and not (name == "foreign_open" and Euro(amount) < ZERO)):
            continue
        kind = "aside" if "aside" in line else "attention"
        (aside if kind == "aside" else attention).append({**_shown(line, amount), "text": line[kind]})
    for name in found.tables:
        table = tables[name]
        kind = "aside" if "aside" in table else "attention"
        (aside if kind == "aside" else attention).append({**_shown(table, None), "text": table[kind]})
    return aside, attention


def _suggested(case: _Case, person: str, holders: Sequence[str]) -> str:
    if len(holders) > 1 and case.row.filing == "joint" and len(case.people) == 2:
        return BOTH
    printed = set(" ".join(holders).casefold().split())
    named = [ref for ref, label in case.people.items() if label and set(label.casefold().split()) <= printed]
    return named[0] if len(named) == 1 else person


def _proposal(case: _Case, person: str, digest: str, found: Found) -> dict[str, Any]:
    year = min(found.years, default=None)
    blocked = found.refused[0] if found.refused else None
    if blocked is None and year != case.row.year:
        blocked = "other_year"
    view: dict[str, Any] = {
        "year": year,
        "blocked": blocked,
        "issuer": found.issuer,
        "holders": found.holders,
        "period": found.period,
        "part": found.part,
        "unread": [],
        "unknown": found.unknown,
        "notes": found.notes,
        "fields": [],
        "aside": [],
        "attention": [],
        "certificate": None,
        "owner": _suggested(case, person, found.holders),
        "typed": {ref: case.typed(ref) for ref in case.people},
    }
    if blocked is not None or year is None:
        return view
    lines = load_bank_lines(year)
    view["unread"] = [_shown(lines[name], None) for name in found.unread]
    if not found.lines:
        return {**view, "blocked": "unread"}
    new = CertificateIn(
        sha256=digest,
        year=year,
        issuer=found.issuer or "",
        period=found.period,
        part=found.part,
        holders=len(found.holders),
        corrected="corrected" in found.notes,
        lines=found.lines,
    )
    view["fields"] = _fields(found, year)
    view["aside"], view["attention"] = _others(found, year)
    view["blocked"] = "unread" if found.unread else case.blocked(new)
    if view["blocked"] is None:
        view["certificate"] = new.model_dump(mode="json")
        if bank_book.tax_is_unusual(new.lines, year):
            view["notes"] = [*found.notes, "tax_unusual"]
    return view


def _open(data: bytes, year: int) -> Found:
    if _PDF not in data[: _HEADER_WITHIN + len(_PDF)]:
        raise service.Problem(422, "unsupported_type")
    with documents.BUSY:
        readings = documents.extract_words("long_pdf", data)
    found = read_bank_certificate(readings, year)
    if found is None:
        raise service.Problem(422, "not_a_certificate")
    return found


def create_router(get_session: Callable[[], Any]) -> APIRouter:
    router = APIRouter(prefix="/assessments/{assessment_id}/bank-certificates")
    # Commits before the response leaves, see api.py.
    Db = Depends(get_session, scope="function")

    @router.get("")
    def show(assessment_id: int, session: Session = Db) -> list[dict[str, Any]]:
        return _Case(session, service.get_assessment(session, assessment_id)).view()

    @router.post("/read")
    async def read(
        assessment_id: int, person: str, request: Request, session: Session = Db
    ) -> dict[str, Any]:
        """What the certificate says and where it would go; nothing is stored."""
        data = await documents.read_body(request)

        def work() -> dict[str, Any]:
            case = _Case(session, service.get_open_assessment(session, assessment_id))
            case.owners(person)
            return _proposal(case, person, hashlib.sha256(data).hexdigest(), _open(data, case.row.year))

        return await run_in_threadpool(work)

    @router.post("", status_code=201)
    def take(assessment_id: int, body: _TakeIn, session: Session = Db) -> dict[str, Any]:
        """The certificates and all facts afterwards, so that the client needs no further request."""
        case = _Case(session, service.get_open_assessment(session, assessment_id))
        case.take(body)
        return case.answer()

    @router.delete("/{certificate_id}")
    def remove(assessment_id: int, certificate_id: str, session: Session = Db) -> dict[str, Any]:
        case = _Case(session, service.get_open_assessment(session, assessment_id))
        kept = case.remove(certificate_id)
        return case.answer(kept=kept)

    return router
