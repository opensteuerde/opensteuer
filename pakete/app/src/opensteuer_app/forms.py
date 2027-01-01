"""Official form lines: the register of a year and its values for one case.

`catalogue/forms/<year>.yaml` says for every form which line takes which answer of the catalogue or which node
of `steuerkern.form_lines`. The register is checked against the catalogue: an unknown key or node, a line that
stands twice and a question that is neither mapped nor listed under `not_entered` are errors. A line without
a number was not found in the form and is shown as such, never guessed.

`build_forms` is a read model. Amounts are rounded to full euros in favour of the person, as the
instructions to the main form say, or keep their cents where the form has a field for them. Spec:
docs/app/e2c-form-lines.md.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import Field, model_validator
from steuerkern.engine import Engine, Status
from steuerkern.engine import registry as tax_nodes
from steuerkern.form_lines import FORM_LINES, form_engine
from steuerkern.geld import Euro, ab_euro, auf_euro
from steuerkern.model import Assessment
from steuerkern.yaml_loader import load_file

from opensteuer_app.catalogue import (
    _PLACEHOLDERS,
    Catalogue,
    Entry,
    _Model,
    load_catalogue,
)
from opensteuer_app.refusals import refusal_view
from opensteuer_app.rule_data import current, per_data_set

__all__ = ["FormRegister", "build_forms", "load_forms"]

_FAVOUR = "Anleitung zum Hauptvordruck ESt 1 A 2025: volle Euro zugunsten der steuerpflichtigen Person"
_ROUNDINGS = {"down": ab_euro(_FAVOUR), "up": auf_euro(_FAVOUR)}
_LONG = {
    "tp": "tp.{taxpayer}",
    "src": "src.{source}",
    "child": "child.{child}",
    "link": "link.{child}.{taxpayer}",
}
_MANUAL = (
    "Diesen Wert kann opensteuer aus deinen Angaben nicht sicher bestimmen. Nimm ihn aus deinen Unterlagen."
)

Condition = Mapping[str, tuple[str, ...]]


def _full_key(key: str) -> str:
    """`src.gross_wage` -> `src.{source}.gross_wage`, the key of the catalogue entry."""
    prefix, _, rest = key.partition(".")
    return f"{_LONG[prefix]}.{rest}" if prefix in _LONG else key


class Source(_Model):
    title: str
    url: str
    read: date


class Line(_Model):
    """One field of a form. `line` and `kz` are a text, `A/B` for the columns of person A and B, or a list
    with one item per slot (first and second pension of an annex)."""

    label: str
    line: str | tuple[str, ...] | None = None
    kz: str | tuple[str, ...] | None = None
    field: str | tuple[str, ...] | None = None
    keys: tuple[str, ...] = ()
    node: str | None = None
    pick: str | None = None
    # Without it the type of the answer decides. `info`: shown, but the form wants it in another way, so it is
    # not copied. `unknown`: the form asks for something the answers do not contain.
    show: Literal["check", "text", "percent", "info", "unknown"] | None = None
    round: Literal["up", "down", "cents"] | None = None
    codes: Mapping[str, str] = Field(default_factory=dict)
    edata: bool = False
    joint: bool = False
    rank: bool = False
    show_zero: bool = False
    when: Condition = Field(default_factory=dict)
    when_not: Condition = Field(default_factory=dict)
    note: str | None = None
    # The question to answer if the amount cannot be told without it.
    ask: str | None = None

    @property
    def place(self) -> tuple[str, str, str]:
        name = self.label if self.line is None else ""
        return str(self.line), str(self.kz), f"{self.field}{name}"


class Form(_Model):
    id: str
    name: str
    print: str
    source: str
    per: Literal["household", "person", "child", "source"]
    lines: tuple[Line, ...]
    kinds: tuple[str, ...] = ()
    # Amounts of the person that need the annex although there is no source of one of the `kinds`.
    also_with: tuple[str, ...] = ()
    count: str | None = None
    # Sources or items on one annex; more need another annex, or go to the last line (`overflow: last`).
    slots: int | None = None
    overflow: Literal["annex", "last"] = "annex"
    when: Condition = Field(default_factory=dict)
    when_not: Condition = Field(default_factory=dict)

    @model_validator(mode="after")
    def _lines_once(self) -> Form:
        places = [line.place for line in self.lines]
        twice = sorted({place for place in places if places.count(place) > 1})
        if twice:
            raise ValueError(f"{self.id}: lines stand twice: {twice}")
        return self


class NotEntered(_Model):
    reason: str
    keys: tuple[str, ...]


class FormRegister(_Model):
    year: int
    checked: bool
    # False while only some forms of the year are published; the others have no lines then.
    complete: bool = True
    sources: dict[str, Source]
    forms: tuple[Form, ...]
    not_entered: tuple[NotEntered, ...] = ()

    def mapped(self) -> set[str]:
        return {key for form in self.forms for line in form.lines for key in line.keys}


def _expanded(raw: dict[str, Any]) -> dict[str, Any]:
    """Short keys written in full; `as` is a reserved word in Python and is called `show` here."""

    def condition(value: dict[str, Any]) -> dict[str, Any]:
        return {_full_key(key): tuple(str(item) for item in items) for key, items in value.items()}

    def entry(item: dict[str, Any]) -> dict[str, Any]:
        item = {"show" if key == "as" else key: value for key, value in item.items()}
        if "keys" in item:
            item["keys"] = [_full_key(key) for key in item["keys"]]
        if "ask" in item:
            item["ask"] = _full_key(item["ask"])
        if "also_with" in item:
            item["also_with"] = [_full_key(key) for key in item["also_with"]]
        if "unless" in item:
            item["when_not"] = {item.pop("unless"): ["true"]} | item.get("when_not", {})
        if "count" in item:
            item["count"] = _full_key(item["count"])
        for name in ("when", "when_not"):
            if name in item:
                item[name] = condition(item[name])
        return item

    forms = [{**entry(form), "lines": [entry(line) for line in form["lines"]]} for form in raw["forms"]]
    return {**raw, "forms": forms, "not_entered": [entry(item) for item in raw.get("not_entered", [])]}


def check_register(register: FormRegister, catalogue: Catalogue) -> None:
    """Every key and node exists, every question has a place or a reason, amounts say how to round."""
    entries = {entry.key: entry for entry in catalogue.entries}
    nodes = {*tax_nodes.names(), *FORM_LINES.names()}
    ids = [form.id for form in register.forms]
    if len(set(ids)) != len(ids):
        raise ValueError("A form stands twice in the register")
    for form in register.forms:
        if form.source not in register.sources:
            raise ValueError(f"{form.id}: unknown source {form.source}")
        used = [*form.when, *form.when_not, *form.also_with, *([form.count] if form.count else [])]
        for line in form.lines:
            used += [*line.keys, *line.when, *line.when_not, *([line.ask] if line.ask else [])]
            if line.node is not None and line.node not in nodes:
                raise ValueError(f"{form.id}, line {line.line}: unknown node {line.node}")
            if not line.keys and line.node is None:
                raise ValueError(f"{form.id}, line {line.line}: neither a key nor a node")
            amounts = [key for key in line.keys if key in entries and entries[key].type == "amount"]
            plain = line.node is None and line.show not in ("check", "unknown")
            if plain and amounts and line.round is None:
                raise ValueError(f"{form.id}, line {line.line}: no rounding for {amounts}")
        unknown = sorted({key for key in used if key not in entries})
        if unknown:
            raise ValueError(f"{form.id}: unknown keys {unknown}")
    listed = [key for item in register.not_entered for key in item.keys]
    mapped = register.mapped()
    problems = {
        "neither mapped nor listed under not_entered": (
            set(entries) - mapped - set(listed) if register.complete else set()
        ),
        "unknown under not_entered": set(listed) - set(entries),
        "mapped and listed under not_entered": mapped & set(listed),
        "twice under not_entered": {key for key in listed if listed.count(key) > 1},
    }
    for problem, keys in problems.items():
        if keys:
            raise ValueError(f"Form register {register.year}: {problem}: {sorted(keys)}")


@per_data_set
def load_forms(year: int) -> FormRegister | None:
    """Register of a year, None as long as no form of that year is published."""
    path = current().catalogue.joinpath("forms", f"{year}.yaml")
    if not path.is_file():
        return None
    register = FormRegister(**_expanded(load_file(path)))
    if register.year != year:
        raise ValueError(f"{path.name} holds the forms of {register.year}")
    check_register(register, load_catalogue(year))
    return register


# -- values of a case ----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Unit:
    """What one slot of an annex is about: ids for the placeholders of the keys."""

    ids: Mapping[str, str]
    slot: int = 0


@dataclass(frozen=True)
class _Annex:
    form: Form
    key: str
    units: tuple[_Unit, ...]
    names: tuple[str, ...] = ()
    person: int | None = None


@dataclass
class _Cell:
    """A field of an annex while its values are collected."""

    line: Line
    place: tuple[str | None, str | None, str | None]
    person: int | None
    values: list[Any] = field(default_factory=list)
    problems: list[dict[str, Any]] = field(default_factory=list)


class _Case:
    def __init__(self, assessment: Assessment, catalogue: Catalogue, labels: Mapping[str, str]) -> None:
        self.assessment = assessment
        self.catalogue = catalogue
        self.labels = labels
        self.engine: Engine = form_engine(assessment)
        self.entries = {entry.key: entry for entry in catalogue.entries}
        self.persons = assessment.taxpayer_ids()
        self.owner = {source.id: source.taxpayer_id for source in assessment.sources}
        self.kind = {source.id: source.kind for source in assessment.sources}
        self._patterns: dict[tuple[str, tuple[tuple[str, str], ...]], list[tuple[dict[str, str], Any]]] = {}

    def facts(self, template: str, ids: Mapping[str, str]) -> list[tuple[dict[str, str], Any]]:
        """Facts of a key; a placeholder that is not bound matches every person, source, child or item."""
        cached = (template, tuple(sorted(ids.items())))
        if cached not in self._patterns:
            pattern = "".join(
                part
                if not part.startswith("{")
                else re.escape(ids[part[1:-1]])
                if part[1:-1] in ids
                else f"(?P<{part[1:-1]}>{_PLACEHOLDERS[part[1:-1]]})"
                for part in (
                    piece if piece.startswith("{") else re.escape(piece)
                    for piece in re.split(r"(\{\w+\})", template)
                )
            )
            matches = []
            for key, fact in self.engine.facts.items():
                found = re.fullmatch(pattern, key)
                if found and fact.value is not None:
                    matches.append((found.groupdict(), fact.value))
            self._patterns[cached] = matches
        return self._patterns[cached]

    def values(self, template: str, ids: Mapping[str, str], kinds: tuple[str, ...]) -> list[Any]:
        """Values that belong to the person and to a kind of source of the form."""
        result = []
        for groups, value in self.facts(template, ids):
            source = groups.get("source")
            if source is not None and (
                ("taxpayer" in ids and self.owner.get(source) != ids["taxpayer"])
                or (kinds and self.kind.get(source) not in kinds)
            ):
                continue
            result.append(value)
        return result

    def stated(self, templates: tuple[str, ...], ids: Mapping[str, str]) -> bool:
        """Whether one of the amounts is above zero."""
        return any(Decimal(str(value)) > 0 for key in templates for value in self.values(key, ids, ()))

    def holds(self, condition: Condition, ids: Mapping[str, str], kinds: tuple[str, ...]) -> bool:
        for template, accepted in condition.items():
            values = self.values(template, ids, kinds)
            default = self.entries[template].default
            if not values and default is not None:
                values = [default]
            if not any(_accepts(value, accepted) for value in values):
                return False
        return True


def _accepts(value: Any, accepted: tuple[str, ...]) -> bool:
    if accepted == (">0",):
        return Decimal(str(value)) > 0
    return str(value).lower() in accepted


def _annexes(case: _Case, form: Form) -> Iterator[_Annex]:
    """The copies of a form the case needs: one per person, child, source or item, in their order."""

    def fits(ids: Mapping[str, str]) -> bool:
        return case.holds(form.when, ids, form.kinds) and not (
            form.when_not and case.holds(form.when_not, ids, form.kinds)
        )

    def items(ids: Mapping[str, str]) -> list[dict[str, str]]:
        if form.count is None:
            return [dict(ids)]
        counts = case.values(form.count, ids, form.kinds)
        return [{**ids, "n": str(n)} for n in range(1, int(Decimal(str(counts[0]))) + 1)] if counts else []

    def item_name(ids: Mapping[str, str]) -> tuple[str, ...]:
        return (f"Nr. {ids['n']}",) if "n" in ids else ()

    if form.per == "household":
        for ids in items({}):
            if fits(ids):
                yield _Annex(form, ids.get("n", ""), (_Unit(ids),), item_name(ids))
        return
    if form.per == "child":
        for child in case.assessment.child_ids():
            if fits({"child": child}):
                yield _Annex(form, child, (_Unit({"child": child}),), (case.labels.get(child, child),))
        return
    for place, person in enumerate(case.persons):
        sources = [
            s for s in case.assessment.sources_of(person) if not form.kinds or case.kind[s] in form.kinds
        ]
        name = (case.labels.get(person, person),) if len(case.persons) > 1 else ()
        if form.per == "source":
            for source in sources:
                for ids in items({"taxpayer": person, "source": source}):
                    if fits(ids):
                        key = f"{source}.{ids['n']}" if "n" in ids else source
                        names = (*name, case.labels.get(source, source), *item_name(ids))
                        yield _Annex(form, key, (_Unit(ids),), names, place)
            continue
        if form.kinds and not sources and not case.stated(form.also_with, {"taxpayer": person}):
            continue
        if form.slots is None and form.count is None:
            if fits({"taxpayer": person}):
                yield _Annex(form, person, (_Unit({"taxpayer": person}),), name, place)
            continue
        if form.count is not None:
            units = items({"taxpayer": person})
        else:
            units = [{"taxpayer": person, "source": source} for source in sources]
        units = [ids for ids in units if fits(ids)]
        size = form.slots or 1
        if form.overflow == "last":
            size = max(size, len(units))
        for start in range(0, len(units), size):
            chunk = units[start : start + size]
            number = start // size + 1
            names = (*name, f"Nr. {number}") if len(units) > size else name
            key = person if number == 1 else f"{person}.{number}"
            slots = [min(i, (form.slots or 1) - 1) for i in range(len(chunk))]
            yield _Annex(
                form,
                key,
                tuple(_Unit(ids, slot) for ids, slot in zip(chunk, slots, strict=True)),
                names,
                place,
            )


def _printed(text: str | tuple[str, ...] | None, slot: int, person: int | None) -> str | None:
    """The part of a line or Kennzahl for a slot and a person ("300/400": A left, B right)."""
    if isinstance(text, tuple):
        text = text[min(slot, len(text) - 1)]
    if text is None or person is None or "/" not in text:
        return text
    return text.split("/")[person].strip()


def _collect(case: _Case, annex: _Annex) -> list[_Cell]:
    cells: dict[tuple[Any, ...], _Cell] = {}
    for unit in annex.units:
        for line in annex.form.lines:
            rank = 0
            for ids, person in _persons(case, annex, unit, line):
                kinds = annex.form.kinds
                if not case.holds(line.when, ids, kinds):
                    continue
                if line.when_not and case.holds(line.when_not, ids, kinds):
                    continue
                values = [value for key in line.keys for value in _typed(case, key, ids, kinds)]
                if line.keys and not values:
                    continue
                problems: list[dict[str, Any]] = []
                if line.node is not None:
                    values, problems = _node_values(case, line, ids, kinds)
                    if problems and not line.keys:
                        continue
                column = person
                if line.rank:
                    column, rank = rank, rank + 1
                place = tuple(_printed(text, unit.slot, column) for text in (line.line, line.kz, line.field))
                shown = person if annex.form.per == "household" and len(case.persons) > 1 else None
                key = (*place, shown, line.label if line.line is None else "")
                cell = cells.setdefault(key, _Cell(line, place, shown))  # type: ignore[arg-type]
                cell.values += values
                cell.problems += problems
    return list(cells.values())


def _persons(
    case: _Case, annex: _Annex, unit: _Unit, line: Line
) -> Iterator[tuple[Mapping[str, str], int | None]]:
    """Whose value a line takes: in a form for the household one field per person, or one for both."""
    if "taxpayer" in unit.ids:
        yield unit.ids, annex.person
        return
    entity = case.engine.registry.resolve(line.node, case.assessment.year).entity if line.node else None
    personal = entity in ("taxpayer", "source") or any(key.startswith(("tp.", "src.")) for key in line.keys)
    if not personal or line.joint or annex.form.per == "child" or entity == "assessment":
        yield unit.ids, None
        return
    for place, person in enumerate(case.persons):
        yield {**unit.ids, "taxpayer": person}, place


def _typed(case: _Case, key: str, ids: Mapping[str, str], kinds: tuple[str, ...]) -> list[Any]:
    entry: Entry = case.entries[key]
    result: list[Any] = []
    for value in case.values(key, ids, kinds):
        if entry.type == "amount":
            result.append(Euro(str(value)))
        elif entry.type == "number":
            result.append(Decimal(str(value)))
        elif entry.type == "date":
            result.append(value if isinstance(value, date) else date.fromisoformat(str(value)))
        elif entry.type == "choice":
            result.append(_Choice(str(value), case.catalogue.texts[key].options[str(value)]))
        elif entry.type == "checks":
            options = case.catalogue.texts[key].options
            result.append(_Choice(str(value), ", ".join(options[code] for code in str(value).split(","))))
        else:
            result.append(value)
    return result


@dataclass(frozen=True)
class _Choice:
    code: str
    label: str


def _node_values(
    case: _Case, line: Line, ids: Mapping[str, str], kinds: tuple[str, ...]
) -> tuple[list[Any], list[dict[str, Any]]]:
    assert line.node is not None
    entity = case.engine.registry.resolve(line.node, case.assessment.year).entity
    if entity == "assessment":
        targets: list[str | None] = [None]
    elif entity == "taxpayer":
        targets = [ids["taxpayer"]] if "taxpayer" in ids else list(case.persons)
    elif entity == "child":
        targets = [ids["child"]]
    elif "source" in ids:
        targets = [ids["source"]]
    else:
        targets = [
            source.id
            for source in case.assessment.sources
            if ids.get("taxpayer") in (None, source.taxpayer_id) and (not kinds or source.kind in kinds)
        ]
    values: list[Any] = []
    problems: list[dict[str, Any]] = []
    for target in targets:
        result = case.engine.value(line.node, target)
        if result.status in (Status.INCOMPLETE, Status.UNSUPPORTED):
            problems.append(_problem(case, result))
            continue
        value = result.value
        if line.pick is not None:
            field_name = line.pick.replace("{n}", ids.get("n", ""))
            if field_name not in value:
                continue
            value = value[field_name]
        if value is None:
            asked = case.catalogue.texts[line.ask].question if line.ask else None
            problems.append({"kind": "missing" if asked else "unknown", "text": asked})
        else:
            values.append(value)
    return values, problems


def _problem(case: _Case, result: Any) -> dict[str, Any]:
    if result.refusal is not None:
        view = refusal_view(case.catalogue, result.refusal)
        return {"kind": "refused", "text": view["title"]}
    questions = []
    for missing in result.missing:
        text = case.catalogue.question(missing.split(" ")[0])["text"]
        questions.append(text["question"] if text else missing)
    return {"kind": "missing", "text": " ".join(dict.fromkeys(questions))}


def _combined(values: list[Any]) -> Any:
    """Sum of amounts and numbers, yes if one of the answers is yes, otherwise the different texts."""
    if not values:
        return None
    if all(isinstance(value, bool) for value in values):
        return any(values)
    if all(isinstance(value, Euro) for value in values):
        return sum(values[1:], start=values[0])
    if all(isinstance(value, Decimal | int) for value in values):
        return sum(values[1:], start=values[0])
    distinct = list(dict.fromkeys(value for value in values if value != ""))
    if len(distinct) <= 1:
        return distinct[0] if distinct else ""
    if all(isinstance(value, _Choice) for value in distinct):
        return _Choice(distinct[0].code, ", ".join(value.label for value in distinct))
    return ", ".join(_plain_text(value) for value in distinct)


def _plain_text(value: Any) -> str:
    return value.strftime("%d.%m.%Y") if isinstance(value, date) else str(value)


def _number(value: Decimal | int) -> str:
    text = f"{value:f}" if isinstance(value, Decimal) else str(value)
    return (text.rstrip("0").rstrip(".") if "." in text else text).replace(".", ",")


def _thousands(value: Euro) -> str:
    return f"{value.betrag:,}".replace(",", " ").replace(".", ",").replace(" ", ".")


def _formatted(line: Line, value: Any) -> tuple[str, str] | None:
    """(shown, copied) text of a value, None if there is nothing to enter."""
    if isinstance(value, bool | _Choice) and line.codes:
        code = value.code if isinstance(value, _Choice) else str(value).lower()
        if code not in line.codes:
            return None
        meaning = value.label if isinstance(value, _Choice) else "Ja" if value else "Nein"
        return f"{line.codes[code]} ({meaning})", line.codes[code]
    if line.codes:
        code = line.codes.get(_number(value))
        return (code, code) if code else None
    if isinstance(value, bool) or line.show == "check":
        yes = value if isinstance(value, bool) else value not in ("", 0, Euro("0"))
        if not yes:
            return None
        return ("Ja", "Ja") if line.show == "info" else ("1 (Ja)", "1")
    if isinstance(value, Euro):
        if value == Euro("0") and not line.show_zero:
            return None
        if line.round is None:
            raise ValueError(f"Line {line.line} ({line.label}) has no rounding")
        if line.round == "cents":
            return f"{_thousands(value)}\u00a0€", f"{value.betrag:f}".replace(".", ",")
        rounded = Euro.gerundet(value.betrag, _ROUNDINGS[line.round])
        if rounded == Euro("0") and not line.show_zero:
            return None
        whole = _thousands(rounded).removesuffix(",00")
        return f"{whole}\u00a0€", f"{rounded.betrag:f}".removesuffix(".00")
    if isinstance(value, Decimal | int):
        if value == 0 and not line.show_zero:
            return None
        text = _number(value)
        return (f"{text}\u00a0%" if line.show == "percent" else text), text
    text = value.label if isinstance(value, _Choice) else _plain_text(value)
    return (text, text) if text else None


def _row(case: _Case, annex: _Annex, cell: _Cell) -> dict[str, Any] | None:
    line = cell.line
    if line.codes and cell.values and all(isinstance(value, Decimal) for value in cell.values):
        cell.values = [max(cell.values)]
    problem = cell.problems[0] if cell.problems else None
    texts = None
    if line.show == "unknown":
        problem = {"kind": "unknown", "text": None}
    elif cell.values and problem is None:
        texts = _formatted(line, _combined(cell.values))
    if texts is None and problem is None:
        return None
    if problem is not None and problem["text"] is None:
        problem = {**problem, "text": line.note or _MANUAL}
    number, kz, field_name = cell.place
    person = cell.person
    return {
        "id": ":".join(
            (annex.form.id, annex.key, number or line.label, kz or "", field_name or "", str(person or 0))
        ),
        "line": number,
        "kz": kz,
        "label": line.label,
        "person": case.labels.get(case.persons[person], "") if person is not None else None,
        "value": texts[0] if texts else None,
        "copy": texts[1] if texts and line.show != "info" else None,
        "edata": line.edata,
        "note": None if problem is not None and problem["text"] == line.note else line.note,
        "problem": problem,
        # Which answers and which amount of the calculation it shows.
        "keys": list(line.keys),
        "node": line.node,
    }


def _order(row: dict[str, Any]) -> tuple[int, int]:
    """Order of the form; lines without a number stand last. "32b" follows 32."""
    if row["line"] is None:
        return 10_000, 0
    found = re.match(r"(\d+)([a-z]?)", row["line"])
    assert found is not None
    return int(found.group(1)), ord(found.group(2) or "\0")


def build_forms(assessment: Assessment, catalogue: Catalogue, labels: Mapping[str, str]) -> dict[str, Any]:
    """Every form the case needs with its lines; a form without a line with a value is left out.

    `available` says that all forms of the year are published. Without it `forms` has those that are.
    """
    register = load_forms(assessment.year)
    if register is None:
        return {"year": assessment.year, "available": False, "forms": [], "sources": []}
    case = _Case(assessment, catalogue, labels)
    forms = []
    for form in register.forms:
        for annex in _annexes(case, form):
            rows = [row for cell in _collect(case, annex) if (row := _row(case, annex, cell)) is not None]
            # Headings and notes alone do not make an annex necessary.
            if not any(row["value"] is not None or row["problem"]["kind"] != "unknown" for row in rows):
                continue
            forms.append(
                {
                    "id": f"{form.id}:{annex.key}",
                    "name": form.name,
                    "instance": ", ".join(annex.names) or None,
                    "lines": sorted(rows, key=_order),
                }
            )
    sources = [
        {"title": source.title, "url": source.url, "read": source.read.isoformat()}
        for source in register.sources.values()
    ]
    return {"year": assessment.year, "available": register.complete, "forms": forms, "sources": sources}
