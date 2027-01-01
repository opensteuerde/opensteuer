"""The guided flow for callers without the web app: which steps a case has, in which order, and
which are open.

A counterpart of `planSteps`, `isOpen` and `groupChanges` in web/src/plan.ts and web/src/save.ts and of
`fitting` in web/src/savings/advice.ts, without what only a screen needs. A change there belongs here as well:
web/src/plan.python.test.ts walks through invented cases and compares both (docs/app/e9-assistants.md).
Nothing here reads the database or stores anything.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from opensteuer_app.advice import Advice, load_advice
from opensteuer_app.assist.case import _asks_source
from opensteuer_app.catalogue import Catalogue, Condition, Entry, Match, Topic, _fill
from opensteuer_app.takeover import _topic_of

__all__ = [
    "HOUSEHOLD",
    "TRAVEL",
    "Case",
    "Fields",
    "Group",
    "ItemList",
    "NewSource",
    "Question",
    "fitting_advice",
    "free_id",
    "group_changes",
    "is_open",
    "is_required",
    "missing_in",
    "need",
    "plan_steps",
    "source_facts",
    "unsupported_topics",
]

HOUSEHOLD = "hh"
LEFT_OVER = "f:rest"
Values = Mapping[str, bool | str]

# Groups that are asked per person; the others once for the household.
_PERSONAL = ("about", "job", "health", "provision", "money", "capital", "rental", "farm", "business")
_GROUPS = (
    "job", "family", "home", "health", "provision", "money", "capital", "rental", "farm", "business",
    "special", "abroad",
)  # fmt: skip
_RETIREMENT_AGE = 66
_MAX_ITEMS = 30
_WITH_PROFIT = ("business", "self_employed", "agriculture")
_KINDS = {"taxpayer": "Person", "child": "Kind"}
_SOURCE_KINDS = {
    "employment": "Arbeitgeber",
    "business": "Betrieb",
    "self_employed": "Selbstständigkeit",
    "pension": "Rente",
    "rental": "Vermietung",
    "agriculture": "Hof",
}
# Screens that ask about both persons of a joint return at once.
_TOGETHER = ("single_parent", "church_share")
# What only an employer pays, and the car, which a business enters with its other costs.
_FROM_EMPLOYER = re.compile(
    r"travel_car_km|travel_(full|part)_\w+|travel_reimbursement|trip_abroad_\{?\w+\}?_(full|part)_\w+"
    r"|dhh_employer_meals|dhh_reimbursement"
)
# Printed on the wage certificate: read from there, they do not say that anybody was asked.
_PRINTED = re.compile(r"\.commuting_(tax_free|flat_taxed)_reimbursement$")
# With a list of trips the yearly questions all belong to its step, which answers them.
TRAVEL = re.compile(r"travel_|trip_abroad_")
_TRIPS_SCREEN = "travel"


class Case:
    """One case as the API shows it: `assessment` and the values in effect. Never changed once planned."""

    def __init__(
        self, catalogue: Catalogue, assessment: Mapping[str, Any], values: Values, missing: Iterable[str] = ()
    ) -> None:
        self.catalogue = catalogue
        self.assessment = assessment
        self.values = values
        # What the calculation still asks for.
        self.missing = tuple(dict.fromkeys(missing))
        self.topics = {topic.id: topic for topic in catalogue.topics}
        self._chosen: dict[tuple[str, str], bool] = {}
        self._found: dict[str, Match | None] = {}
        self._topic_of: dict[tuple[str, str | None], Topic | None] = {}

    @property
    def entities(self) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = self.assessment["entities"]
        return found

    @property
    def interview(self) -> dict[str, Any]:
        found: dict[str, Any] = self.assessment["interview"]
        return found

    @property
    def joint(self) -> bool:
        return bool(self.assessment["filing"] == "joint")

    @property
    def taxpayers(self) -> list[str]:
        return [e["id"] for e in self.entities if e["kind"] == "taxpayer"]

    @property
    def children(self) -> int:
        return max(sum(e["kind"] == "child" for e in self.entities), self.interview.get("children") or 0)

    @property
    def taken_over(self) -> bool:
        return "from_year" in self.interview

    def seen(self, step: str) -> bool:
        return step in (self.interview.get("seen") or ())

    def given(self, owner: str) -> dict[str, bool]:
        """The tiles this owner has answered."""
        found: dict[str, bool] = (self.interview.get("topics") or {}).get(owner) or {}
        return found

    def with_(self, **changes: Any) -> Case:
        return Case(self.catalogue, {**self.assessment, **changes}, self.values, self.missing)

    def match(self, key: str) -> Match | None:
        if key not in self._found:
            self._found[key] = self.catalogue.match(key)
        return self._found[key]

    def entity(self, ref: str | None) -> dict[str, Any] | None:
        return next((e for e in self.entities if e["id"] == ref), None)

    def topic_of(self, entry: Entry, source: Mapping[str, Any] | None) -> Topic | None:
        kind = source["source_kind"] if source else None
        if (entry.key, kind) not in self._topic_of:
            self._topic_of[entry.key, kind] = _topic_of(self.catalogue, entry, kind)
        return self._topic_of[entry.key, kind]

    # -- tiles ---------------------------------------------------------------------------------------------

    def keys_of_topic(self, topic: Topic, owner: str) -> list[str]:
        """Stored answers that belong to a topic for one owner."""
        return [key for key in self.values if self._belongs(key, topic, owner)]

    def _belongs(self, key: str, topic: Topic, owner: str) -> bool:
        found = self.match(key)
        # An empty line of a certificate chooses no tile.
        if found is None or (_PRINTED.search(key) and _number(self.values[key]) == 0):
            return False
        source = self.entity(found.groups.get("source"))
        if self.topic_of(found.entry, source) is not topic:
            return False
        if topic.entity == "household":
            return True
        if "source" in found.groups:
            who = (source or {}).get("taxpayer_id") or HOUSEHOLD
        else:
            who = found.groups.get("taxpayer", HOUSEHOLD)
        return who in (owner, HOUSEHOLD)

    def sources_of_topic(self, topic: Topic, owner: str) -> list[str]:
        kinds = ("business", "self_employed") if topic.source == "business" else (topic.source,)
        return [
            e["id"]
            for e in self.entities
            if topic.source
            and e["kind"] == "source"
            and e["taxpayer_id"] == owner
            and e["source_kind"] in kinds
        ]

    def is_chosen(self, topic: Topic, owner: str) -> bool:
        """Chosen on the tile, or selected by a stored answer or source (imported and older cases)."""
        key = HOUSEHOLD if topic.entity == "household" else owner
        if (topic.id, key) not in self._chosen:
            self._chosen[topic.id, key] = (
                self.given(key).get(topic.id) is True
                or bool(self.sources_of_topic(topic, key))
                or bool(self.keys_of_topic(topic, key))
                or any(
                    topic.id in other.implies and other is not topic and self.is_chosen(other, key)
                    for other in self.catalogue.topics
                )
            )
        return self._chosen[topic.id, key]

    def topics_of(self, group: str, owner: str) -> list[Topic]:
        """The tiles of a group for this case and person."""

        def fits(requires: str) -> bool:
            if requires == "child":
                return self.children > 0
            if requires == "church":
                return bool(self.church_members())
            facts = {"cash_accounting": "cash_accounting", "average_rate": "farm_average_rate"}
            if fact := facts.get(requires):
                sources = [e["id"] for e in self.entities if e["taxpayer_id"] == owner]
                return any(self.values.get(f"src.{ref}.{fact}") is True for ref in sources)
            owners = [HOUSEHOLD, *(self.taxpayers if owner == HOUSEHOLD else [owner])]
            return requires in self.topics and any(self.is_chosen(self.topics[requires], o) for o in owners)

        return [
            t for t in self.catalogue.topics if t.group == group and (t.requires is None or fits(t.requires))
        ]

    def church_members(self, member: bool = True) -> list[str]:
        return [ref for ref in self.taxpayers if self.values.get(f"tp.{ref}.church_member") is member]

    # -- names ---------------------------------------------------------------------------------------------

    def label(self, ref: str) -> str:
        entity = self.entity(ref)
        if entity is None:
            return ""
        if entity["label"]:
            return str(entity["label"])
        same = [e["id"] for e in self.entities if e["kind"] == entity["kind"]]
        word = _KINDS.get(entity["kind"]) or _SOURCE_KINDS[entity["source_kind"] or "employment"]
        return f"{word} {same.index(ref) + 1}" if len(same) > 1 else word


def _number(value: bool | str | None) -> Decimal:
    if value is None or value == "":
        return Decimal(0)
    try:
        return Decimal(int(value) if isinstance(value, bool) else value)
    except InvalidOperation:
        return Decimal(0)


def _count(value: bool | str | None) -> int:
    return min(int(_number(value)), _MAX_ITEMS)


@dataclass(frozen=True)
class Question:
    """A question of the catalogue about one person, employer, child or entry of a list."""

    key: str
    entry: Entry
    ids: Mapping[str, str]
    # Set when the wording has to name somebody.
    name: str | None = None
    # With two parents the label says whose answer this is.
    prefix: str = ""
    business: bool = False
    # The calculation needs it for this case although the catalogue calls it optional.
    demanded: bool = False

    @property
    def last(self) -> str:
        return self.key.rpartition(".")[2]

    def texts(self, catalogue: Catalogue) -> dict[str, str | None]:
        text = catalogue.texts[self.entry.key]
        asked = self.prefix + text.question
        if self.name is not None and text.question_named:
            asked = text.question_named.replace("{name}", self.name)
        words = {
            "label": self.prefix + text.label,
            "question": asked,
            "hint": text.hint,
            "help": (self.business and text.help_business) or text.help,
        }
        return {name: _fill(value, dict(self.ids)) if value else None for name, value in words.items()}


@dataclass(frozen=True)
class Group:
    """The tiles of an area for one person or the household."""

    id: str
    group: str
    owner: str
    title: str
    topics: tuple[Topic, ...]
    kind: Literal["group"] = "group"


@dataclass(frozen=True)
class ItemList:
    """A list that grows by raising its number of entries. `open`: nobody has said whether there are any."""

    key: str
    question: Question
    count: int
    open: bool


@dataclass(frozen=True)
class NewSource:
    """An employer, pension, business or property that was chosen and does not exist yet."""

    id: str
    owner: str
    kind: str


@dataclass(frozen=True)
class Fields:
    id: str
    group: str
    owner: str
    title: str
    about: str | None
    unit: str
    questions: tuple[Question, ...]
    lists: tuple[ItemList, ...] = ()
    new_child: str | None = None
    new_source: NewSource | None = None
    kind: Literal["fields"] = "fields"


Step = Group | Fields


# -- conditions, as in web/src/conditions.ts ------------------------------------------------------------


def _sibling(key: str, name: str) -> str:
    return key[: key.rfind(".") + 1] + name


def holds(key: str, repeated: bool, rule: Condition, values: Values) -> bool:
    if rule.either is not None and holds(key, repeated, rule.either, values):
        return True
    if rule.also is not None and not holds(key, repeated, rule.also, values):
        return False
    item = re.match(r".*\.\w*?_\d+_", key) if repeated and not rule.outer else None
    value = values.get(item[0] + rule.when if item else _sibling(key, rule.when))
    present = value is not None and value != ""
    if rule.equals is not None:
        return value == rule.equals
    if rule.differs is not None:
        return present and value != rule.differs
    if rule.above is not None:
        return present and _number(value) > Decimal(rule.above)
    if rule.before or rule.since:  # ISO dates sort like text
        return (
            present
            and (not rule.before or str(value) < rule.before)
            and (not rule.since or str(value) >= rule.since)
        )
    return rule.present is not None and present is rule.present


def need(question: Question, values: Values) -> Literal["required", "optional", "hidden"]:
    rule = question.entry.required
    if question.demanded or rule is True:
        return "required"
    if rule is False:
        return "optional"
    if not holds(question.key, question.entry.repeat is not None, rule, values):
        return "hidden"
    return "optional" if rule.optional else "required"


def is_required(question: Question, values: Values) -> bool:
    """Whether the result needs an answer: required, with no default the engine could honestly use."""
    if question.entry.ask == "always":
        return True
    if need(question, values) != "required":
        return False
    return question.demanded or question.entry.default is None


# -- every question of the case -------------------------------------------------------------------------


@dataclass
class _Instance:
    question: Question
    owner: str
    unit: str
    n: int = 0
    screen: str = ""


def free_id(prefix: str, known: Iterable[Mapping[str, Any]]) -> str:
    used = {e["id"] for e in known}
    return next(f"{prefix}{n}" for n in range(1, len(used) + 2) if f"{prefix}{n}" not in used)


def _entity(ref: str, kind: str, owner: str | None = None, source_kind: str | None = None) -> dict[str, Any]:
    return {"id": ref, "kind": kind, "label": None, "taxpayer_id": owner, "source_kind": source_kind}


def _stand_ins(case: Case) -> list[NewSource]:
    """Every chosen source tile without a source yet, so that its questions are planned before it exists."""
    known, found = list(case.entities), []
    for person in case.taxpayers:
        for topic in case.catalogue.topics:
            if topic.source and not case.sources_of_topic(topic, person) and case.is_chosen(topic, person):
                new = NewSource(free_id("s", known), person, topic.source)
                known.append(_entity(new.id, "source", person, topic.source))
                found.append(new)
    return found


def _new_children(case: Case) -> list[str]:
    known, found = list(case.entities), []
    for _ in range(sum(e["kind"] == "child" for e in case.entities), case.children):
        found.append(free_id("k", known))
        known.append(_entity(found[-1], "child"))
    return found


def _is_asked(case: Case, entry: Entry, source: Mapping[str, Any]) -> bool:
    """Whether this source is asked at all: a business has no employer."""
    name = entry.key.rpartition(".")[2]
    if source["source_kind"] not in _WITH_PROFIT or not _FROM_EMPLOYER.fullmatch(name):
        return True

    def plain(text: str) -> str:
        return re.sub(r"_(\d+|\{n\})_", "_", text, count=1)

    # An amount from before is still shown, so that it can be taken back.
    return any(
        key.startswith(f"src.{source['id']}.")
        and plain(key.rpartition(".")[2]) == plain(name)
        and value is not False
        and _number(value) != 0
        for key, value in case.values.items()
    )


def _instances(case: Case, new_children: list[str]) -> Iterator[_Instance]:
    """Every concrete question, before topics and conditions are applied. `case` holds the new children."""
    children = [e["id"] for e in case.entities if e["kind"] == "child"]
    links = [(link["child_id"], link["taxpayer_id"]) for link in case.assessment["child_links"]]
    links += [(child, person) for child in new_children for person in case.taxpayers]
    sources = [e for e in case.entities if e["kind"] == "source"]

    def each(
        entry: Entry, ids: dict[str, str], owner: str, unit: str, name: str | None = None, **more: Any
    ) -> Iterator[_Instance]:
        key = _fill(entry.key, ids)
        if entry.repeat is None:
            yield _Instance(Question(key, entry, ids, name, **more), owner, unit, 0, entry.screen)
            return
        for n in range(1, _count(case.values.get(_sibling(key, entry.repeat))) + 1):
            at = {**ids, "n": str(n)}
            yield _Instance(
                Question(_fill(entry.key, at), entry, at, name, **more), owner, unit, n, entry.screen
            )

    for entry in case.catalogue.entries:
        if entry.entity == "taxpayer":
            for person in case.taxpayers:
                name, ids = case.label(person) if case.joint else None, {"taxpayer": person}
                if case.joint and entry.screen in _TOGETHER:
                    yield from each(entry, ids, person, HOUSEHOLD, name, prefix=f"{name}: ")
                else:
                    yield from each(entry, ids, person, person, name)
        elif entry.entity == "source":
            for source in sources:
                kind = source["source_kind"]
                if _asks_source(entry, kind) and _is_asked(case, entry, source):
                    owner = source["taxpayer_id"] or HOUSEHOLD
                    business = kind in _WITH_PROFIT
                    yield from each(entry, {"source": source["id"]}, owner, source["id"], business=business)
        elif entry.entity == "child":
            for child in children:
                yield from each(entry, {"child": child}, HOUSEHOLD, child, case.label(child))
        elif entry.entity == "link":
            for child, person in links:
                prefix = f"{case.label(person)}: " if case.joint else ""
                yield from each(entry, {"child": child, "taxpayer": person}, HOUSEHOLD, child, prefix=prefix)
        else:
            yield from each(entry, {}, HOUSEHOLD, HOUSEHOLD)


def _support_asks(case: Case, what: str) -> bool:
    """Which questions about the own net income the supported persons call for (§ 33a EStG)."""
    count = int(_number(case.values.get("hh.support_persons")))
    persons = [case.values.get(f"hh.support_{n}_relation") for n in range(1, count + 1)]
    limited, shared = "other" in persons, "household" in persons
    if what == "support_net_profit":
        return (limited or shared) and any(e["source_kind"] in _WITH_PROFIT for e in case.entities)
    if what == "support_limit_alone":
        return limited and case.assessment["filing"] == "single" and "spouse" not in persons
    if what == "support_limit_children":
        return limited and case.children > 0
    return shared if what == "support_household" else limited or shared


def _applies(case: Case, item: _Instance, owner: str) -> bool:
    """`only_with` of the catalogue entry."""
    rule = item.question.entry.only_with
    if rule is None:
        return True
    if rule == "child":
        return case.children > 0
    if rule == "second_job":
        jobs = [e for e in case.entities if e["source_kind"] == "employment" and e["taxpayer_id"] == owner]
        return len(jobs) > 1
    if rule == "church":
        return case.values.get(f"tp.{owner}.church_member") is True
    if rule == "one_church_member":
        members = case.church_members()
        one = case.joint and len(members) == 1 and len(case.church_members(False)) == 1
        return one and (item.question.entry.entity != "taxpayer" or item.owner == members[0])
    if rule == "retirement_age":
        born = str(case.values.get(f"tp.{owner}.birth_date", case.assessment["year"]))[:4]
        return bool(case.assessment["year"] - int(born) >= _RETIREMENT_AGE)
    if rule == "not_joint":
        return not case.joint
    return _support_asks(case, rule)


# -- the steps ------------------------------------------------------------------------------------------


@dataclass
class _Bucket:
    group: str
    screen: str
    owner: str
    unit: str
    n: int
    questions: list[Question] = field(default_factory=list)


def plan_steps(stored: Case) -> list[Step]:
    """All steps in the order they are walked, without the summary and the look at what was taken over."""
    added = _stand_ins(stored)
    if not stored.taxpayers:
        return []
    new_children = _new_children(stored)
    sources = [_entity(new.id, "source", new.owner, new.kind) for new in added]
    case = stored.with_(entities=[*stored.entities, *sources])
    named = case.with_(entities=[*case.entities, *(_entity(ref, "child") for ref in new_children)])
    fields = _field_steps(case, named, new_children)
    for new in added:
        at = next((i for i, step in enumerate(fields) if step.unit == new.id), None)
        if at is not None:
            fields[at] = replace(fields[at], new_source=new)

    def chapter(group: str, owner: str) -> list[Step]:
        tiles = case.topics_of(group, owner) if group in _GROUPS else []
        steps: list[Step] = []
        if tiles:
            text = case.catalogue.groups[group]
            name = case.label(owner) if case.joint and group in _PERSONAL else None
            steps.append(Group(f"g:{group}:{owner}", group, owner, _heading(text, name), tuple(tiles)))
        return steps + [step for step in fields if step.group == group and step.owner == owner]

    steps: list[Step] = []
    if case.joint:
        # One person is finished before the other.
        for person in case.taxpayers:
            for group in ("about", *(g for g in _GROUPS if g in _PERSONAL)):
                steps += chapter(group, person)
        for group in ("children", *(g for g in _GROUPS if g not in _PERSONAL)):
            steps += chapter(group, HOUSEHOLD)
    else:
        me = case.taxpayers[0]
        steps += chapter("about", me) + chapter("children", HOUSEHOLD)
        for group in _GROUPS:
            steps += chapter(group, me if group in _PERSONAL else HOUSEHOLD)
    needed = {key for key in case.missing if key not in case.values}
    steps = [
        replace(
            step, questions=tuple(replace(q, demanded=True) if q.key in needed else q for q in step.questions)
        )
        if isinstance(step, Fields)
        else step
        for step in steps
    ]
    return steps + _left_over(case, steps)


def _heading(text: Any, name: str | None) -> str:
    if name is not None and text.title_named:
        return str(text.title_named).replace("{name}", name)
    return str(text.title)


def _field_steps(case: Case, named: Case, new_children: list[str]) -> list[Fields]:
    """`named` holds the children that do not exist yet as well; the rest sees the case without them."""
    catalogue, values = case.catalogue, case.values
    screens = {screen.id: (screen.group, order) for order, screen in enumerate(catalogue.screens)}
    repeats = {entry.repeat for entry in catalogue.entries if entry.repeat}
    first_screen = {}
    repeat_of: dict[str, str] = {}
    for entry in catalogue.entries:
        if entry.repeat:
            first_screen.setdefault(entry.repeat, entry.screen)
            repeat_of.setdefault(entry.screen, entry.repeat)
    # What the tiles say counts before the engine has it, so that conditions on it hold from the start.
    known: dict[str, bool | str] = dict(values)
    buckets: dict[str, _Bucket] = {}
    for item in _instances(named, new_children):
        question = item.question
        if (case.assessment.get("trips") or {}).get(item.unit) == "trips" and TRAVEL.match(question.last):
            item.n, item.screen = 0, _TRIPS_SCREEN
        group, owner = screens[item.screen][0], item.owner
        source = case.entity(item.unit) if question.entry.entity == "source" else None
        topic = case.topic_of(question.entry, source)
        if topic is not None:
            if topic.reuses:
                group = topic.group
            chooser = _chooser(case, topic, owner)
            if chooser is None:
                continue
            if group in _PERSONAL:
                owner = chooser
            # With several employers or properties one tile cannot answer for each, so the question is asked.
            several = source is not None and (
                sum(
                    e["source_kind"] == source["source_kind"]
                    and (topic.entity == "household" or e["taxpayer_id"] == owner)
                    for e in case.entities
                )
                > 1
            )
            if question.last in topic.confirms and not several:
                known[question.key] = True
                continue
        if not _applies(case, item, owner):
            continue
        chapter = HOUSEHOLD
        if group in _PERSONAL:
            chapter = case.taxpayers[0] if owner == HOUSEHOLD else owner
        unit = item.unit
        # A question about the person or household on an employer's screen is asked with the last employer.
        if question.entry.entity in ("taxpayer", "household") and group == "job":
            jobs = [
                e["id"]
                for e in case.entities
                if e["source_kind"] == "employment" and e["taxpayer_id"] == owner
            ]
            unit = jobs[-1] if jobs else unit
        name = f"f:{item.screen}:{unit}" + (f":{item.n}" if item.n else "")
        bucket = buckets.setdefault(name, _Bucket(group, item.screen, chapter, unit, item.n))
        bucket.questions.append(question)

    demanded = {key for key in case.missing if key not in values}

    def visible(question: Question) -> bool:
        return question.key in demanded or need(question, known) != "hidden"

    order = {e["id"]: at for at, e in enumerate(case.entities)}
    steps: list[tuple[int, int, Fields]] = []
    for name, bucket in buckets.items():
        if not any(visible(q) for q in bucket.questions):
            continue
        questions, lists = [], []
        for q in bucket.questions:
            if q.last not in repeats or q.entry.typed_count:
                questions.append(q)
            elif visible(q):
                lacking = q.key not in values and (q.key in demanded or is_required(q, known))
                lists.append(ItemList(q.key, q, _count(values.get(q.key)), lacking))
        entity = named.entity(bucket.unit) if bucket.unit != HOUSEHOLD else None
        about = []
        if entity is not None and entity["kind"] != "taxpayer":
            about.append(named.label(bucket.unit))
        repeat = repeat_of.get(bucket.screen)
        if repeat and bucket.n and _count(values.get(_sibling(bucket.questions[0].key, repeat))) > 1:
            about.append(f"Eintrag {bucket.n}")
        steps.append(
            (
                order.get(bucket.unit, 99),
                # All steps of one entry follow each other before the next entry starts.
                _place(screens, first_screen, repeat, bucket),
                Fields(
                    name,
                    bucket.group,
                    bucket.owner,
                    _heading(
                        catalogue.screen_texts[bucket.screen],
                        case.label(bucket.owner) if case.joint and bucket.owner in case.taxpayers else None,
                    ),
                    ", ".join(about) or None,
                    bucket.unit,
                    tuple(questions),
                    tuple(lists),
                    bucket.unit if bucket.unit in new_children and bucket.screen == "child" else None,
                ),
            )
        )
    return [step for _, _, step in sorted(steps, key=lambda item: item[:2])]


def _place(
    screens: Mapping[str, tuple[str, int]],
    first_screen: Mapping[str, str],
    repeat: str | None,
    bucket: _Bucket,
) -> int:
    own = screens[bucket.screen][1]
    first = screens[first_screen[repeat]][1] if repeat else own
    return first * 10_000 + bucket.n * 100 + own - first


def _chooser(case: Case, topic: Topic, owner: str) -> str | None:
    """Who has chosen the tile, None if nobody has."""
    if topic.entity == "household":
        return owner if case.is_chosen(topic, HOUSEHOLD) else None
    owners = case.taxpayers if owner == HOUSEHOLD else [owner]
    return next((o for o in owners if case.is_chosen(topic, o)), None)


def _left_over(case: Case, steps: list[Step]) -> list[Step]:
    """Safety net: what the engine still misses and no step asks, asked once all tiles are answered."""
    if any(isinstance(step, Group) and not is_answered(case, step) for step in steps):
        return []
    covered = set()
    for step in steps:
        if isinstance(step, Fields):
            covered |= {q.key for q in step.questions} | {entries.key for entries in step.lists}
    questions = []
    for key in case.missing:
        found = case.match(key)
        if found is None or key in covered or key in case.values:
            continue
        ids = found.groups
        about = ids.get("child") or ids.get("source") or ids.get("taxpayer")
        name = case.label(about) if about and case.joint else None
        questions.append(Question(key, found.entry, ids, name or None))
    if not questions:
        return []
    title = "Das fehlt noch für die Berechnung"
    return [Fields(LEFT_OVER, "special", HOUSEHOLD, title, None, HOUSEHOLD, tuple(questions))]


# -- what is still to do --------------------------------------------------------------------------------


def is_answered(case: Case, step: Group) -> bool:
    return all(topic.id in case.given(step.owner) for topic in step.topics)


def missing_in(case: Case, step: Step) -> list[Question]:
    if isinstance(step, Group):
        return []
    return [q for q in step.questions if q.key not in case.values and is_required(q, case.values)]


def is_open(case: Case, step: Step) -> bool:
    """An unanswered tile, a missing required answer, or a step nobody has looked at."""
    if isinstance(step, Group):
        return not is_answered(case, step)
    if missing_in(case, step) or any(entries.open for entries in step.lists):
        return True
    if step.new_child or step.new_source:
        return True
    if case.seen(step.id):
        return False
    answered = any(q.key in case.values and not _PRINTED.search(q.key) for q in step.questions)
    if case.taken_over:
        # What came along does not answer for the new year: what may differ from year to year is still asked.
        return any((not q.entry.lasting or not answered) and _asks_again(case, q) for q in step.questions)
    return not answered and not any(entries.count for entries in step.lists)


def _asks_again(case: Case, question: Question) -> bool:
    if question.key in case.values or need(question, case.values) == "hidden":
        return False
    previous = case.assessment.get("previous") or {}
    return not question.entry.rare or question.key in previous.get("values", {})


def unsupported_topics(case: Case) -> list[Topic]:
    """Chosen tiles without a rule; any of them makes the result unusable."""
    owners = [HOUSEHOLD, *case.taxpayers]
    return [
        t for t in case.catalogue.topics if t.unsupported and any(case.given(o).get(t.id) for o in owners)
    ]


# -- what a step stores, as in web/src/save.ts ----------------------------------------------------------


def _confirmed(case: Case, topic: Topic, entity: str) -> list[Entry]:
    """The questions a tile answers with yes by being chosen."""
    return [
        entry
        for entry in case.catalogue.entries
        if entry.entity == entity
        and entry.topic == (topic.reuses or topic.id)
        and entry.key.rpartition(".")[2] in topic.confirms
    ]


def group_changes(case: Case, step: Group, chosen: Iterable[str]) -> dict[str, Any]:
    """`facts`, `remove` and `interview` after the tiles of `step` were answered; None takes an answer away.

    A `step` with some of the tiles leaves the others as they are, and the page is not confirmed."""
    chosen = set(chosen)
    gone = [topic for topic in step.topics if topic.id not in chosen]
    # Without the tile that opens them, the tiles behind it are no longer chosen either.
    behind = [
        topic
        for topic in case.catalogue.topics
        if any(topic.requires == other.id and topic.entity == other.entity for other in gone)
    ]
    dropped = [*gone, *behind]
    remove = [ref for topic in dropped for ref in case.sources_of_topic(topic, step.owner)]
    facts: dict[str, bool | None] = {
        key: None
        for topic in dropped
        for key in case.keys_of_topic(topic, step.owner)
        if key.split(".")[1] not in remove  # the answers about a source go with it
    }
    for topic in step.topics:
        if topic.id not in chosen:
            continue
        for entry in _confirmed(case, topic, "household"):
            facts[entry.key] = True
        for entry in _confirmed(case, topic, "taxpayer"):
            facts[entry.key.replace("{taxpayer}", step.owner)] = True
        for entry in _confirmed(case, topic, "source"):
            # The employer or property may exist already; with several, each of them is asked instead.
            sources = [
                e["id"]
                for e in case.entities
                if e["kind"] == "source"
                and (topic.entity == "household" or e["taxpayer_id"] == step.owner)
                and _asks_source(entry, e["source_kind"])
                and case.topic_of(entry, e) is topic
            ]
            if len(sources) == 1:
                facts[entry.key.replace("{source}", sources[0])] = True
    before = case.given(step.owner)
    choices = {topic.id: topic.id in chosen for topic in step.topics}
    choices |= {topic.id: False for topic in behind if before.get(topic.id)}
    interview = {**case.interview}
    interview["topics"] = {**(interview.get("topics") or {}), step.owner: {**before, **choices}}
    offered = {topic.id for topic in case.topics_of(step.group, step.owner)}
    if offered <= interview["topics"][step.owner].keys():
        interview["seen"] = list(dict.fromkeys([*(interview.get("seen") or ()), step.id]))
    changed = {
        key: value
        for key, value in facts.items()
        if (key in case.values if value is None else case.values.get(key) is not value)
    }
    return {"facts": changed, "remove": remove, "interview": interview}


def source_facts(case: Case, new: NewSource) -> dict[str, bool]:
    """What the chosen tiles already answer about the first employer, pension, business or property."""
    others = [e for e in case.entities if e["source_kind"] == new.kind]
    created = _entity(new.id, "source", new.owner, new.kind)
    facts = {}
    for topic in case.catalogue.topics:
        shared = topic.entity == "household"
        if case.given(HOUSEHOLD if shared else new.owner).get(topic.id) is not True:
            continue
        if any(shared or e["taxpayer_id"] == new.owner for e in others):
            continue
        for entry in _confirmed(case, topic, "source"):
            if _asks_source(entry, new.kind) and case.topic_of(entry, created) is topic:
                facts[entry.key.replace("{source}", new.id)] = True
    return facts


# -- saving tips, as in web/src/savings/advice.ts -------------------------------------------------------

_PREFIX = {"taxpayer": "tp", "source": "src", "child": "child"}


def _advice_fits(case: Case, advice: Advice, owner: str) -> bool:
    owners = case.taxpayers if owner == HOUSEHOLD else [owner]

    def chosen(name: str) -> bool:
        return name in case.topics and any(case.is_chosen(case.topics[name], o) for o in owners)

    if advice.filing and case.assessment["filing"] not in advice.filing:
        return False
    if advice.with_ and not any(map(chosen, advice.with_)):
        return False
    if any(map(chosen, advice.without)):
        return False
    for rule in advice.when:
        if rule.of == "household":
            if not holds(f"{HOUSEHOLD}.{rule.when}", False, rule, case.values):
                return False
            continue
        about = [
            e["id"]
            for e in case.entities
            if e["kind"] == rule.of
            and (
                owner == HOUSEHOLD
                or rule.of == "child"
                or (e["id"] if rule.of == "taxpayer" else e["taxpayer_id"]) == owner
            )
        ]
        if not any(holds(f"{_PREFIX[rule.of]}.{ref}.{rule.when}", False, rule, case.values) for ref in about):
            return False
    return True


def _advice_target(case: Case, steps: list[Step], advice: Advice, topic: Topic, owner: str) -> str | None:
    """The tile of the topic, if it can still be chosen; else its question, if that is still open."""
    if not case.is_chosen(topic, owner):
        offered = any(
            isinstance(step, Group)
            and (topic.entity == "household" or step.owner in (owner, HOUSEHOLD))
            and topic in step.topics
            for step in steps
        )
        return topic.id if offered else None

    def still_open(key: str) -> bool:
        found = case.match(key)
        if found is None or found.entry.key != advice.question or key in case.values:
            return False
        source = case.entity(found.groups.get("source")) or {}
        about = source.get("taxpayer_id") or found.groups.get("taxpayer") or owner
        return owner in (HOUSEHOLD, about)

    for step in steps:
        if isinstance(step, Group):
            continue
        for question in step.questions:
            if still_open(question.key) and need(question, case.values) != "hidden":
                return question.key
        for entries in step.lists:
            if still_open(entries.key):
                return entries.key
    return None


def fitting_advice(case: Case, steps: list[Step]) -> list[tuple[Advice, str, str | None]]:
    """The tips that fit the case with the person each is about ("hh" for the household) and the tile or
    question it leads to, None for the time after this return. What usually brings most comes first."""
    rank = {"high": 0, "medium": 1, "low": 2}
    found = []
    entries = [advice for advice, _ in load_advice(case.assessment["year"]).values()]
    for advice in sorted(entries, key=lambda advice: rank[advice.worth]):
        topic = case.topics.get(advice.topic or "")
        if advice.kind == "now" and topic is None:
            continue
        for owner in case.taxpayers if topic is not None and topic.entity == "taxpayer" else [HOUSEHOLD]:
            if not _advice_fits(case, advice, owner):
                continue
            to = _advice_target(case, steps, advice, topic, owner) if topic is not None else None
            if topic is None or to is not None:
                found.append((advice, owner, to))
    return found
