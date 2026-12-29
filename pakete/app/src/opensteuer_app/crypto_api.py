"""`/assessments/{id}/crypto/{person}`: files with crypto transactions, answers about them and the result.

A file is opened in a child process (crypto_worker.py), its movements are stored and the file itself is
forgotten. Every request answers with the whole view, so that the client keeps nothing of its own. Errors
carry one stable code as `detail`. The amounts reach the tax return only through `/take`, which computes them
again. Spec: docs/app/e5a-crypto-import.md.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import PurePath
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from steuerkern.crypto import CRYPTO, CryptoAssessment, Ledger, Sale
from steuerkern.engine import Engine
from steuerkern.geld import Euro
from steuerkern.model import Assessment, Fact, Taxpayer
from steuerkern.parameters import load_parameters

from opensteuer_app import documents, service
from opensteuer_app.crypto_book import (
    Answers,
    Book,
    Money,
    RawEvent,
    Taken,
    add_file,
    events_of,
    load_book,
    save_book,
    value_of,
)
from opensteuer_app.crypto_readers import READERS, TEMPLATE_HEADER, price_coin
from opensteuer_app.database import AssessmentRow

__all__ = ["create_router"]

ZERO = Euro(0)
# Notes about a file that may mean missing coins; they need a decision, the others are only shown.
_BLOCKING_NOTES = {"balance_gap"}
_GAINS, _LOSSES, _REWARDS = "private_sales_gains", "private_sales_losses", "crypto_services_income"
_NODES = {_GAINS: "crypto_gains", _LOSSES: "crypto_losses", _REWARDS: "crypto_rewards"}
_PROVIDERS = {reader.id: reader.provider for reader in READERS}


class _TakeIn(BaseModel):
    """`others` is the part of each question that has nothing to do with these coins."""

    model_config = ConfigDict(extra="forbid")

    others: dict[str, Money] = {}


def _case(book: Book, year: int, person: str, method: str) -> CryptoAssessment:
    return CryptoAssessment(
        year=year,
        filing="single",
        taxpayers=(Taxpayer(id=person),),
        events=tuple(events_of(book)),
        methods=dict(book.kept),
        default_method=method,  # type: ignore[arg-type]
        move_order=book.move_order,
    )


def _text(value: Decimal | None) -> str | None:
    return None if value is None else format(value.normalize(), "f")


def _day(value: date | None) -> str | None:
    return None if value is None else value.isoformat()


def _movement(book: Book, raw: RawEvent, quantity: Decimal | None = None) -> dict[str, Any]:
    """What a question says about the movement it is about."""
    coin, amount = raw.out or raw.into or ("", "0")
    return {
        "event": raw.id,
        "kind": raw.kind,
        "day": raw.day.isoformat(),
        "wallet": raw.wallet,
        "coin": coin,
        "quantity": _text(Decimal(amount) if quantity is None else quantity),
        "into": list(raw.into) if raw.kind == "swap" and raw.into else None,
        # The day of the closing price, which is one in UTC.
        "price_day": raw.time[:10],
        "typed": book.values.get(raw.id),
    }


def _blocked_files(book: Book) -> list[str]:
    return [f.id for f in book.files if not f.accepted and (f.rejected or _BLOCKING_NOTES & set(f.notes))]


def _questions(book: Book, ledger: Ledger, year: int) -> dict[str, Any]:
    raw = {event.id: event for event in book.events}
    questions: dict[str, Any] = {
        "files": _blocked_files(book),
        "airdrops": [],
        "purposes": [],
        "origins": [],
        "purchases": [],
        "values": [],
        "move_order": False,
    }
    asked = {point.event for point in ledger.open if point.code == "origin"}
    for event in book.events:
        if (
            event.kind == "airdrop"
            and event.id not in book.airdrops
            and (event.day.year == year or event.id in asked)
        ):
            questions["airdrops"].append(_movement(book, event))
    unanswered = {each["event"] for each in questions["airdrops"]}
    names = {"purpose": "purposes", "origin": "origins", "purchase": "purchases", "value": "values"}
    for point in ledger.open:
        if point.code == "move_order":
            questions["move_order"] = True
        elif point.event in raw and point.event not in unanswered:
            quantity = point.quantity if point.code == "purchase" else None
            questions[names[point.code]].append(_movement(book, raw[point.event], quantity))
    for name in names.values():
        questions[name].sort(key=lambda each: (each["day"], each["coin"]))
    return questions


def _sale_view(book: Book, raw: dict[str, RawEvent], sale: Sale) -> dict[str, Any]:
    event = raw[sale.event]
    free = sum((part.quantity for part in sale.parts if not part.taxable), Decimal(0))
    state = "free" if sale.taxable_quantity == 0 else "part" if free else "taxable"
    return {
        **_movement(book, event),
        "state": "open" if sale.open else state,
        "taxable_quantity": _text(sale.taxable_quantity),
        # Purchase days of the coins held longest and shortest.
        "bought": [_day(sale.parts[at].acquired) for at in (0, -1)] if sale.parts else [],
        "proceeds": None if sale.proceeds is None else str(sale.proceeds.betrag),
        "cost": None if sale.cost is None or sale.fee is None else str((sale.cost + sale.fee).betrag),
        "gain": None if sale.gain is None else str(sale.gain.betrag),
        "price_from": value_of(book, event)[1],
    }


def _coins(book: Book, ledger: Ledger, year: int) -> list[dict[str, Any]]:
    """What happened to every coin in the year."""
    raw = {event.id: event for event in book.events}
    coins: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"bought": Decimal(0), "received": Decimal(0), "rewards": ZERO, "sales": []}
    )
    for event in book.events:
        if event.day.year == year and event.into:
            coin, quantity = event.into
            if event.kind in ("buy", "swap"):
                coins[coin]["bought"] += Decimal(quantity)
            elif event.kind != "transfer_in":
                coins[coin]["received"] += Decimal(quantity)
    for reward in ledger.rewards:
        coins[reward.asset]["rewards"] += reward.income or ZERO
    for sale in ledger.sales:
        # Coins that only went to another place are no sale, and here nothing depends on where they went.
        if sale.kind != "unknown_out":
            coins[sale.asset]["sales"].append(sale)
    view = []
    for coin, found in sorted(coins.items()):
        sales = found["sales"]
        gains = [sale.gain for sale in sales]
        view.append(
            {
                "coin": coin,
                "bought": _text(found["bought"]),
                "received": _text(found["received"]),
                "rewards": str(found["rewards"].betrag),
                "sold": _text(sum((sale.quantity for sale in sales), Decimal(0))),
                "gain": None if None in gains else str(sum(gains, ZERO).betrag),
                "sales": [_sale_view(book, raw, sale) for sale in sales],
            }
        )
    # Coins that were sold first, they decide the result.
    return sorted(view, key=lambda each: not each["sales"])


def _holdings(ledger: Ledger) -> list[dict[str, Any]]:
    """Coins still held, by the day from which selling them is free."""
    lots: dict[tuple[str, str, date | None], Decimal] = defaultdict(Decimal)
    free: dict[tuple[str, str, date | None], date | None] = {}
    for lot in ledger.holdings:
        key = (lot.asset, lot.wallet, lot.acquired)
        lots[key] += lot.quantity
        free[key] = lot.free_from
    view = [
        {
            "coin": coin,
            "wallet": wallet,
            "acquired": _day(acquired),
            "quantity": _text(quantity),
            "free_from": _day(free[coin, wallet, acquired]),
        }
        for (coin, wallet, acquired), quantity in lots.items()
    ]
    return sorted(view, key=lambda each: (each["coin"], each["free_from"] or "", each["wallet"]))


def _amounts(book: Book, year: int, person: str, method: str) -> tuple[Ledger, dict[str, Euro] | None]:
    engine = Engine(_case(book, year, person, method), nodes=CRYPTO)
    ledger: Ledger = engine.value("crypto_ledger", person).value
    found = {fact: engine.value(node, person).value for fact, node in _NODES.items()}
    return ledger, None if None in found.values() else found


def _stored(session: Session, row: AssessmentRow, person: str) -> dict[str, Euro | None]:
    """What the questions of the person hold today; None if two different values are stored."""
    start = f"tp.{person}."
    return {
        fact["key"].removeprefix(start): Euro(fact["current"]["value"]) if fact["current"] else None
        for fact in service.facts_view(session, row)
        if fact["key"].removeprefix(start) in (*_NODES, "services_22_3", "crypto_services_costs")
        and (fact["current"] or fact["conflict"])
    }


def _others(book: Book, name: str, stored: dict[str, Euro | None]) -> tuple[Euro, bool]:
    """The part of a question that is not from these coins, and whether only the person can say so."""
    if name not in stored:
        return ZERO, False
    value, taken = stored[name], book.taken.get(name)
    if value is None:
        return ZERO, True
    if taken is None:
        return value, value != ZERO
    return max(value - Euro(taken.crypto), ZERO), value != Euro(taken.total)


def _limit(engine: Engine, person: str, node: str, net: Euro, limit: Any) -> dict[str, Any]:
    result = engine.value(node, person)
    return {
        "net": str(net.betrag),
        "limit": str(limit),
        "taxable": None if result.value is None else str(result.value.betrag),
        "refusal": result.refusal.code if result.refusal else None,
    }


def _limits(
    session: Session, row: AssessmentRow, person: str, stored: dict[str, Euro | None], totals: dict[str, Euro]
) -> dict[str, Any] | None:
    """The exemption limits on everything of the year together; None while the case has too few people."""
    try:
        case: Assessment = service.build_assessment(session, row)
    except service.Problem:
        return None
    new = {f"tp.{person}.{name}": amount for name, amount in totals.items()}
    facts = tuple(fact for fact in case.facts if fact.key not in new)
    facts += tuple(Fact(key=key, value=str(amount.betrag), origin="user") for key, amount in new.items())
    engine = Engine(case.model_copy(update={"facts": facts}))
    parameters = load_parameters(row.year)
    services = (stored.get("services_22_3") or ZERO) - (stored.get("crypto_services_costs") or ZERO)
    return {
        "sales": _limit(
            engine,
            person,
            "private_sales_income",
            totals[_GAINS] - totals[_LOSSES],
            parameters.get("other-income.private_sales_limit").value,
        ),
        "rewards": _limit(
            engine,
            person,
            "services_income",
            totals[_REWARDS] + services,
            parameters.get("other-income.other_services_limit").value,
        ),
    }


def _taking(book: Book, stored: dict[str, Euro | None], amounts: dict[str, Euro]) -> dict[str, Any]:
    """Per question: what comes from the coins, what else is there, and whether that has to be asked."""
    taking = {}
    for name, amount in amounts.items():
        others, ask = _others(book, name, stored)
        value = stored.get(name)
        taking[name] = {
            "crypto": str(amount.betrag),
            "others": str(others.betrag),
            "stored": None if value is None else str(value.betrag),
            "ask": ask,
            "done": value is not None and not ask and value == others + amount and name in book.taken,
        }
    return taking


def _view(session: Session, row: AssessmentRow, person: str, book: Book) -> dict[str, Any]:
    results = {method: _amounts(book, row.year, person, method) for method in ("average", "fifo")}
    ledger, amounts = results[book.method]
    questions = _questions(book, ledger, row.year)
    settled = amounts is not None and not any(questions.values())
    stored = _stored(session, row, person)
    nets = {
        method: None if found is None else found[_GAINS] - found[_LOSSES]
        for method, (_, found) in results.items()
    }
    view = {
        "files": [
            {**entry.model_dump(exclude={"sha256"}), "provider": _PROVIDERS.get(entry.reader, "")}
            for entry in book.files
        ],
        "questions": questions,
        "answered": book.answered,
        "coins": _coins(book, ledger, row.year),
        "holdings": _holdings(ledger),
        "last_day": max((event.day.isoformat() for event in book.events), default=None),
        "method": book.method,
        "methods": {method: None if net is None else str(net.betrag) for method, net in nets.items()},
        "taking": None,
        "limits": None,
    }
    if settled and amounts is not None:
        view["taking"] = _taking(book, stored, amounts)
        totals = {name: amounts[name] + _others(book, name, stored)[0] for name in amounts}
        view["limits"] = _limits(session, row, person, stored, totals)
    return view


def _take(session: Session, row: AssessmentRow, person: str, book: Book, given: dict[str, str]) -> None:
    """Writes the sums into the questions of the tax return, together with what else belongs there."""
    ledger, amounts = _amounts(book, row.year, person, book.method)
    if amounts is None or any(_questions(book, ledger, row.year).values()):
        raise service.Problem(409, "questions_open")
    stored = _stored(session, row, person)
    for name, amount in amounts.items():
        others, ask = _others(book, name, stored)
        if ask and name not in given:
            raise service.Problem(409, "others_needed")
        total = amount + (Euro(given[name]) if ask else others)
        # Without any reward the question about them stays as it is: not asked.
        if name == _REWARDS and total == ZERO and name not in stored:
            continue
        service.put_fact(session, row, f"tp.{person}.{name}", str(total.betrag), "user")
        book.taken[name] = Taken(crypto=str(amount.betrag), total=str(total.betrag))


def _open_file(kind: str, data: bytes) -> dict[str, Any]:
    with documents.BUSY:
        output = documents.run_worker(kind, data, "crypto_worker")
    if not output:
        # The limits on time and memory ended it.
        raise service.Problem(422, "too_large")
    found: dict[str, Any] = json.loads(output, parse_float=Decimal)
    if found["code"]:
        raise service.Problem(422, found["code"])
    return found


def create_router(get_session: Callable[[], Any]) -> APIRouter:
    router = APIRouter()
    # Commits before the response leaves, see api.py.
    Db = Depends(get_session, scope="function")

    def opened(
        session: Session, assessment_id: int, person: str, *, write: bool = True
    ) -> tuple[AssessmentRow, Book]:
        get = service.get_open_assessment if write else service.get_assessment
        row = get(session, assessment_id)
        people = {e.ref for e in service.entities_of(session, assessment_id) if e.kind == "taxpayer"}
        if person not in people:
            raise service.Problem(404, "Entity not found")
        return row, load_book(session, assessment_id, person)

    @router.get("/crypto/template.csv")
    def template() -> Response:
        """An empty table with our own header; the byte order mark makes spreadsheets read the umlauts."""
        return Response(
            "\ufeff" + ";".join(TEMPLATE_HEADER) + "\r\n",
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="opensteuer-krypto.csv"'},
        )

    @router.get("/assessments/{assessment_id}/crypto/{person}")
    def show(assessment_id: int, person: str, session: Session = Db) -> dict[str, Any]:
        row, book = opened(session, assessment_id, person, write=False)
        return _view(session, row, person, book)

    @router.post("/assessments/{assessment_id}/crypto/{person}/files", status_code=201)
    async def add(
        assessment_id: int, person: str, name: str, request: Request, session: Session = Db
    ) -> dict[str, Any]:
        data = await documents.read_body(request)

        def work() -> dict[str, Any]:
            row, book = opened(session, assessment_id, person)
            file_name = PurePath(name.replace("\\", "/")).name[:120] or "?"
            coin = price_coin(file_name)
            if book.has_file(data):
                raise service.Problem(409, "known_file")
            found = _open_file("prices" if coin else "table", data)
            add_file(book, data, file_name, datetime.now(UTC), found, coin)
            save_book(session, assessment_id, person, book)
            return _view(session, row, person, book)

        return await run_in_threadpool(work)

    @router.delete("/assessments/{assessment_id}/crypto/{person}/files/{file_id}")
    def remove(assessment_id: int, person: str, file_id: str, session: Session = Db) -> dict[str, Any]:
        row, book = opened(session, assessment_id, person)
        if not book.remove_file(file_id):
            raise service.Problem(404, "No such file")
        save_book(session, assessment_id, person, book)
        return _view(session, row, person, book)

    @router.post("/assessments/{assessment_id}/crypto/{person}/answers")
    def answer(assessment_id: int, person: str, body: Answers, session: Session = Db) -> dict[str, Any]:
        row, book = opened(session, assessment_id, person)
        book.apply(body)
        save_book(session, assessment_id, person, book)
        return _view(session, row, person, book)

    @router.post("/assessments/{assessment_id}/crypto/{person}/take")
    def take(assessment_id: int, person: str, body: _TakeIn, session: Session = Db) -> dict[str, Any]:
        """The view afterwards and all facts, so that the client needs no further request to go on."""
        row, book = opened(session, assessment_id, person)
        _take(session, row, person, book, dict(body.others))
        save_book(session, assessment_id, person, book)
        return {"crypto": _view(session, row, person, book), "facts": service.facts_view(session, row)}

    return router
