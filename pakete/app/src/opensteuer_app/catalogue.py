"""Question catalogue: every fact key the engine reads, how it is typed, and the German interview texts.

`catalogue/base.yaml` holds the structure, `catalogue/de/base.yaml` the texts (question, help,
where to find the value, form label) and the node texts of the "Why?" page; `<year>.yaml` beside each
of them only says what differs in that year (docs/app/e3i-years.md). The guided flow is described here
as well: topics (the tiles that decide what is asked), screens (entries asked on one step) and tips
(factual hints; their amounts come from the rule files).
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import cache
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, model_validator
from steuerkern.geld import Euro
from steuerkern.nodes._country import NOT_LISTED
from steuerkern.regeln import regelverzeichnis
from steuerkern.yaml_loader import load_file

from opensteuer_app.rule_data import current, per_data_set

__all__ = ["Catalogue", "Entry", "available_years", "load_catalogue"]

# The line numbers in the `form` texts of de/base.yaml are those of the forms of this year.
_FORM_LINES_YEAR = 2025
_FORM_LINES = re.compile(r",? Zeilen? \d+[a-z]?(?:(?:, | bis | und )\d+[a-z]?)*")
_ID = r"[a-z0-9][a-z0-9-]{0,39}"
_PLACEHOLDERS = {"source": _ID, "taxpayer": _ID, "child": _ID, "n": r"[1-9][0-9]*"}
_TIP_LIMIT = 140
_PARAM = re.compile(r"\{param:([a-z0-9-]+)\.([a-z0-9_]+)(?:\.([a-z0-9_]+))?\}")
_PREFIX_ENTITY = {"tp": "taxpayer", "src": "source", "child": "child", "link": "link", "hh": "household"}


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Condition(_Model):
    """Asked only if another key of the same entity has this value (`equals`), another one (`differs`), any
    (`present`), a higher amount (`above`), or a date before or from a day on (`before`, `since`, ISO). `also`
    names a second condition that has to hold as well, `either` one that is enough instead, and `optional`
    shows the question without demanding an answer. In a repeated entry `when` means the same item, with
    `outer` the entity around the items."""

    when: str
    equals: bool | str | None = None
    differs: bool | str | None = None
    present: bool | None = None
    above: str | None = None
    before: str | None = None
    since: str | None = None
    outer: bool = False
    also: Condition | None = None
    either: Condition | None = None
    optional: bool = False


@cache
def _pattern(key: str) -> re.Pattern[str]:
    parts: list[str] = []
    position = 0
    for found in re.finditer(r"\{(\w+)\}", key):
        parts.append(re.escape(key[position : found.start()]))
        parts.append(f"(?P<{found.group(1)}>{_PLACEHOLDERS[found.group(1)]})")
        position = found.end()
    parts.append(re.escape(key[position:]))
    return re.compile("^" + "".join(parts) + "$")


class Ending(_Model):
    """`unless`: values of other answers of the same item with which it goes on all the same."""

    unless: dict[str, str] = {}


class Entry(_Model):
    key: str
    # `days`: days of the year, stored as ISO dates in order joined by commas, or as "none".
    # `checks`: a check list; stored as the ticked options joined by commas, or as "none", its last option.
    type: Literal["amount", "number", "yes_no", "text", "date", "days", "choice", "checks"]
    section: str
    entity: Literal["taxpayer", "child", "source", "link", "household"]
    required: bool | Condition = False
    default: str | bool | None = None
    options: tuple[str, ...] = ()
    # States or places: the options are the keys of this rule table (`file.name`), named in de/places.yaml.
    options_from: str | None = None
    whole: bool = False
    # A month of the year, stored as 1 to 12 and answered by tapping its name.
    month: bool = False
    min: str | None = None
    max: str | None = None
    # `always`: shown open and counted as unanswered until a value is stored, even with a default.
    ask: Literal["always"] | None = None
    # `child`: only asked once the case has a child; `second_job`: with two or more employers;
    # `church`: only for a church member; `one_church_member`: a couple with exactly one, asked of that one;
    # `retirement_age`: only in or after the year of the 66th birthday; `not_joint`: not for spouses who file
    # jointly; `support_...`: somebody is supported for whom the own net income matters (see web/src/plan.ts).
    only_with: (
        Literal[
            "child",
            "second_job",
            "church",
            "one_church_member",
            "retirement_age",
            "not_joint",
            "support_net",
            "support_net_profit",
            "support_limit_alone",
            "support_limit_children",
            "support_household",
        ]
        | None
    ) = None
    # What a case for another year does with the answer; filled from catalogue/lasting.yaml.
    # `lasting`: stays the same and is taken over. `opening`: a balance at the start of the year, the sum of
    # these answers of the year before. `ends`: yes, a date or a number says that it is gone, unless ...
    # `refers_to`: the number of an entry in this other list.
    lasting: bool = False
    opening: tuple[str, ...] | None = None
    ends: Ending | None = None
    refers_to: str | None = None
    # Topic whose tile has to be chosen; entries without one are listed in `always_asked`.
    topic: str | None = None
    # Entries with the same screen (and the same person, child or source) are asked on one step.
    screen: str
    # Keys with `{n}` repeat once per item; `repeat` names the count fact of the same entity (items 1..count).
    repeat: str | None = None
    # Applies to few people: folded away on its step until somebody opens it, unless it is required.
    rare: bool = False
    # The number of items is typed in; otherwise it grows with each item the user adds.
    typed_count: bool = False

    @model_validator(mode="after")
    def _consistent(self) -> Entry:
        prefix = self.key.split(".", 1)[0]
        if _PREFIX_ENTITY.get(prefix) != self.entity:
            raise ValueError(f"{self.key}: entity {self.entity} does not match the key prefix")
        if (self.type in ("choice", "checks")) != bool(self.options):
            raise ValueError(f"{self.key}: options belong to types choice and checks and only to them")
        if self.type == "checks" and self.options[-1] != "none":
            raise ValueError(f"{self.key}: the last option of a check list is none")
        if self.type != "number" and (self.whole or self.min is not None or self.max is not None):
            raise ValueError(f"{self.key}: whole, min and max belong to type number")
        if ("{n}" in self.key) != (self.repeat is not None):
            raise ValueError(f"{self.key}: repeat belongs to keys with {{n}} and only to them")
        for placeholder in re.findall(r"\{(\w+)\}", self.key):
            if placeholder not in _PLACEHOLDERS:
                raise ValueError(f"{self.key}: unknown placeholder {placeholder}")
        return self

    def regex(self) -> re.Pattern[str]:
        return _pattern(self.key)

    def check_value(self, value: bool | int | str) -> bool | str:
        """Normalised value for storage; ValueError names the problem, never the value."""
        if self.type == "yes_no":
            if not isinstance(value, bool):
                raise ValueError("Expected yes or no (true or false)")
            return value
        if isinstance(value, bool):
            raise ValueError("Expected a text or a number, not yes or no")
        text = str(value).strip()
        if self.type == "amount":
            try:
                return str(Euro(text).betrag)
            except (ValueError, InvalidOperation):
                raise ValueError("Expected an amount in euro with at most two decimals") from None
        if self.type == "number":
            return self._number(text)
        if self.type == "date":
            try:
                return date.fromisoformat(text).isoformat()
            except ValueError:
                raise ValueError("Expected a date as YYYY-MM-DD") from None
        if self.type == "days":
            return self._days(text)
        if self.type == "choice":
            if text not in self.options:
                raise ValueError("Not one of the allowed options")
            return text
        if self.type == "checks":
            ticked = text.split(",")
            if not set(ticked) <= set(self.options) or ("none" in ticked and len(ticked) > 1):
                raise ValueError("Not a list of the allowed options")
            return ",".join(option for option in self.options if option in ticked)
        if not text:
            raise ValueError("Expected a non-empty text")
        return text

    @staticmethod
    def _days(text: str) -> str:
        if text == "none":
            return text
        try:
            days = sorted({date.fromisoformat(day) for day in text.split(",")})
        except ValueError:
            raise ValueError("Expected dates as YYYY-MM-DD, joined by commas, or none") from None
        if days[0].year != days[-1].year:
            raise ValueError("Expected days of one year")
        return ",".join(day.isoformat() for day in days)

    def _number(self, text: str) -> str:
        try:
            number = Decimal(text)
        except InvalidOperation:
            raise ValueError("Expected a number") from None
        if not number.is_finite():
            raise ValueError("Expected a number")
        if self.whole and number != number.to_integral_value():
            raise ValueError("Expected a whole number")
        if self.min is not None and number < Decimal(self.min):
            raise ValueError(f"The number must be at least {self.min}")
        if self.max is not None and number > Decimal(self.max):
            raise ValueError(f"The number must be at most {self.max}")
        return str(number.to_integral_value() if number == number.to_integral_value() else number.normalize())


class Texts(_Model):
    # Short name of the answer: on the certificate, in lists, in errors and in the calculation.
    label: str
    # What the step shows: a whole question in everyday words (docs/app/plain-language.md).
    question: str
    help: str
    # Replaces `help` for a business that asks the question of an employer as well (`reuses` of its tile).
    help_business: str | None = None
    # One line that is always visible below the question: an example, where to look, or the usual answer.
    hint: str | None = None
    where_to_find: str
    form: str
    options: dict[str, str] = {}
    # Wording with a {name} placeholder, used when the entity's name is needed (joint filing, children).
    question_named: str | None = None


class SectionText(_Model):
    title: str


class TopicText(_Model):
    label: str
    hint: str
    # Unsupported topics: which rule is missing.
    reason: str | None = None


class HeadingText(_Model):
    title: str
    title_named: str | None = None
    # What the button that leads to a screen calls it.
    short: str | None = None
    # One line under the title: what to do or where to look.
    intro: str | None = None


class Tip(_Model):
    """A factual hint for a group, topic or question key; amounts are `{param:file.name}` placeholders."""

    text: str
    citation: str


class NodeText(_Model):
    label: str
    explanation: str
    # Replaces the engine citation where that one is not a plain statute reference.
    citation: str | None = None


class Topic(_Model):
    """One tile of a group screen."""

    id: str
    group: str
    # Whether the choice is made once per person or once for the household.
    entity: Literal["taxpayer", "household"]
    icon: str
    implies: tuple[str, ...] = ()
    # Only offered with a child, a church member, a farm with average rates, a source with cash accounting,
    # or after this other tile.
    requires: (
        Literal[
            "child",
            "church",
            "average_rate",
            "cash_accounting",
            "employment",
            "rental",
            "agriculture",
            "capital_other",
            "abroad",
        ]
        | None
    ) = None
    # Asks the entries of this other topic, but about a business instead of an employer.
    reuses: str | None = None
    # Choosing the tile creates an income source of this kind.
    source: Literal["employment", "pension", "business", "rental", "agriculture"] | None = None
    # Yes/no facts (last part of the key) that the choice of the tile answers with yes.
    confirms: tuple[str, ...] = ()
    # Something that happened once (catalogue/lasting.yaml): not chosen in advance for another year.
    event: bool = False
    # The engine cannot compute such a case; the text `reason` says which rule is missing.
    unsupported: bool = False


class Screen(_Model):
    id: str
    group: str


class Match(_Model):
    entry: Entry
    groups: dict[str, str]


class Catalogue(_Model):
    year: int
    entries: tuple[Entry, ...]
    always_asked: tuple[str, ...]
    topics: tuple[Topic, ...]
    screens: tuple[Screen, ...]
    texts: dict[str, Texts]
    nodes: dict[str, NodeText]
    sections: dict[str, SectionText]
    groups: dict[str, HeadingText]
    screen_texts: dict[str, HeadingText]
    topic_texts: dict[str, TopicText]
    tips: dict[str, Tip]

    @model_validator(mode="after")
    def _complete(self) -> Catalogue:
        if {entry.section for entry in self.entries} - set(self.sections):
            raise ValueError("Every section used by an entry needs a title")
        keys = [entry.key for entry in self.entries]
        if len(keys) != len(set(keys)):
            raise ValueError("Duplicate catalogue keys")
        if set(keys) != set(self.texts):
            raise ValueError(f"Texts and entries differ: {sorted(set(keys) ^ set(self.texts))}")
        for entry in self.entries:
            if entry.options and set(entry.options) != set(self.texts[entry.key].options):
                raise ValueError(f"{entry.key}: option texts differ from the options")
        self._check_flow()
        return self

    def _check_flow(self) -> None:
        topics = {topic.id: topic for topic in self.topics}
        screens = {screen.id: screen for screen in self.screens}
        if len(topics) != len(self.topics) or len(screens) != len(self.screens):
            raise ValueError("Duplicate topic or screen id")
        if set(topics) != set(self.topic_texts) or set(screens) != set(self.screen_texts):
            raise ValueError("Topics or screens and their texts differ")
        if {item.group for item in (*self.topics, *self.screens)} - set(self.groups) - {"about", "children"}:
            raise ValueError("Every group of a topic or screen needs a title")
        for entry in self.entries:
            if entry.screen not in screens:
                raise ValueError(f"{entry.key}: unknown screen {entry.screen}")
            if entry.topic is not None and entry.topic not in topics:
                raise ValueError(f"{entry.key}: unknown topic {entry.topic}")
        if set(self.always_asked) != {entry.key for entry in self.entries if entry.topic is None}:
            raise ValueError("`always_asked` has to list exactly the entries without a topic")
        for topic in self.topics:
            if set(topic.implies) - set(topics):
                raise ValueError(f"{topic.id}: implies an unknown topic")
            if topic.reuses is not None and topic.reuses not in topics:
                raise ValueError(f"{topic.id}: reuses an unknown topic")
            used = any(entry.topic == (topic.reuses or topic.id) for entry in self.entries)
            opens = any(other.requires == topic.id for other in self.topics)
            if not used and not opens and not topic.unsupported:
                raise ValueError(
                    f"{topic.id}: a topic needs an entry, opens more tiles or has to be unsupported"
                )
            if topic.unsupported and not self.topic_texts[topic.id].reason:
                raise ValueError(f"{topic.id}: an unsupported topic needs a reason")
        known = set(topics) | set(self.groups) | {"about"} | {entry.key for entry in self.entries}
        if set(self.tips) - known:
            raise ValueError(f"Tips for unknown keys: {sorted(set(self.tips) - known)}")
        for key, tip in self.tips.items():
            if len(self.tip_text(tip)) > _TIP_LIMIT:
                raise ValueError(f"Tip {key} is longer than {_TIP_LIMIT} characters")

    def tip_text(self, tip: Tip) -> str:
        """The tip with the amounts of the year's rule files filled in."""
        return _PARAM.sub(lambda found: _parameter(self.year, *found.groups()), tip.text)

    def match(self, key: str) -> Match | None:
        for entry in self.entries:
            found = entry.regex().match(key)
            if found:
                return Match(entry=entry, groups=found.groupdict())
        return None

    def question(self, key: str, problem: str | None = None) -> dict[str, Any]:
        """The question for a concrete fact key (unknown keys give `text` None)."""
        found = self.match(key)
        if found is None:
            return {"key": key, "pattern": None, "text": None, "problem": problem}
        return self.describe(key, found.entry, found.groups, problem)

    def describe(self, key: str, entry: Entry, groups: dict[str, str], problem: str | None) -> dict[str, Any]:
        text = self.texts[entry.key]
        condition = entry.required.model_dump() if isinstance(entry.required, Condition) else entry.required
        return {
            "key": key,
            "pattern": entry.key,
            "type": entry.type,
            "section": entry.section,
            "entity": entry.entity,
            "entity_ids": groups,
            "required": condition,
            "default": entry.default,
            "whole": entry.whole,
            "month": entry.month,
            "min": entry.min,
            "max": entry.max,
            "ask": entry.ask,
            "topic": entry.topic,
            "screen": entry.screen,
            "only_with": entry.only_with,
            "repeat": entry.repeat,
            "typed_count": entry.typed_count,
            "rare": entry.rare,
            "lasting": entry.lasting,
            "opening": entry.opening is not None,
            "places": entry.options_from is not None,
            "options": [{"value": option, "label": text.options[option]} for option in entry.options],
            "text": {
                "label": _fill(text.label, groups),
                "question": _fill(text.question, groups),
                "question_named": _fill(text.question_named, groups) if text.question_named else None,
                "hint": _fill(text.hint, groups) if text.hint else None,
                "help": _fill(text.help, groups),
                "help_business": _fill(text.help_business, groups) if text.help_business else None,
                "where_to_find": _fill(text.where_to_find, groups),
                "form": _fill(text.form, groups),
            },
            "problem": problem,
        }

    def as_payload(self) -> dict[str, Any]:
        return {
            "year": self.year,
            "language": "de",
            "questions": [self.describe(entry.key, entry, {}, None) for entry in self.entries],
            "topics": [
                {**topic.model_dump(), **self.topic_texts[topic.id].model_dump()} for topic in self.topics
            ],
            "screens": [
                {**screen.model_dump(), **self.screen_texts[screen.id].model_dump()}
                for screen in self.screens
            ],
            "sections": {name: text.model_dump() for name, text in self.sections.items()},
            "groups": {name: text.model_dump() for name, text in self.groups.items()},
            "tips": {
                key: {"text": self.tip_text(tip), "citation": tip.citation} for key, tip in self.tips.items()
            },
            "nodes": {name: text.model_dump() for name, text in self.nodes.items()},
        }


