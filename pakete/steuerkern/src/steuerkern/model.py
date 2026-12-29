"""Input model: one assessment (Veranlagung) with its entities, facts, claims, carry-forwards and holdings.

Entities (taxpayers, children, income sources) give the structure. Every number or answer about them is a
`Fact` under a stable key that never uses a list index:

    tp.<taxpayer id>.<field>        e.g. tp.a.church
    src.<source id>.<field>         e.g. src.emp-1.gross_wage
    child.<child id>.<field>        e.g. child.k1.childcare_costs
    link.<child id>.<taxpayer id>.<field>
    hh.<field>                      e.g. hh.craftsmen_labour_costs

Several facts may exist for one key (user input, ELSTER pre-filled data, kontor, a document, last year,
an estimate). `resolve_facts` picks one by origin priority; two facts of the same top priority with
different values are a conflict, and the key counts as missing until the user decides.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

__all__ = [
    "ORIGIN_PRIORITY",
    "Assessment",
    "Carryforward",
    "Child",
    "ChildLink",
    "Claim",
    "Fact",
    "FactValue",
    "Holding",
    "IncomeSource",
    "ResolvedFact",
    "Taxpayer",
    "resolve_facts",
]

Origin = Literal[
    "user",
    "voice",
    "assistant",
    "prefill",
    "kontor",
    "document",
    "previous_year",
    "assessment_notice",
    "estimate",
]

# Lower number wins (docs/adr/0001). Assessment notices and separate findings are entered as facts of
# origin "assessment_notice" and rank like documents. "voice" is an answer the person said and confirmed.
# "assistant" was entered by the person's own AI assistant (docs/app/e9-assistants.md): better than an
# old document, but the word of the person wins.
ORIGIN_PRIORITY: dict[str, int] = {
    "user": 0,
    "voice": 0,
    "assistant": 1,
    "prefill": 2,
    "kontor": 3,
    "document": 4,
    "assessment_notice": 4,
    "previous_year": 5,
    "estimate": 6,
}

FactValue = Decimal | bool | str | date

_ID = r"[a-z0-9][a-z0-9-]{0,39}"
_KEY = re.compile(rf"^(tp\.{_ID}|src\.{_ID}|child\.{_ID}|link\.{_ID}\.{_ID}|hh)\.[a-z][a-z0-9_]*$")


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Taxpayer(_Model):
    """A person assessed; all data about them (birth date, church, ...) are facts `tp.<id>.<field>`."""

    id: str


class Child(_Model):
    """A child; all data about it are facts `child.<id>.<field>`."""

    id: str


class ChildLink(_Model):
    """Relationship of a child to one taxpayer (§ 32 Abs. 1 EStG)."""

    child_id: str
    taxpayer_id: str
    relation: Literal["own", "foster", "step_or_grandparent"]


class IncomeSource(_Model):
    id: str
    taxpayer_id: str
    kind: Literal["employment", "business", "self_employed", "pension", "rental", "agriculture"]


class Fact(_Model):
    key: str
    value: FactValue
    origin: Origin

    @field_validator("key")
    @classmethod
    def _key_format(cls, key: str) -> str:
        if not _KEY.match(key):
            raise ValueError(f"Invalid fact key {key!r}")
        return key

    @field_validator("value", mode="before")
    @classmethod
    def _no_float(cls, value: object) -> object:
        if isinstance(value, float):
            raise ValueError("Amounts are strings or Decimal, never float")
        return value


CLAIM_KINDS: frozenset[str] = frozenset(
    {"waive_loss_carryback", "capital_tariff_check", "retained_profit_34a"}
)
"""Claim kinds the engine reads; a claim of another kind has no effect.

