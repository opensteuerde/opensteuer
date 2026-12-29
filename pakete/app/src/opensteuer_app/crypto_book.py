"""The crypto transactions of one person: imported files, answers about them and what the engine makes of
both.

A `Book` belongs to one person of one case. Everything is stored as it was read or typed; the engine input is
derived anew each time (`events_of`), so removing a file or an answer leaves nothing behind. The rules are in
steuerkern/crypto.py, the spec in docs/app/e5a-crypto-import.md.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from steuerkern.crypto import CryptoEvent, Ledger, run_ledger

from opensteuer_app.crypto_readers import GERMANY
from opensteuer_app.database import CryptoBookRow

__all__ = [
    "OTHER_WALLET",
    "Answers",
    "Book",
    "add_file",
    "copy_books",
    "delete_books",
    "events_of",
    "load_book",
    "save_book",
]

# Coins sent to an own wallet that no file describes.
OTHER_WALLET = "Eigene Wallet"
# How long coins may be on their way between two own wallets. Only a search window: quantity and coin must be
# equal.
_ON_THE_WAY = timedelta(hours=72)
_CLOCKS = timedelta(hours=1)

Id = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{20}$")]
Coin = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9][A-Z0-9.$_-]{0,19}$")]
Wallet = Annotated[str, StringConstraints(min_length=1, max_length=60)]
Quantity = Annotated[str, StringConstraints(pattern=r"^\d{1,30}(\.\d{1,30})?$")]
Money = Annotated[str, StringConstraints(pattern=r"^\d{1,12}(\.\d{1,2})?$")]


def _is_time(text: str) -> str:
    datetime.fromisoformat(text)  # raises ValueError
    return text


Day = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$"), AfterValidator(_is_time)]
Moment = Annotated[
    str,
    StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}(T[\d:.]{8,15}\+00:00)?$"),
    AfterValidator(_is_time),
]
Method = Literal["average", "fifo"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class RawEvent(_Model):
    """One movement as a reader found it, see crypto_readers.py."""

    id: Id
    kind: Literal[
        "buy",
        "sell",
        "swap",
        "spend",
        "coin_fee",
        "gift",
        "staking",
        "lending",
        "airdrop",
        "transfer_out",
        "transfer_in",
    ]
    row: int
    time: Moment
    wallet: Wallet
    out: tuple[Coin, Quantity] | None
    into: tuple[Coin, Quantity] | None = Field(alias="in")
    value: Quantity | None
    fee: Quantity
    files: list[Id] = []

    @property
    def day(self) -> date:
        """The day in Germany; a file without times names it itself."""
        if len(self.time) == 10:
            return date.fromisoformat(self.time)
        return datetime.fromisoformat(self.time).astimezone(GERMANY).date()

    @property
    def moment(self) -> datetime:
        """Without a time, what comes in on a day counts as there before anything goes out."""
        if len(self.time) > 10:
            return datetime.fromisoformat(self.time)
        clock = time(12)
        if self.kind not in ("transfer_out", "transfer_in", "swap"):
            clock = time(23, 59) if self.out else time(0)
        return datetime.combine(date.fromisoformat(self.time), clock, GERMANY).astimezone(UTC)


class Rejected(_Model):
    row: int
    reason: str
    text: str


class FileEntry(_Model):
    """`id` is the start of the SHA-256 of the file, `sha256` all of it, as evidence for the tax office."""

    id: Id
    sha256: str
    name: Annotated[str, StringConstraints(max_length=120)]
    reader: str
    added: str
    events: int = 0
    known: int = 0
    ignored: int = 0
    rejected: list[Rejected] = []
    notes: list[str] = []
    # The person said that the rejected rows or gaps have nothing to do with the coins.
    accepted: bool = False
    # Only of a price file: the coin.
    coin: Coin | None = None


class Origin(_Model):
    """Where coins came from: an own wallet no file describes, or a purchase on a day at a price."""

    own: bool = False
    acquired: Day | None = None
    cost: Money | None = None


class PurchaseIn(_Model):
    wallet: Wallet
    coin: Coin
    quantity: Quantity
    acquired: Day
    cost: Money


class Purchase(PurchaseIn):
    id: Id


class Taken(_Model):
    """What was last handed to a question: the crypto part and the whole amount stored."""

    crypto: Money
    total: Money


class Answers(_Model):
    """New answers. `clear` first takes back everything the person said before."""

    clear: bool = False
    values: dict[Id, Money] = {}
    purposes: dict[Id, Literal["own", "gift", "paid"]] = {}
    airdrops: dict[Id, bool] = {}
    origins: dict[Id, Origin] = {}
    purchases: list[PurchaseIn] = []
    accept_files: list[Id] = []
    method: Method | None = None
    move_order: Literal["oldest", "newest"] | None = None


class Book(_Model):
    files: list[FileEntry] = []
    events: list[RawEvent] = []
    purchases: list[Purchase] = []
    values: dict[Id, Money] = {}
    purposes: dict[Id, Literal["own", "gift", "paid"]] = {}
    airdrops: dict[Id, bool] = {}
    origins: dict[Id, Origin] = {}
    # Closing price in euros by coin and day (UTC), from files of the Kraken archive.
    prices: dict[Coin, dict[Day, Quantity]] = {}
    method: Method = "average"
    # Methods of an earlier year by the event that opened the position; they cannot be changed (Rn. 62).
    kept: dict[Id, Method] = {}
    move_order: Literal["oldest", "newest"] | None = None
    taken: dict[str, Taken] = {}

    def apply(self, answers: Answers) -> None:
        if answers.clear:
            self.values, self.purposes, self.airdrops, self.origins, self.purchases = {}, {}, {}, {}, []
            self.move_order = None
            for entry in self.files:
                entry.accepted = False
        self.values |= answers.values
        self.purposes |= answers.purposes
        self.airdrops |= answers.airdrops
        self.origins |= answers.origins
        for given in answers.purchases:
            content = given.model_dump()
            key = hashlib.sha256(json.dumps([content, len(self.purchases)]).encode()).hexdigest()[:20]
            self.purchases.append(Purchase(id=key, **content))
        for entry in self.files:
            entry.accepted |= entry.id in answers.accept_files
        self.method = answers.method or self.method
        self.move_order = answers.move_order or self.move_order

    @property
    def answered(self) -> int:
        """How many answers `clear` would take back."""
        given = (self.values, self.purposes, self.airdrops, self.origins, self.purchases)
        accepted = sum(entry.accepted for entry in self.files)
        return sum(len(each) for each in given) + accepted + (self.move_order is not None)

    def has_file(self, data: bytes) -> bool:
        return hashlib.sha256(data).hexdigest() in {entry.sha256 for entry in self.files}

    def remove_file(self, file_id: str) -> bool:
        """Removes a file and what only it contained."""
        entry = next((f for f in self.files if f.id == file_id), None)
        if entry is None:
            return False
        self.files.remove(entry)
        for event in self.events:
            event.files = [f for f in event.files if f != file_id]
        self.events = [e for e in self.events if e.files]
        if entry.coin and not any(f.coin == entry.coin for f in self.files):
            self.prices.pop(entry.coin, None)
        return True


def add_file(
    book: Book, data: bytes, name: str, now: datetime, read: dict[str, Any], coin: str | None
) -> None:
    """Adds what a file contained; a movement another file brought already is counted, not added."""
    digest = hashlib.sha256(data).hexdigest()
    entry = FileEntry(
        id=digest[:20],
        sha256=digest,
        name=name,
        reader=read.get("reader", "prices"),
        added=now.date().isoformat(),
        ignored=read.get("ignored", 0),
        rejected=[Rejected(**row) for row in read.get("rejected", [])],
        notes=read.get("notes", []),
        coin=coin,
    )
    if coin is not None:
        book.prices.setdefault(coin, {}).update(read["prices"])
        entry.events = len(read["prices"])
    known = {event.id: event for event in book.events}
    for raw in read.get("events", []):
        event = known.get(raw["id"])
        if event is None:
            event = known[raw["id"]] = RawEvent.model_validate(raw)
            book.events.append(event)
            entry.events += 1
        else:
            entry.known += 1
        event.files.append(entry.id)
    book.files.append(entry)


# -- engine input ----------------------------------------------------------------------------------------


def _pairs(book: Book) -> dict[str, RawEvent]:
    """Coins that left one own wallet and arrived in another: same coin, same quantity, a short time later."""
    arrivals = sorted((e for e in book.events if e.kind == "transfer_in"), key=lambda e: e.moment)
    used: set[str] = set()
    pairs = {}
    for sent in sorted((e for e in book.events if e.kind == "transfer_out"), key=lambda e: e.moment):
        for arrived in arrivals:
            if (
                arrived.id not in used
                and arrived.wallet != sent.wallet
                and arrived.into is not None
                and sent.out is not None
                and arrived.into[0] == sent.out[0]
                and Decimal(arrived.into[1]) == Decimal(sent.out[1])
                and -_CLOCKS <= arrived.moment - sent.moment <= _ON_THE_WAY
            ):
                used.add(arrived.id)
                pairs[sent.id] = arrived
                break
    return pairs


def _price_of(book: Book, event: RawEvent) -> Decimal | None:
    """Value at the closing price of the day (Rn. 91): of the coins received, else of those given (Rn. 58)."""
    for leg in (event.into, event.out):
        if leg is not None and (price := book.prices.get(leg[0], {}).get(event.time[:10])) is not None:
            return Decimal(price) * Decimal(leg[1])
    return None


def value_of(book: Book, event: RawEvent) -> tuple[Decimal | None, str]:
    """Value in euros and where it comes from; what the person typed counts first."""
    if event.id in book.values:
        return Decimal(book.values[event.id]), "typed"
    if event.value is not None:
        return Decimal(event.value), "file"
    price = _price_of(book, event)
    return price, "none" if price is None else "prices"


def events_of(book: Book) -> list[CryptoEvent]:
    """The engine's view of the book. What is not answered stays open there."""
    pairs = _pairs(book)
    arrived = {event.id for event in pairs.values()}
    events = []
    for raw in book.events:
        if raw.id in arrived:
            continue
        gives, given = raw.out or (None, "0")
        gets, got = raw.into or (None, "0")
        value, _ = value_of(book, raw)
        fields: dict[str, Any] = {
            "id": raw.id,
            "kind": raw.kind,
            "moment": raw.moment,
            "day": raw.day,
            "wallet": raw.wallet,
            "gives": gives,
            "given": Decimal(given),
            "gets": gets,
            "got": Decimal(got),
            "value": value,
            "fee": Decimal(raw.fee),
        }
        origin = book.origins.get(raw.id)
        if raw.kind == "coin_fee":
            fields["kind"] = "spend"
        elif raw.kind in ("staking", "lending") or (raw.kind == "airdrop" and book.airdrops.get(raw.id)):
            fields["kind"] = "reward"
        elif raw.kind == "transfer_out" and (raw.id in pairs or book.purposes.get(raw.id) == "own"):
            target = pairs[raw.id].wallet if raw.id in pairs else OTHER_WALLET
            fields |= {"kind": "move", "to_wallet": target}
        elif raw.kind == "transfer_out":
            fields["kind"] = {"gift": "gift", "paid": "spend"}.get(
                book.purposes.get(raw.id, ""), "unknown_out"
            )
        elif raw.kind == "transfer_in" and origin is not None and origin.own:
            # The coins come back from the own wallet that no file describes.
            fields |= {"kind": "move", "wallet": OTHER_WALLET, "to_wallet": raw.wallet}
            fields |= {"gives": gets, "given": Decimal(got), "gets": None, "got": Decimal(0)}
        elif raw.kind in ("transfer_in", "airdrop"):
            fields |= {"kind": "receive", "value": None}
            if origin is not None and origin.acquired and origin.cost:
                fields |= {"acquired": date.fromisoformat(origin.acquired), "value": Decimal(origin.cost)}
        events.append(CryptoEvent(**fields))
    for bought in book.purchases:
        day = date.fromisoformat(bought.acquired)
        events.append(
            CryptoEvent(
                id=bought.id,
                kind="buy",
                moment=datetime.combine(day, time(0), GERMANY).astimezone(UTC),
                day=day,
                wallet=bought.wallet,
                gets=bought.coin,
                got=Decimal(bought.quantity),
                value=Decimal(bought.cost),
            )
        )
    return events