def _german(value: str) -> str:
    """ "1230" -> "1.230", "0.38" -> "0,38"; the decimals of the rule file stay as written."""
    return f"{Decimal(value):,}".replace(",", " ").replace(".", ",").replace(" ", ".")


@per_data_set
def _rule_file(year: int, file: str) -> dict[str, Any]:
    path = regelverzeichnis().joinpath(str(year), f"{file}.yaml")
    return load_file(path)["parameters"] if path.is_file() else {}


def parameter_view(year: int, key: str) -> dict[str, str | None]:
    """Citation of the rule parameter `file.name` and, for a single value with a unit, its German text."""
    file, _, name = key.partition(".")
    parameter = _rule_file(year, file).get(name)
    if parameter is None:
        return {"citation": None, "text": None}
    suffix = {"EUR": "\u00a0€", "percent": "\u00a0%", "days": " Tage", "years": " Jahre"}.get(
        parameter["unit"]
    )
    single = suffix is not None and isinstance(parameter["value"], str)
    return {
        "citation": parameter["citation"],
        "text": _german(parameter["value"]) + str(suffix) if single else None,
    }


def _parameter(year: int, file: str, name: str, key: str | None) -> str:
    """A value of `regeln/<year>/<file>.yaml` as German text with its unit."""
    parameter = _rule_file(year, file)[name]
    value = parameter["value"] if key is None else parameter["value"][key]
    if isinstance(value, dict) and set(value) == {"numerator", "denominator"}:
        percent, rest = divmod(100 * int(value["numerator"]), int(value["denominator"]))
        return f"{value['numerator']}/{value['denominator']}" if rest else f"{percent}\u00a0%"
    unit = parameter["unit"]
    suffix = {"EUR": "\u00a0€", "table": "\u00a0€", "percent": "\u00a0%"}.get(unit, "")
    return _german(value) + suffix


