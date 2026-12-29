"""Storage: SQLAlchemy 2 tables. Only portable features are used so that SQLite and Postgres both work.

`fact` is append only: a changed or deleted answer is a new row, the old row gets `superseded_by`.
"""

from __future__ import annotations

from datetime import UTC, datetime
from secrets import token_hex
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Engine,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
    inspect,
    select,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

__all__ = [
    "AssessmentRow",
    "BankBookRow",
    "Base",
    "CarryforwardRow",
    "ChildLinkRow",
    "ClaimRow",
    "CryptoBookRow",
    "EntityRow",
    "FactRow",
    "HouseholdRow",
    "SubmissionRow",
    "make_session_factory",
    "update_tables",
    "write_fact",
]

CREATED_BY = "local"


class Base(DeclarativeBase):
    pass


class HouseholdRow(Base):
    __tablename__ = "household"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))


class AssessmentRow(Base):
    __tablename__ = "assessment"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("household.id"), index=True)
    year: Mapped[int] = mapped_column(Integer)
    filing: Mapped[str] = mapped_column(String(20))
    label: Mapped[str] = mapped_column(String(200), default="")
    interview: Mapped[str] = mapped_column(Text, default="{}")  # JSON text, UI state only
    # Rules a filed return keeps; None: the ones that count at the moment (updates.py).
    rules_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # JSON text of what the case of another year said; only shown, never calculated with (takeover.py).
    previous: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Names this case for good; SQLite gives the id of a deleted case to the next one.
    random_id: Mapped[str | None] = mapped_column(String(32), default=lambda: token_hex(16), nullable=True)