# -- storage ---------------------------------------------------------------------------------------------


def _row(session: Session, assessment_id: int, person: str) -> CryptoBookRow | None:
    return session.scalars(
        select(CryptoBookRow).where(
            CryptoBookRow.assessment_id == assessment_id, CryptoBookRow.taxpayer_ref == person
        )
    ).first()


def load_book(session: Session, assessment_id: int, person: str) -> Book:
    row = _row(session, assessment_id, person)
    return Book() if row is None else Book.model_validate_json(row.content)


def save_book(session: Session, assessment_id: int, person: str, book: Book) -> None:
    content = book.model_dump_json(by_alias=True)
    row = _row(session, assessment_id, person)
    if row is None:
        session.add(CryptoBookRow(assessment_id=assessment_id, taxpayer_ref=person, content=content))
    else:
        row.content = content
    session.flush()


def delete_books(session: Session, assessment_id: int, person: str | None = None) -> None:
    query = delete(CryptoBookRow).where(CryptoBookRow.assessment_id == assessment_id)
    session.execute(query if person is None else query.where(CryptoBookRow.taxpayer_ref == person))


def export_books(session: Session, assessment_id: int) -> dict[str, Any]:
    """For the case file."""
    rows = session.scalars(select(CryptoBookRow).where(CryptoBookRow.assessment_id == assessment_id))
    return {row.taxpayer_ref: json.loads(row.content, parse_float=Decimal) for row in rows}


def import_books(session: Session, assessment_id: int, books: Any, people: Iterable[str]) -> None:
    """Raises `ValueError` if a book is not valid or belongs to nobody in the case."""
    if not isinstance(books, dict):
        raise ValueError("Crypto books are stored by taxpayer")
    for person, content in books.items():
        if person not in set(people):
            raise ValueError("A crypto book names an unknown taxpayer")
        save_book(session, assessment_id, person, Book.model_validate(content))


def copy_books(
    session: Session, source_id: int, source_year: int, target_id: int, people: Sequence[str]
) -> None:
    """The same transactions for another year. Methods used up to then stay with their coins (Rn. 62)."""
    books = select(CryptoBookRow).where(
        CryptoBookRow.assessment_id == source_id, CryptoBookRow.taxpayer_ref.in_(people)
    )
    for row in session.scalars(books).all():
        book = Book.model_validate_json(row.content)
        # The length of the holding period does not matter for the methods in use.
        ledger: Ledger = run_ledger(events_of(book), source_year, 1, book.kept, book.method, book.move_order)
        book.kept = {**book.kept, **ledger.methods}  # type: ignore[dict-item]
        book.taken = {}
        save_book(session, target_id, row.taxpayer_ref, book)