def _fill(text: str, groups: dict[str, str]) -> str:
    for name, value in groups.items():
        text = text.replace("{" + name + "}", value)
    return text


# Sections that are lists in the structure file and the field that names an item in the differences.
_ITEM_ID = {"entries": "key", "topics": "id", "screens": "id"}


def _by_id(section: str, items: Any) -> dict[str, Any]:
    if isinstance(items, dict):
        return items
    field = _ITEM_ID.get(section)
    ids = [item[field] if field else item for item in items]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{section}: repeated items")
    return dict(zip(ids, items, strict=True))


def _with_differences(base: dict[str, Any], differences: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The sections of the base file, by item, after the differences of a year (`remove`, `change`, `add`).

    A difference that hits nothing is an error: an unknown section or item, a value that is the same
    already, or a new item that exists."""
    result = {section: _by_id(section, items) for section, items in base.items()}
    for section, operations in differences.items():
        if section not in result:
            raise ValueError(f"Difference in the unknown section {section}")
        if set(operations) - {"remove", "change", "add"}:
            raise ValueError(f"{section}: unknown operation in {sorted(operations)}")
        items = dict(result[section])
        for name in operations.get("remove", ()):
            if name not in items:
                raise ValueError(f"{section}: {name} cannot be removed, it does not exist")
            del items[name]
        for name, fields in operations.get("change", {}).items():
            if name not in items:
                raise ValueError(f"{section}: {name} cannot be changed, it does not exist")
            same = [field for field, value in fields.items() if items[name].get(field) == value]
            if same or not fields:
                raise ValueError(f"{section}: the change of {name} changes nothing ({same})")
            items[name] = {**items[name], **fields}
        for name, item in _by_id(section, operations.get("add", {})).items():
            if name in items:
                raise ValueError(f"{section}: {name} cannot be added, it exists")
            items[name] = item
        result[section] = items
    return result


def _fill_year(value: Any, year: int, *, amounts: bool) -> Any:
    """Fills `{year}`, `{previous_year}` and, with `amounts`, the values of the year's rule files."""
    if isinstance(value, dict):
        return {key: _fill_year(item, year, amounts=amounts) for key, item in value.items()}
    if isinstance(value, list):
        return [_fill_year(item, year, amounts=amounts) for item in value]
    if not isinstance(value, str):
        return value
    text = value.replace("{year}", str(year)).replace("{previous_year}", str(year - 1))
    if amounts:
        text = _PARAM.sub(lambda found: _parameter(year, *found.groups()), text)
        if "{param" in text:
            raise ValueError(f"Malformed parameter placeholder in: {text}")
    return text


def _load_file(name: str, year: int) -> dict[str, dict[str, Any]]:
    """`<name>base.yaml` with the differences of `<name><year>.yaml`."""
    directory = current().catalogue
    base, differences = (load_file(directory.joinpath(f"{name}{part}.yaml")) for part in ("base", year))
    return _with_differences(base, differences or {})


@per_data_set
def lasting_rules() -> dict[str, Any]:
    """What another year takes over, by catalogue key; see the head of the file."""
    rules: dict[str, Any] = load_file(current().catalogue.joinpath("lasting.yaml"))
    return rules


def _add_lasting(entries: dict[str, Any], topics: dict[str, Any]) -> None:
    """Entries that a year does not have are left out."""
    rules = lasting_rules()
    fields = {"lasting": dict.fromkeys(rules["lasting"], True)}
    for name, values in (fields | {name: rules[name] for name in ("opening", "ends", "refers_to")}).items():
        for key, value in values.items():
            if key in entries:
                entries[key][name] = value
    for topic in rules["events"]:
        topics[topic]["event"] = True


def available_years() -> tuple[int, ...]:
    return tuple(sorted(int(path.stem) for path in current().catalogue.glob("[0-9][0-9][0-9][0-9].yaml")))


@per_data_set
def _place_names() -> dict[str, dict[str, str]]:
    return load_file(current().catalogue.joinpath("de", "places.yaml"))


def places(year: int, table: str) -> dict[str, str]:
    """States and places of a rule table with their German names, sorted by name; the first of two spellings
    of one state stays. The travel table also offers the answer that the country is missing in it."""
    file, _, name = table.partition(".")
    names = _place_names()
    found: dict[str, str] = {}
    for key in sorted(_rule_file(year, file)[name]["value"]):
        state, _, place = key.partition("__")
        label = names["states"][state] + (f", {names['places'][key]}" if place else "")
        if label not in found.values():
            found[key] = label
    alphabet = str.maketrans("ÄÖÜäöüé", "AOUaoue")
    result = dict(sorted(found.items(), key=lambda item: item[1].translate(alphabet)))
    return result | ({NOT_LISTED: names["not_listed"]} if file == "travel-abroad" else {})


@per_data_set
def load_catalogue(year: int) -> Catalogue:
    """Loads and validates the catalogue of a year; raises LookupError for a year without one."""
    if year not in available_years():
        raise LookupError(f"No question catalogue for {year}")
    structure = _fill_year(_load_file("", year), year, amounts=False)
    texts = _load_file("de/", year)
    # A tip keeps its placeholders: `tip_text` fills them, so that no amount is written into a tip itself.
    german = {name: _fill_year(items, year, amounts=name != "tips") for name, items in texts.items()}
    if year != _FORM_LINES_YEAR:
        for text in german["questions"].values():
            text["form"] = _FORM_LINES.sub("", text["form"])
    for key, entry in structure["entries"].items():
        if table := entry.get("options_from"):
            options = places(year, table)
            entry["options"] = tuple(options)
            german["questions"][key]["options"] = options
    _add_lasting(structure["entries"], structure["topics"])
    return Catalogue(
        year=year,
        entries=tuple(Entry(**entry) for entry in structure["entries"].values()),
        always_asked=tuple(structure["always_asked"]),
        topics=tuple(Topic(**item) for item in structure["topics"].values()),
        screens=tuple(Screen(**item) for item in structure["screens"].values()),
        texts={key: Texts(**value) for key, value in german["questions"].items()},
        nodes={name: NodeText(**value) for name, value in german["nodes"].items()},
        sections={key: SectionText(**value) for key, value in german["sections"].items()},
        groups={key: HeadingText(**value) for key, value in german["groups"].items()},
        screen_texts={key: HeadingText(**value) for key, value in german["screens"].items()},
        topic_texts={key: TopicText(**value) for key, value in german["topics"].items()},
        tips={key: Tip(**value) for key, value in german["tips"].items()},
    )