`retained_profit_34a` is read only to report the case as unsupported, so it must stay accepted as input.
A child allowance transfer is stated with the facts `link.<child>.<taxpayer>.allowance_transfer`.
"""


class Claim(_Model):
    """An application or option the taxpayer chooses (Antrag), e.g. a transfer of a child allowance."""

    kind: str
    entity_id: str | None = None
    value: FactValue = True


class Carryforward(_Model):
    """Amount carried into the year per taxpayer; computed from E1c on."""

    taxpayer_id: str
    pot: Literal[
        "loss_10d",
        "capital_loss_shares",
        "capital_loss_other",
        "other_services_22_3",
        "private_sales_23",
        "commercial_animal_15_4",
        "large_donation",
    ]
    amount: Decimal
    origin: Literal["separate_finding", "previous_result", "user"]


class Holding(_Model):
    """Long-lived asset a later year depends on (depreciable asset, fund units, private sale asset)."""

    id: str
    taxpayer_id: str
    kind: Literal["depreciable_asset", "fund_units", "private_sale_asset"]
    acquired: date
    cost: Decimal


class Assessment(_Model):
    """One assessment: § 25 single, § 26b joint, or § 26a separate assessment of a spouse."""

    year: int
    filing: Literal["single", "joint", "separate"]
    taxpayers: tuple[Taxpayer, ...]
    children: tuple[Child, ...] = ()
    child_links: tuple[ChildLink, ...] = ()
    sources: tuple[IncomeSource, ...] = ()
    facts: tuple[Fact, ...] = ()
    claims: tuple[Claim, ...] = ()
    carryforwards: tuple[Carryforward, ...] = ()
    holdings: tuple[Holding, ...] = ()

    @model_validator(mode="after")
    def _consistent(self) -> Assessment:
        expected = 2 if self.filing == "joint" else 1
        if len(self.taxpayers) != expected:
            raise ValueError(f"filing {self.filing} needs {expected} taxpayer(s)")
        ids = [t.id for t in self.taxpayers] + [c.id for c in self.children] + [s.id for s in self.sources]
        if len(ids) != len(set(ids)):
            raise ValueError("Entity ids must be unique")
        taxpayers = {t.id for t in self.taxpayers}
        children = {c.id for c in self.children}
        for link in self.child_links:
            if link.child_id not in children or link.taxpayer_id not in taxpayers:
                raise ValueError(f"Child link {link.child_id}/{link.taxpayer_id} points to unknown entities")
        for source in self.sources:
            if source.taxpayer_id not in taxpayers:
                raise ValueError(f"Source {source.id} points to unknown taxpayer")
        return self

    def taxpayer_ids(self) -> tuple[str, ...]:
        return tuple(t.id for t in self.taxpayers)

    def child_ids(self) -> tuple[str, ...]:
        return tuple(c.id for c in self.children)

    def sources_of(self, taxpayer_id: str, kind: str | None = None) -> tuple[str, ...]:
        return tuple(
            s.id for s in self.sources if s.taxpayer_id == taxpayer_id and (kind is None or s.kind == kind)
        )

    def links_of_child(self, child_id: str) -> tuple[ChildLink, ...]:
        return tuple(link for link in self.child_links if link.child_id == child_id)

    def claim(self, kind: str, entity_id: str | None = None) -> Claim | None:
        for claim in self.claims:
            if claim.kind == kind and claim.entity_id == entity_id:
                return claim
        return None


class ResolvedFact(_Model):
    key: str
    value: FactValue | None
    origin: str | None
    conflict: bool = False


def _normalised(value: object) -> object:
    """Comparable form of a fact value: numbers (also numeric strings) as Decimal, the rest unchanged."""
    if isinstance(value, bool):
        return value
    if isinstance(value, int | Decimal):
        return Decimal(value)
    if isinstance(value, str):
        try:
            return Decimal(value)
        except InvalidOperation:
            return value
    return value


def resolve_facts(facts: tuple[Fact, ...]) -> dict[str, ResolvedFact]:
    """One value per key by origin priority; equal top priority with different values is a conflict."""
    by_key: dict[str, list[Fact]] = {}
    for fact in facts:
        by_key.setdefault(fact.key, []).append(fact)
    resolved: dict[str, ResolvedFact] = {}
    for key, candidates in by_key.items():
        best = min(ORIGIN_PRIORITY[f.origin] for f in candidates)
        top = [f for f in candidates if ORIGIN_PRIORITY[f.origin] == best]
        if len({_normalised(f.value) for f in top}) > 1:
            resolved[key] = ResolvedFact(key=key, value=None, origin=None, conflict=True)
        else:
            resolved[key] = ResolvedFact(key=key, value=top[0].value, origin=top[0].origin)
    return resolved
