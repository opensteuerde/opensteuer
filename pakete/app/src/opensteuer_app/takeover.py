"""The same people in another year: what a new case takes over from an existing one, what it only remembers,
and the cases that belong together. Which answer lasts is said in catalogue/lasting.yaml; the rules are
described in docs/app/e4p-persons-and-years.md.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session
from steuerkern import calculate
from steuerkern.geld import Euro
from steuerkern.regeln import RegelFehler, RegelJahrFehlt

from opensteuer_app import crypto_book
from opensteuer_app.catalogue import Catalogue, Entry, Match, Topic
from opensteuer_app.database import AssessmentRow, EntityRow, HouseholdRow, write_fact
from opensteuer_app.service import (
    ASSISTANT,
    OWN_WORD,
    Problem,
    add_entity,
    build_assessment,
    catalogue_of,
    change_fact,
    current_rows,
    entities_of,
    links_of,
    resolved_rows,
)

__all__ = [
    "join_known_people",
    "remove_item",
    "rename_people",
    "start_other_year",
    "years_of",
]

Values = dict[str, bool | str]
_HOUSEHOLD = "hh"
_BUSINESS = ("business", "self_employed", "agriculture")
# With these a loss can be left over at the end of the year.
_LOSS_TOPICS = {"loss", "participations", "private_sales", "share_sale"}


# -- the cases of the same people -----------------------------------------------------------------------


def years_of(session: Session, row: AssessmentRow) -> list[AssessmentRow]:
    """The cases of the same people: one household and, for spouses who file apart, one name."""
    return list(
        session.scalars(
            select(AssessmentRow)
            .where(AssessmentRow.household_id == row.household_id, AssessmentRow.label == row.label)
            .order_by(AssessmentRow.year, AssessmentRow.id)
        )
    )


def rename_people(session: Session, row: AssessmentRow, label: str, people: Mapping[str, str]) -> None:
    """Changes the names in every year of these people; `people` by the id of the taxpayer."""
    cases = years_of(session, row)
    household = session.get_one(HouseholdRow, row.household_id)
    others = session.scalars(select(AssessmentRow).where(AssessmentRow.household_id == household.id))
    rest = [other for other in others if other not in cases]
    if any(other.label == label for other in rest):
        raise Problem(409, "Another person of this household has this name")
    for case in cases:
        case.label = label
        for entity in entities_of(session, case.id):
            if entity.kind == "taxpayer" and entity.ref in people:
                entity.label = people[entity.ref]
    if not rest:
        household.name = label


def _birth_dates(session: Session, row: AssessmentRow) -> list[str]:
    """Sorted; empty unless it is known for everyone who files."""
    people = [e.ref for e in entities_of(session, row.id) if e.kind == "taxpayer"]
    known = {
        r.key: json.loads(r.value, parse_float=Decimal)
        for r in resolved_rows(session, row.id)
        if r.key.endswith("birth_date")
    }
    found = [known.get(f"tp.{ref}.birth_date") for ref in people]
    return sorted(str(day) for day in found) if found and all(found) else []


def _household_of(session: Session, label: str, born: list[str], but: int | None = None) -> int | None:
    """The household with a case of people of this name and these birth dates."""
    if not born:
        return None
    for row in session.scalars(select(AssessmentRow).where(AssessmentRow.label == label)):
        if row.household_id != but and _birth_dates(session, row) == born:
            return row.household_id
    return None


def join_known_people(session: Session, row: AssessmentRow) -> None:
    """Puts a case that was loaded from a file to the other years of the same people."""
    known = _household_of(session, row.label, _birth_dates(session, row), but=row.household_id)
    if known is not None:
        empty = session.get_one(HouseholdRow, row.household_id)
        row.household_id = known
        session.flush()
        session.delete(empty)


# -- entries of a list ------------------------------------------------------------------------------------


def _owner(key: str) -> str:
    """`src.s1.` of `src.s1.eur_assets`."""
    return key[: key.rindex(".") + 1]


def without_item(values: Values, catalogue: Catalogue, count_key: str, number: int) -> Values:
    """The answers without one entry of a list; the entries behind it move up."""
    owner, name = _owner(count_key), count_key[len(_owner(count_key)) :]
    left: Values = {}
    orphans: list[tuple[str, int]] = []
    for key, value in values.items():
        found = catalogue.match(key) if key.startswith(owner) else None
        if found is None or _owner(key) != owner:
            left[key] = value
            continue
        if found.entry.repeat == name:
            at = int(found.groups["n"])
            if at != number:
                left[_key(found.entry, {**found.groups, "n": str(at - (at > number))})] = value
        elif found.entry.refers_to == name and str(value).isdigit() and int(value) >= number:
            if int(value) == number:
                orphans.append((owner + str(found.entry.repeat), int(found.groups["n"])))
            left[key] = str(int(value) - 1)
        else:
            left[key] = value
    count = int(str(values.get(count_key) or 0)) - 1
    if count > 0:
        left[count_key] = str(count)
    else:
        left.pop(count_key, None)
    for list_key, at in sorted(orphans, reverse=True):
        left = without_item(left, catalogue, list_key, at)
    return left


def remove_item(
    session: Session, assessment: AssessmentRow, count_key: str, number: int, origin: str = "user"
) -> None:
    """Removes one entry of a list from the case, whatever its place, with what is remembered of it.

    What moves up stays the word of whoever gave it, the person or the assistant."""
    catalogue = catalogue_of(assessment.year)
    found = catalogue.match(count_key)
    if found is None or not any(e.repeat == found.entry.key.rsplit(".", 1)[1] for e in catalogue.entries):
        raise Problem(422, "This is not a list of entries")
    rows = resolved_rows(session, assessment.id)
    before = {r.key: json.loads(r.value, parse_float=Decimal) for r in rows}
    given = {r.key: r.origin for r in rows}
    if not 1 <= number <= int(str(before.get(count_key) or 0)):
        raise Problem(404, "No such entry")
    after = without_item(before, catalogue, count_key, number)
    for key in sorted(before.keys() | after.keys()):
        if before.get(key) != after.get(key):
            moved = given.get(_next_entry(catalogue, key), given.get(key, origin))
            own = moved in OWN_WORD or (origin != ASSISTANT and moved != ASSISTANT)
            hand = "user" if own else ASSISTANT
            change_fact(session, assessment, key, after.get(key), hand, replace=True)
    if assessment.previous:
        previous = json.loads(assessment.previous, parse_float=Decimal)
        # The lasting answers say which entries of other lists go with it.
        known = {key: value for key, value in before.items() if _lasts(catalogue, key)}
        left = without_item({**previous["values"], **known}, catalogue, count_key, number)
        previous["values"] = {key: value for key, value in left.items() if not _lasts(catalogue, key)}
        assessment.previous = json.dumps(previous)


def _next_entry(catalogue: Catalogue, key: str) -> str:
    """`src.s1.tool_3_price` for `src.s1.tool_2_price`; an answer outside of a list stays itself."""
    found = catalogue.match(key)
    if found is None or not found.entry.repeat:
        return key
    return _key(found.entry, {**found.groups, "n": str(int(found.groups["n"]) + 1)})


def _lasts(catalogue: Catalogue, key: str) -> bool:
    found = catalogue.match(key)
    return found is not None and found.entry.lasting


# -- a case for another year ------------------------------------------------------------------------------


def _key(entry: Entry, groups: Mapping[str, str]) -> str:
    key = entry.key
    for name, value in groups.items():
        key = key.replace("{" + name + "}", value)
    return key


@dataclass
class _Gone:
    """What does not come along: it ended, or in the earlier year it was not there yet."""

    entities: set[str] = field(default_factory=set)
    items: set[tuple[str, int]] = field(default_factory=set)
    topics: set[str] = field(default_factory=set)


@dataclass
class _Source:
    """The answers of the case that is taken over, with their catalogue entries."""

    year: int
    entities: list[EntityRow]
    answers: dict[str, tuple[Match, bool | str]]

    def value(self, key: str) -> bool | str | None:
        return self.answers[key][1] if key in self.answers else None


def _read(session: Session, row: AssessmentRow) -> _Source:
    catalogue = catalogue_of(row.year)
    answers: dict[str, tuple[Match, bool | str]] = {}
    for fact in resolved_rows(session, row.id):
        if (found := catalogue.match(fact.key)) is not None:
            answers[fact.key] = (found, json.loads(fact.value, parse_float=Decimal))
    # A default that is the year itself would silently move to the new year, e.g. the purchase of a laptop.
    for entry in catalogue.entries:
        if not entry.lasting or entry.default != str(row.year) or entry.repeat is None:
            continue
        for key, (found, count) in list(answers.items()):
            if key.endswith("." + entry.repeat) and found.entry.entity == entry.entity:
                for n in range(1, int(str(count)) + 1):
                    groups = {**found.groups, "n": str(n)}
                    answers.setdefault(
                        _key(entry, groups), (Match(entry=entry, groups=groups), str(row.year))
                    )
    return _Source(row.year, entities_of(session, row.id), answers)


def _is_over(source: _Source, found: Match, value: bool | str) -> bool:
    ending = found.entry.ends
    if ending is None or value in (False, "0"):
        return False
    stem = _key(found.entry, found.groups).rsplit("_disposal_month", 1)[0]
    return not any(source.value(f"{stem}_{name}") == other for name, other in ending.unless.items())


def _gone(source: _Source, year: int) -> _Gone:
    gone = _Gone()
    for key, (found, value) in source.answers.items():
        entry, groups = found.entry, found.groups
        over = year > source.year and _is_over(source, found, value)
        dated = entry.type == "date" or key.endswith("_year")
        later = entry.lasting and dated and int(str(value)[:4]) > year
        if not over and not later:
            continue
        if "n" in groups:
            gone.items.add((_owner(key) + str(entry.repeat), int(groups["n"])))
        elif entity := groups.get("source") or groups.get("child"):
            gone.entities.add(entity)
        elif entry.topic:
            gone.topics.add(entry.topic)
    return gone


def _topic_of(catalogue: Catalogue, entry: Entry, source_kind: str | None) -> Topic | None:
    """The tile that asks for the entry, as in `topicIdOf` of web/src/plan.ts."""
    topics = {topic.id: topic for topic in catalogue.topics}
    if source_kind == "agriculture" and entry.topic == "business":
        return topics["agriculture"]
    if source_kind in _BUSINESS:
        for topic in catalogue.topics:
            if topic.reuses is not None and topic.reuses == entry.topic:
                return topic
    return topics.get(entry.topic or "")


def _chosen_topics(
    source: _Source, interview: dict[str, Any], catalogue: Catalogue, kept: list[EntityRow], gone: _Gone
) -> dict[str, dict[str, bool]]:
    """The tiles of last year that can apply again. Nothing is stored for the others: they are open."""
    people = [e.ref for e in kept if e.kind == "taxpayer"]
    sources = {e.ref: e for e in kept if e.kind == "source"}
    chosen: set[tuple[str, str]] = set()
    for owner, choices in (interview.get("topics") or {}).items():
        if owner == _HOUSEHOLD or owner in people:
            chosen |= {(owner, topic) for topic, applies in choices.items() if applies is True}
    # Imported and older cases have answers without a chosen tile.
    for found, value in source.answers.values():
        entity = sources.get(found.groups.get("source", ""))
        if value in (False, "0", "0.00", "none") or ("source" in found.groups and entity is None):
            continue
        topic = _topic_of(catalogue, found.entry, entity.source_kind if entity else None)
        if topic is None:
            continue
        owner = entity.taxpayer_ref if entity else found.groups.get("taxpayer")
        if topic.entity == "household":
            chosen.add((_HOUSEHOLD, topic.id))
        elif owner in people:
            chosen.add((str(owner), topic.id))
        elif owner is None and not any((person, topic.id) in chosen for person in people):
            chosen |= {(person, topic.id) for person in people}
    kinds = {
        (e.taxpayer_ref, "business" if e.source_kind == "self_employed" else e.source_kind)
        for e in sources.values()
    }
    chosen |= {(str(owner), str(kind)) for owner, kind in kinds}

    says = {key.rsplit(".", 1)[1] for key, (_, value) in source.answers.items() if value is True}
    topics = {topic.id: topic for topic in catalogue.topics}

    def applies(owner: str, name: str) -> bool:
        topic = topics.get(name)
        if topic is None or topic.event or name in gone.topics:
            return False
        if topic.source is not None and (owner, topic.source) not in kinds:
            return False
        if topic.requires == "child":
            return any(e.kind == "child" for e in kept)
        if topic.requires in ("church", "cash_accounting", "average_rate"):
            fact = {"church": "church_member", "average_rate": "farm_average_rate"}
            return fact.get(topic.requires, topic.requires) in says
        return topic.requires is None or any(
            other == topic.requires for who, other in chosen if owner in (who, _HOUSEHOLD)
        )

    while (left := {item for item in chosen if applies(*item)}) != chosen:
        chosen = left
    result: dict[str, dict[str, bool]] = {}
    for owner, topic in sorted(chosen):
        result.setdefault(owner, {})[topic] = True
    return result


def _chosen_pictures(interview: dict[str, Any], kept: list[EntityRow]) -> dict[str, dict[str, Any]]:
    """The things chosen on the picture walls. Their amounts are asked again, the old one is only shown."""
    owners = {_HOUSEHOLD, *(e.ref for e in kept)}
    return {
        wall: {
            name: {**entry, "amount": "", "last": entry.get("amount") or entry.get("last") or ""}
            for name, entry in picks.items()
        }
        for wall, picks in (interview.get("picks") or {}).items()
        if wall.rpartition(":")[2] in owners
    }


def _reminders(source: _Source, year: int, catalogue: Catalogue) -> Values:
    """Amounts and numbers of the year, shown beside the empty field; balances from what makes them up."""
    entries = {entry.key: entry for entry in catalogue.entries}
    counted = {e.key.rsplit(".", 1)[1] for e in catalogue.entries if e.lasting}
    values: Values = {}
    for key, (found, value) in source.answers.items():
        entry = entries.get(found.entry.key)
        if (
            entry is None
            or entry.lasting
            or entry.opening is not None
            or entry.ends is not None
            or entry.type not in ("amount", "number")
        ):
            continue
        if (entry.repeat is None or entry.repeat in counted) and Decimal(str(value)) != 0:
            values[key] = value
    if year != source.year + 1:
        return values
    for entry in catalogue.entries:
        stem = re.sub(r"[a-z0-9][a-z_0-9]*$", "", entry.key)  # up to and with the dot or `{n}_`
        for name in entry.opening or ():
            for found, value in source.answers.values():
                if found.entry.key != stem + name:
                    continue
                key = _key(entry, found.groups)
                total = Euro(str(values.get(key, "0"))) + Euro(str(value))
                if total != Euro(0):
                    values[key] = str(total.betrag)
    return values


def _carried(session: Session, row: AssessmentRow, people: list[str]) -> tuple[list[dict[str, str]], bool]:
    """Balances that the calculation of last year leaves for these people, and whether they are known."""
    try:
        found = calculate(build_assessment(session, row), trace=False).carryforwards
    except (Problem, RegelJahrFehlt, RegelFehler):
        found = None
    entries = [
        {"taxpayer_id": item.taxpayer_id, "pot": item.pot, "amount": str(item.amount)}
        for item in found or ()
        if item.taxpayer_id in people and item.amount
    ]
    return entries, found is not None


def start_other_year(
    session: Session,
    source: AssessmentRow,
    year: int,
    *,
    filing: str | None = None,
    person: str | None = None,
    partner: str | None = None,
    label: str | None = None,
) -> AssessmentRow:
    """A new case for `year` with the people of `source`, what lasts about them and the chosen topics.

    `person` files without the other one of a couple, `partner` is the name of somebody who joins. Amounts of
    the year are never taken over: they are kept apart in `previous` and only shown."""
    filing = filing or source.filing
    if year == source.year:
        raise Problem(422, "The case is about this year already")
    catalogue = catalogue_of(year)
    entities = entities_of(session, source.id)
    people = [e.ref for e in entities if e.kind == "taxpayer"]
    if person is not None and person not in people:
        raise Problem(422, "This person is not part of the case")
    if (filing != "joint" and len(people) > 1) != (person is not None):
        raise Problem(422, "One of two people has to be named, and only then")
    if (filing == "joint" and len(people) == 1) != (partner is not None):
        raise Problem(422, "A joint return of one person needs the name of the other one, and only then")
    changed = person is not None or partner is not None
    name = (label or source.label) if changed else source.label
    household_id: int | None = source.household_id
    if changed:
        born = [
            json.loads(r.value, parse_float=Decimal)
            for r in resolved_rows(session, source.id)
            if r.key == f"tp.{person}.birth_date"
        ]
        household_id = _household_of(session, name, born)
        if household_id is None:
            household = HouseholdRow(name=name)
            session.add(household)
            session.flush()
            household_id = household.id
    known = session.scalars(select(AssessmentRow).where(AssessmentRow.household_id == household_id))
    if any(row.year == year and row.label == name for row in known):
        raise Problem(409, "This household has a case for this year already")

    read = _read(session, source)
    gone = _gone(read, year)
    staying = [person] if person is not None else people
    links = [link for link in links_of(session, source.id) if link.taxpayer_ref in staying]
    kept = [
        e
        for e in entities
        if e.ref not in gone.entities
        and (
            (e.kind == "taxpayer" and e.ref in staying)
            or (e.kind == "source" and e.taxpayer_ref in staying)
            or (e.kind == "child" and any(link.child_ref == e.ref for link in links))
        )
    ]
    before = json.loads(source.interview or "{}", parse_float=Decimal)
    interview = {
        "children": sum(e.kind == "child" for e in kept),
        "from_year": source.year,
        "topics": _chosen_topics(read, before, catalogue, kept, gone),
    }
    if pictures := _chosen_pictures(before, kept):
        interview["picks"] = pictures
    row = AssessmentRow(
        household_id=household_id, year=year, filing=filing, label=name, interview=json.dumps(interview)
    )
    session.add(row)
    session.flush()
    joins = next(f"p{n}" for n in (1, 2, 3) if f"p{n}" not in people)
    if partner is not None:
        kept.insert(len(people), EntityRow(kind="taxpayer", ref=joins, label=partner))
    for e in kept:
        relations = [(link.taxpayer_ref, link.relation) for link in links if link.child_ref == e.ref]
        add_entity(
            session,
            row,
            kind=e.kind,
            ref=e.ref,
            label=e.label,
            taxpayer_ref=e.taxpayer_ref,
            source_kind=e.source_kind,
            links=relations + ([(joins, "own")] if partner is not None and e.kind == "child" else []),
            address=e.address,
        )

    refs = {e.ref for e in kept}
    crypto_book.copy_books(session, source.id, source.year, row.id, staying)
    # A change of church or state within the year makes these answers different in another year.
    moved = {
        r.key.split(".")[1]
        for r in current_rows(session, source.id)
        if not r.tombstone and re.match(r"tp\.[^.]+\.church_months", r.key)
    }

    def comes_along(key: str) -> bool:
        found = catalogue.match(key)
        if found is None or found.entry.topic in gone.topics:
            return False
        named = [ref for name, ref in found.groups.items() if name != "n"]
        if not named:
            return person is None  # what a couple shares cannot be split by itself
        if named[0] in moved and re.search(r"\.(church_member|state|church_denomination)$", key):
            return False
        return all(ref in refs for ref in named)

    lasting: Values = {}
    for key, (_, value) in read.answers.items():
        found = catalogue.match(key)
        if found is None or not found.entry.lasting or not comes_along(key):
            continue
        try:
            lasting[key] = found.entry.check_value(value)
        except ValueError:
            continue  # an option that this year does not have is asked again
    remembered = {k: v for k, v in _reminders(read, year, catalogue).items() if comes_along(k)}
    # Lists that point to another one first: they lose the entry whose other end goes.
    pointing = {str(entry.repeat) for entry in catalogue.entries if entry.refers_to}
    ending = sorted(
        gone.items, key=lambda item: (item[0].rsplit(".", 1)[1] not in pointing, item[0], -item[1])
    )
    left = remembered | lasting
    for count_key, number in ending:
        if count_key in left:
            left = without_item(left, catalogue, count_key, number)
    for key, value in left.items():
        if _lasts(catalogue, key):
            write_fact(session, row.id, key, json.dumps(value), "previous_year", tombstone=False)

    counts = {str(entry.repeat) for entry in catalogue.entries if entry.repeat}
    carried, complete = _carried(session, source, staying) if year == source.year + 1 else ([], True)
    risky = any(e.source_kind not in (None, "employment", "pension") for e in kept) or any(
        _LOSS_TOPICS & set(chosen) for chosen in interview["topics"].values()
    )
    row.previous = json.dumps(
        {
            "year": source.year,
            "values": {
                key: value
                for key, value in left.items()
                if not _lasts(catalogue, key) and key.rsplit(".", 1)[1] not in counts
            },
            "carryforwards": carried,
            # Said only where a loss can matter.
            "complete": complete or not risky,
        }
    )
    return row
