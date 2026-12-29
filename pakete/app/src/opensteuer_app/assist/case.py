"""One stored case as the assistant reads it: names, answers and amounts in German words.

Entity ids are replaced by short ones of its own (`p1`, `k1`, `s1`), because an imported case may use names as
ids. Nothing here changes the case.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from functools import cached_property
from typing import Any

from sqlalchemy.orm import Session
from steuerkern import calculate
from steuerkern.engine import Engine
from steuerkern.model import Assessment
from steuerkern.regeln import RegelFehler, RegelJahrFehlt

from opensteuer_app import service
from opensteuer_app.assist.knowledge import german_number
from opensteuer_app.assist.privacy import Mask, is_sensitive, sensitive_nodes, sensitive_patterns
from opensteuer_app.assist.settings import Access
from opensteuer_app.catalogue import Catalogue, Entry
from opensteuer_app.database import AssessmentRow, EntityRow
from opensteuer_app.overview import build_overview, empty_overview
from opensteuer_app.refusals import refusal_views

__all__ = ["Case", "Discreet", "Statute", "euro", "german_date"]

# Turns an engine citation into the statute references shown to people.
Statute = Callable[[Any, str, str], str]

_KIND = {"taxpayer": "Person", "child": "Kind"}
_SOURCE = {
    "employment": "Arbeitgeber",
    "pension": "Rente",
    "business": "Betrieb",
    "self_employed": "Betrieb",
    "rental": "Vermietung",
    "agriculture": "Hof",
}
_SHORT = {"taxpayer": "p", "child": "k", "source": "s"}
_SHARED_WORK = re.compile(r"^(home_office_|business_travel$|travel_|trip_abroad_|double_household$|dhh_)")
_BUSINESS = re.compile(r"^(profit|partial_income_|trade_tax_|cash_accounting$|eur_|disposal)")


def euro(value: Decimal | str) -> str:
    """ "10548.00" -> "10.548 €", "-12.50" -> "-12,50 €"."""
    return german_number(re.sub(r"\.00$", "", str(value))) + " €"


def german_date(iso: str) -> str:
    year, month, day = iso.split("-")
    return f"{day}.{month}.{year}"


def _asks_source(entry: Entry, kind: str | None) -> bool:
    """Whether a question belongs to this kind of source; the same split as in web/src/plan.ts."""
    name = entry.key.split(".", 2)[-1]
    pension = name.startswith("pension_") and entry.ask is None
    business = _BUSINESS.search(name) is not None
    rental = name.startswith("rental_")
    farm = re.search(r"^(farm_|wood_)", name) is not None
    shared = _SHARED_WORK.search(name) is not None
    if kind == "rental":
        return rental
    if kind == "pension":
        return pension
    if kind == "agriculture":
        own = re.search(r"^(profit$|trade_tax_|eur_flat_|eur_care_)", name) is None
        return farm or shared or (business and own)
    if kind in ("business", "self_employed"):
        return business or shared
    return not (pension or business or rental or farm)


@dataclass(frozen=True)
class Answer:
    key: str
    label: str
    value: str


class Discreet:
    """What a case may show while nobody has agreed to more: nothing about religion, health, trade union or
    party, and no sum that would give it away."""

    year: int
    sensitive: bool
    catalogue: Catalogue
    # As `build_overview` gives it.
    overview: dict[str, Any]

    def hidden(self, key: str) -> bool:
        """Whether an answer needs the second consent."""
        found = self.catalogue.match(key)
        return not self.sensitive and (found is None or found.entry.key in sensitive_patterns(self.year))

    def node_hidden(self, node: str | None) -> bool:
        return not self.sensitive and node is not None and node in sensitive_nodes(self.year)

    def origin_hidden(self, name: str | None) -> bool:
        """An amount that is hidden itself or, as its sum, would give a hidden part away.

        The totals of the calculation stay: without them nothing could be explained any more.
        """
        origin = self.overview["origins"].get(name) if name else None
        if origin is None or self.sensitive:
            return False
        if self.node_hidden(origin["node"]):
            return True
        steps = self.overview["steps"]
        if any(step["origin"] == name and step["op"] == "equals" for step in steps):
            return False
        return any(self.part_hidden(part) for part in origin["parts"])

    def part_hidden(self, part: dict[str, Any]) -> bool:
        ref, key = part.get("ref"), part.get("key")
        return self.node_hidden(ref.partition("@")[0] if ref else None) or bool(key and self.hidden(key))

    def refusal_hidden(self, view: dict[str, Any]) -> bool:
        if self.sensitive:
            return False
        return is_sensitive(view["code"], view["title"], view["text"]) or bool(
            view["key"] and self.hidden(view["key"])
        )


class Case(Discreet):
    """Read within one session; `access` decides what may be named."""

    def __init__(self, session: Session, row: AssessmentRow, access: Access, statute: Statute) -> None:
        self.session = session
        self.row = row
        self.access = access
        self.year, self.sensitive = row.year, access.sensitive
        self._statute = statute
        self.catalogue = service.catalogue_of(row.year)
        self.entities = service.entities_of(session, row.id)
        counts: dict[str, int] = {}
        self._alias: dict[str, str] = {}
        self._placeholder: dict[str, str] = {}
        for entity in self.entities:
            word = _KIND.get(entity.kind) or _SOURCE.get(entity.source_kind or "", "Arbeitgeber")
            for name in (entity.kind, word):
                counts[name] = counts.get(name, 0) + 1
            self._alias[entity.ref] = f"{_SHORT[entity.kind]}{counts[entity.kind]}"
            self._placeholder[entity.ref] = f"{word}_{counts[word]}"
        self._words = counts

    # -- names and keys --------------------------------------------------------------------------------

    @cached_property
    def mask(self) -> Mask:
        people, others = {}, {}
        for entity in self.entities:
            if entity.label:
                target = others if entity.kind == "source" else people
                target[self._placeholder[entity.ref]] = entity.label
            else:
                others[self._placeholder[entity.ref]] = self._plain_name(entity)
        return Mask(people, others, [e.address for e in self.entities if e.address])

    def _plain_name(self, entity: EntityRow) -> str:
        if entity.label:
            return entity.label
        word, _, number = self._placeholder[entity.ref].partition("_")
        return f"{word} {number}" if self._words[word] > 1 else word

    def name(self, ref: str) -> str:
        entity = next(e for e in self.entities if e.ref == ref)
        return self._placeholder[ref] if self.access.masked else self._plain_name(entity)

    def outside(self, key: str) -> str:
        """A fact key with the short ids."""
        return ".".join(self._alias.get(part, part) for part in key.split("."))

    def inside(self, key: str) -> str:
        """The stored form of a key with short ids."""
        refs = {alias: ref for ref, alias in self._alias.items()}
        return ".".join(refs.get(part, part) for part in key.split("."))

    def keys_of(self, pattern: str) -> list[str]:
        """The keys a question of the catalogue has in this case; the first item of a repeated one."""
        entry = next((e for e in self.catalogue.entries if e.key == pattern), None)
        if entry is None:
            return []
        first = pattern.replace("{n}", "1")
        if entry.entity == "household":
            return [first]
        if entry.entity == "link":
            links = service.links_of(self.session, self.row.id)
            return [
                first.replace("{child}", link.child_ref).replace("{taxpayer}", link.taxpayer_ref)
                for link in links
            ]
        return [
            first.replace(f"{{{entry.entity}}}", entity.ref)
            for entity in self.entities
            if entity.kind == entry.entity
            and (entity.kind != "source" or _asks_source(entry, entity.source_kind))
        ]

    def owner(self, key: str) -> str:
        """Whom a key is about, in brackets, if there is anybody to confuse."""
        refs = [part for part in key.split(".")[1:3] if part in self._alias]
        return f" ({', '.join(self.name(ref) for ref in refs)})" if refs else ""

    def label(self, key: str) -> str:
        found = self.catalogue.match(key)
        assert found is not None
        text = self.catalogue.texts[found.entry.key].label.replace("\u00ad", "")
        number = found.groups.get("n")
        return f"{text}{f' (Eintrag {number})' if number else ''}{self.owner(key)}"

    # -- answers ---------------------------------------------------------------------------------------

    def value_text(self, key: str, value: bool | str | Decimal) -> str:
        found = self.catalogue.match(key)
        assert found is not None
        entry = found.entry
        text = str(value)
        if entry.type == "yes_no":
            return "ja" if value is True or text.lower() == "true" else "nein"
        if entry.type == "amount":
            return euro(text)
        if entry.type == "number":
            return german_number(text)
        if entry.type == "date":
            # The day of birth identifies a person, the year decides about the tax.
            born = entry.key.endswith("birth_date") and self.access.masked
            return text[:4] if born else german_date(text)
        options = self.catalogue.texts[entry.key].options
        return ", ".join(options.get(part, part).replace("\u00ad", "") for part in text.split(","))

    def answers(self) -> list[Answer]:
        """The answers in effect; those that need another consent are left out."""
        found = []
        for row in service.resolved_rows(self.session, self.row.id):
            if self.catalogue.match(row.key) is None or self.hidden(row.key):
                continue
            value = json.loads(row.value, parse_float=Decimal)
            found.append(Answer(row.key, self.label(row.key), self.value_text(row.key, value)))
        return found

    def answer_of(self, key: str) -> str | None:
        return next((a.value for a in self.answers() if a.key == key), None)

    def stored(self, key: str) -> bool | str | None:
        """The answer in effect as it is stored, None without one."""
        for row in service.resolved_rows(self.session, self.row.id):
            if row.key == key:
                value: bool | str = json.loads(row.value, parse_float=Decimal)
                return value
        return None

    # -- calculation -----------------------------------------------------------------------------------

    @cached_property
    def assessment(self) -> Assessment | None:
        """The engine input, None while not all people are entered."""
        try:
            return service.build_assessment(self.session, self.row)
        except service.Problem:
            return None

    @cached_property
    def overview(self) -> dict[str, Any]:
        if self.assessment is None:
            return empty_overview(self.row.year)
        try:
            return build_overview(Engine(self.assessment, trace=True), self.catalogue, self._statute)
        except (RegelJahrFehlt, RegelFehler):
            return empty_overview(self.row.year)

    @cached_property
    def open(self) -> tuple[list[str], list[dict[str, Any]]]:
        """(keys the calculation still needs, reasons why it cannot compute the case)."""
        if self.assessment is None:
            return [], []
        try:
            outcome = calculate(self.assessment, trace=False)
        except (RegelJahrFehlt, RegelFehler):
            return [], []
        keys = [text.partition(" (")[0] for text in outcome.missing]
        return (
            [key for key in dict.fromkeys(keys) if self.catalogue.match(key) is not None],
            refusal_views(self.catalogue, outcome.refusals),
        )
