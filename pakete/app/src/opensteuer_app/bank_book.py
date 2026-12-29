"""The tax certificates of banks a case has taken in, and what each of them added to which question.

The file itself is never kept, only its SHA-256, the name of the bank and the printed amounts. Several
certificates add up; removing one takes its amounts away again. Amounts typed by the person stay apart: the
book remembers what it wrote last, and a question that holds something else has to be asked about.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from steuerkern.geld import Euro, ab_cent, prozent
from steuerkern.parameters import load_parameters
from steuerkern.regeln import lade_regeljahr

from opensteuer_app.bank_certificate import amount_of, load_bank_lines
from opensteuer_app.database import BankBookRow

__all__ = [
    "BankBook",
    "Certificate",
    "CertificateIn",
    "delete_book",
    "export_book",
    "fields_of",
    "forget_person",
    "import_book",
    "load_book",
    "problem_of",
    "save_book",
    "split",
    "tax_is_unusual",
]

ZERO = Euro(0)
# Banks cut every single booking to the cent, so sums differ a little from the tax on the sum.
_LEEWAY, _LEEWAY_SHARE = Euro(2), prozent("1")
# These questions belong to nearly everybody with a bank account, so a printed 0 is an answer. For the others
# an answer would open a topic that does not apply.
_ZERO_COUNTS = {
    "cap_other",
    "cap_shares",
    "capital_tax_withheld",
    "capital_soli_withheld",
    "capital_church_tax_withheld",
}
_CHURCH = "capital_church_tax_withheld"
_TAXES = ("tax", "soli", "church")

Id = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{20}$")]
Sha = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Money = Annotated[str, StringConstraints(pattern=r"^-?\d{1,12}\.\d{2}$")]
Line = tuple[Annotated[str, StringConstraints(max_length=40)], Money]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class CertificateIn(_Model):
    """What the person confirmed. The amounts are computed again from the lines."""

    sha256: Sha
    year: int
    issuer: Annotated[str, StringConstraints(max_length=80, strip_whitespace=True)] = ""
    period: Annotated[str, StringConstraints(max_length=40)] | None = None
    part: tuple[int, int] | None = None
    holders: Annotated[int, Field(ge=0, le=20)] = 1
    corrected: bool = False
    lines: Annotated[list[Line], Field(min_length=1, max_length=60)]


class Certificate(_Model):
    id: Id
    sha256: Sha
    issuer: str
    period: str | None = None
    part: tuple[int, int] | None = None
    lines: list[Line]
    # The person it belongs to; None if it belongs to both spouses.
    owner: str | None
    added: str
    # What it added, by question.
    shares: dict[str, Money]


class BankBook(_Model):
    certificates: list[Certificate] = []
    # What was last written, by question.
    totals: dict[str, Money] = {}

    def same_as(self, new: CertificateIn) -> Certificate | None:
        """The same file, or the same certificate downloaded once more."""
        for old in self.certificates:
            same_bank = not old.issuer or not new.issuer or old.issuer.casefold() == new.issuer.casefold()
            same_content = (sorted(old.lines), old.period, old.part) == (
                sorted(new.lines),
                new.period,
                new.part,
            )
            if old.sha256 == new.sha256 or (same_bank and same_content):
                return old
        return None

    def replaced_by(self, new: CertificateIn) -> Certificate | None:
        """The certificate a corrected one stands for; both together would count twice."""
        if not new.corrected:
            return None
        return next(
            (old for old in self.certificates if old.issuer.casefold() == new.issuer.casefold()), None
        )

    def sums(self) -> dict[str, Euro]:
        result: dict[str, Euro] = defaultdict(lambda: ZERO)
        for certificate in self.certificates:
            for key, amount in certificate.shares.items():
                result[key] = result[key] + Euro(amount)
        return dict(result)

    def drop_dead(self, answered: Iterable[str]) -> None:
        """Forgets certificates whose answers the person has deleted altogether."""
        live = set(answered)
        self.certificates = [c for c in self.certificates if live & c.shares.keys()]
        self.totals = {key: total for key, total in self.totals.items() if key in live}


# -- what the lines mean ----------------------------------------------------------------------------------


def fields_of(lines: Sequence[Line], year: int) -> dict[str, Euro]:
    """The amount for each question, before it is known whose it is."""
    known = load_bank_lines(year)
    fields: dict[str, Euro] = {}
    for name, amount in lines:
        for suffix, sign in known[name].get("to", {}).items():
            if name == "foreign_open" and Euro(amount) < ZERO:
                continue
            value = Euro(amount) if sign == "+" else -Euro(amount)
            fields[suffix] = fields.get(suffix, ZERO) + value
    return {name: value for name, value in fields.items() if value != ZERO or name in _ZERO_COUNTS}


def _above(amount: Euro, limit: Euro) -> bool:
    slack = _LEEWAY + Euro(max(Decimal(0), limit.betrag)).mal(
        _LEEWAY_SHARE, ab_cent("tolerance, not a tax rule")
    )
    return amount > limit + slack


def problem_of(lines: Sequence[Line], year: int) -> str | None:
    """Why the printed amounts cannot all be right: `incomplete` or `sums`."""
    names = {name for name, _ in lines}
    of = {name: Euro(amount_of(lines, name)) for name in load_bank_lines(year)}
    has_loss = of["other_loss"] > ZERO or of["share_loss"] > ZERO
    if "capital_income" not in names and (not has_loss or of["share_gain"] > ZERO or of["tax"] > ZERO):
        return "incomplete"
    rate = prozent(load_parameters(year).get("capital.flat_rate").value)
    soli = prozent(lade_regeljahr(year).solidaritaetszuschlag.satz_prozent)
    most = of["capital_income"].mal(rate, ab_cent("§ 32d Abs. 1 EStG (upper limit)"))
    due = of["tax"].mal(soli, ab_cent("§ 4 SolzG"))
    wrong = (
        of["share_gain"] > of["capital_income"]
        or (of["share_gain"] > ZERO and of["share_loss"] > ZERO)
        or _above(of["tax"], most)
        or _above(of["soli"], due)
        or _above(due, of["soli"])
        or _above(of["church"], of["tax"])
    )
    return "sums" if wrong else None


def tax_is_unusual(lines: Sequence[Line], year: int) -> bool:
    """Whether the tax differs from the usual one on the income after the allowance (§ 32d Abs. 1 EStG)."""
    income, used, foreign, tax, church = (
        amount_of(lines, name)
        for name in ("capital_income", "allowance_used", "foreign_credited", "tax", "church")
    )
    rate = prozent(load_parameters(year).get("capital.flat_rate").value)
    # Church tax lowers the tax it is computed on: tax = (rate x e - q) / (1 + rate x k), k = church / tax.
    usual = max(Decimal(0), rate * (income - used) - foreign - rate * church)
    expected = Euro.gerundet(usual, ab_cent("comparison only"))
    return _above(Euro(tax), expected) or _above(expected, Euro(tax))


def split(fields: dict[str, Euro], people: Sequence[str], members: Sequence[str]) -> dict[str, Euro]:
    """The amounts by question of the person. Both spouses get a half each, an odd cent goes to the first.

    `members`: who is in a church. Church tax belongs to them only.
    """
    shares: dict[str, Euro] = {}
    for suffix, amount in fields.items():
        owners = list(people)
        if suffix == _CHURCH and len(members) == 1 and members[0] in owners:
            owners = [members[0]]
        rest = amount
        for at, person in enumerate(owners):
            left = len(owners) - at
            cents = int(abs(rest.betrag).scaleb(2))
            half = (cents + left - 1) // left
            part = Euro(Decimal(-half if rest < ZERO else half).scaleb(-2))
            shares[f"tp.{person}.{suffix}"] = part
            rest = rest - part
    return shares


# -- storage ----------------------------------------------------------------------------------------------


def _row(session: Session, assessment_id: int) -> BankBookRow | None:
    return session.scalars(select(BankBookRow).where(BankBookRow.assessment_id == assessment_id)).first()


def load_book(session: Session, assessment_id: int) -> BankBook:
    row = _row(session, assessment_id)
    return BankBook() if row is None else BankBook.model_validate_json(row.content)


def save_book(session: Session, assessment_id: int, book: BankBook) -> None:
    row = _row(session, assessment_id)
    if row is None:
        session.add(BankBookRow(assessment_id=assessment_id, content=book.model_dump_json()))
    else:
        row.content = book.model_dump_json()
    session.flush()


def delete_book(session: Session, assessment_id: int) -> None:
    session.execute(delete(BankBookRow).where(BankBookRow.assessment_id == assessment_id))


def forget_person(session: Session, assessment_id: int, person: str) -> None:
    """A person who leaves the case takes the certificates along; the answers go with the person."""
    book = load_book(session, assessment_id)
    if book.certificates:
        start = f"tp.{person}."
        book.certificates = [
            c for c in book.certificates if not any(key.startswith(start) for key in c.shares)
        ]
        book.totals = {key: total for key, total in book.totals.items() if not key.startswith(start)}
        save_book(session, assessment_id, book)


def export_book(session: Session, assessment_id: int) -> dict[str, Any]:
    """For the case file."""
    return load_book(session, assessment_id).model_dump(mode="json")


def import_book(session: Session, assessment_id: int, content: Any, people: set[str]) -> None:
    """Raises `ValueError` if the book is not valid or names nobody of the case."""
    if content is None:
        return
    book = BankBook.model_validate(content)
    if any(
        key.split(".")[1:2] and key.split(".")[1] not in people for c in book.certificates for key in c.shares
    ):
        raise ValueError("A bank certificate names an unknown taxpayer")
    if book.certificates:
        save_book(session, assessment_id, book)


Existing = Literal["add", "replace"]