class EntityRow(Base):
    """Taxpayer, child or income source with its stable id (`ref`), e.g. `a`, `k1`, `s1`."""

    __tablename__ = "entity"
    __table_args__ = (UniqueConstraint("assessment_id", "ref"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessment.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    ref: Mapped[str] = mapped_column(String(40))
    label: Mapped[str | None] = mapped_column(String(200), nullable=True)
    taxpayer_ref: Mapped[str | None] = mapped_column(String(40), nullable=True)
    source_kind: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Home of a taxpayer or place of work of an employer, one line; helps with the commute, no engine input.
    address: Mapped[str | None] = mapped_column(String(200), nullable=True)


class ChildLinkRow(Base):
    __tablename__ = "child_link"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessment.id"), index=True)
    child_ref: Mapped[str] = mapped_column(String(40))
    taxpayer_ref: Mapped[str] = mapped_column(String(40))
    relation: Mapped[str] = mapped_column(String(30))


class FactRow(Base):
    __tablename__ = "fact"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessment.id"), index=True)
    key: Mapped[str] = mapped_column(String(160), index=True)
    value: Mapped[str] = mapped_column(Text)  # JSON text: a string or a boolean
    origin: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str] = mapped_column(String(80))
    superseded_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tombstone: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (
        # At most one current row per (assessment, key, origin), also under concurrent writers.
        Index(
            "uq_fact_current",
            "assessment_id",
            "key",
            "origin",
            unique=True,
            sqlite_where=text("superseded_by IS NULL"),
            postgresql_where=text("superseded_by IS NULL"),
        ),
    )


class ClaimRow(Base):
    __tablename__ = "claim"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessment.id"), index=True)
    kind: Mapped[str] = mapped_column(String(60))
    entity_ref: Mapped[str | None] = mapped_column(String(40), nullable=True)
    value: Mapped[str] = mapped_column(Text)  # JSON text


class SubmissionRow(Base):
    """A return that was sent: the result as it was then and the notice of the tax office."""

    __tablename__ = "submission"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessment.id"), unique=True)
    data: Mapped[str] = mapped_column(Text)  # JSON text of `submission.Submission`


class CarryforwardRow(Base):
    __tablename__ = "carryforward"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessment.id"), index=True)
    taxpayer_ref: Mapped[str] = mapped_column(String(40))
    pot: Mapped[str] = mapped_column(String(40))
    amount: Mapped[str] = mapped_column(String(40))  # decimal text
    origin: Mapped[str] = mapped_column(String(30))


class CryptoBookRow(Base):
    """Crypto transactions of one person with the answers about them, see crypto_book.py."""

    __tablename__ = "crypto_book"
    __table_args__ = (UniqueConstraint("assessment_id", "taxpayer_ref"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessment.id"), index=True)
    taxpayer_ref: Mapped[str] = mapped_column(String(40))
    content: Mapped[str] = mapped_column(Text)  # JSON text of a `Book`


class BankBookRow(Base):
    """What the tax certificates of banks said and where it went, see bank_book.py."""

    __tablename__ = "bank_book"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessment.id"), unique=True)
    content: Mapped[str] = mapped_column(Text)  # JSON text of a `BankBook`


class TripBookRow(Base):
    """The business trips for one employer or business, see trip_book.py."""

    __tablename__ = "trip_book"
    __table_args__ = (UniqueConstraint("assessment_id", "source_ref"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessment.id"), index=True)
    source_ref: Mapped[str] = mapped_column(String(40))
    content: Mapped[str] = mapped_column(Text)  # JSON text of a `Book`


def _tune_sqlite(connection: Any, _: Any) -> None:
    """Write-ahead log: a commit no longer waits for the disk several times. A power cut can lose the last
    commits but not damage the file. Copying only the `.db` file misses what is still in the log (README)."""
    cursor = connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()


def _add_missing_columns(engine: Engine) -> None:
    """Brings the tables of an older version up to date: `create_all` adds tables, but no columns."""
    for table, column, kind in (
        ("entity", "address", "VARCHAR(200)"),
        ("assessment", "rules_version", "VARCHAR(20)"),
        ("assessment", "previous", "TEXT"),
        ("assessment", "random_id", "VARCHAR(32)"),
    ):
        if column not in {known["name"] for known in inspect(engine).get_columns(table)}:
            with engine.begin() as connection:
                connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {kind}"))
    _fill_random_ids(engine)


def _fill_random_ids(engine: Engine) -> None:
    with engine.begin() as connection:
        missing = (
            connection.execute(text("SELECT id FROM assessment WHERE random_id IS NULL")).scalars().all()
        )
        for row in missing:
            connection.execute(
                text("UPDATE assessment SET random_id = :value WHERE id = :id"),
                {"value": token_hex(16), "id": row},
            )


def make_session_factory(url: str) -> sessionmaker[Session]:
    """Creates or updates the tables and returns a session factory for the database URL."""
    if url in ("sqlite://", "sqlite:///:memory:"):
        engine = create_engine(url, poolclass=StaticPool, connect_args={"check_same_thread": False})
    else:
        # A request keeps its connection until the answer is sent. With a limit, many requests at once
        # (several open tabs) take all connections and all threads and then wait for each other.
        limits = {"max_overflow": -1} if url.startswith("sqlite") else {}
        engine = create_engine(url, **limits)
        if engine.dialect.name == "sqlite":
            event.listen(engine, "connect", _tune_sqlite)
    update_tables(engine)
    return sessionmaker(engine, expire_on_commit=False)


def update_tables(engine: Engine) -> None:
    Base.metadata.create_all(engine)
    _add_missing_columns(engine)


def write_fact(
    session: Session, assessment_id: int, key: str, value: str, origin: str, *, tombstone: bool
) -> FactRow:
    """Appends an answer; the one it replaces for this key and origin stays in the history."""
    previous = session.scalars(
        select(FactRow).where(
            FactRow.assessment_id == assessment_id,
            FactRow.key == key,
            FactRow.origin == origin,
            FactRow.superseded_by.is_(None),
        )
    ).first()
    if previous is not None:
        # Placeholder (0) so that the unique index on current rows admits the new row; fixed below.
        previous.superseded_by = 0
        session.flush()
    row = FactRow(
        assessment_id=assessment_id,
        key=key,
        value=value,
        origin=origin,
        created_at=datetime.now(UTC),
        created_by=CREATED_BY,
        tombstone=tombstone,
    )
    session.add(row)
    session.flush()
    if previous is not None:
        previous.superseded_by = row.id
    return row
