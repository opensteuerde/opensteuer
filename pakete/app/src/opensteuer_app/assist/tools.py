"""What the model can call: search the knowledge, read the case, compute variants, offer a step or an answer.

A tool answers in German text that the model may quote; every number of an answer has to come from there.
Nothing is ever stored here. A proposed answer is only a card, and a click of the person stores it.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from contextlib import AbstractContextManager
from decimal import Decimal
from typing import Any

from steuerkern.geld import Euro

from opensteuer_app import service
from opensteuer_app.assist.amounts import Evidence
from opensteuer_app.assist.blocks import (
    Block,
    balance_of,
    block_event,
    breakdown_block,
    compare_block,
    deadline_block,
    questions_block,
    result_block,
    rule_value,
    still_lump_sum,
)
from opensteuer_app.assist.case import Case, euro, german_date
from opensteuer_app.assist.knowledge import Index, Passage, german_number
from opensteuer_app.assist.law import law_passages
from opensteuer_app.assist.providers import ToolCall
from opensteuer_app.assist.settings import Access
from opensteuer_app.assist.topics import passages_of
from opensteuer_app.assist.try_out import can_try, try_block
from opensteuer_app.catalogue import Entry
from opensteuer_app.what_if import what_if

__all__ = ["Toolbox", "balance_text", "origin_text", "overview_text", "proposal_card"]

MAX_ANSWERS = 60
MAX_CHANGES = 10
HIDDEN = (
    "Einige Angaben sind ausgeblendet, weil die Person sie nicht freigegeben hat (Religion, Gesundheit, "
    "Gewerkschaft, Partei). Sag das, wenn es für die Antwort wichtig ist."
)
FITS = (
    "Prüf bei jeder Stelle, ob sie die Frage beantwortet. Passt keine, sag offen, dass du es nicht "
    "sicher weißt. „[…]“ heißt: Dort fehlt Text, oder der Wortlaut hat sich im Jahr geändert. Sag nicht, "
    "was da steht."
)
NO_LAW = "Im amtlichen Text steht dazu nichts."
NO_ANSWER = "Dazu gibt es in den Angaben nichts."
# Text written before a look-up is taken back, so the answer has to be whole after it.
NOW_ANSWER = (
    "Beantworte jetzt die Frage der Person vollständig in zwei bis vier Sätzen: zuerst ob und unter welcher "
    "Bedingung es zählt. Was du vor dem Werkzeug geschrieben hast, sieht sie nicht."
)
NOT_POSSIBLE = "Das geht hier nicht."


def _tool(name: str, description: str, **properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        },
    }


def _text(description: str) -> dict[str, Any]:
    return {"type": "string", "description": description}


_KNOWLEDGE_TOOLS = (
    _tool(
        "search_knowledge",
        "Sucht in der eingebauten Hilfe: Fragen, Erklärungen, Formularzeilen, gesetzliche Werte des Jahres "
        "und Tipps. Nutze das vor jeder Aussage zu einer Regel oder einem gesetzlichen Wert.",
        query=_text("Suchwörter auf Deutsch, zum Beispiel: Pendlerpauschale Kilometer"),
    ),
    _tool(
        "search_law",
        "Sucht im amtlichen Wortlaut: Gesetze, Richtlinien, Schreiben des Ministeriums und Leitsätze. Nutze "
        "das, wenn die eingebaute Hilfe nicht reicht oder die Person nach dem Gesetz fragt. Treffer können "
        "am Thema vorbeigehen. Lies mehrere und nimm nur, was die Frage wirklich beantwortet.",
        query=_text("Die Sache in eigenen Worten, zum Beispiel: Putzfrau im Haushalt"),
    ),
    _tool(
        "open_step",
        "Zeigt der Person einen Knopf, der die passende Frage im Programm öffnet. Nutze das, wenn sie dort "
        "etwas nachsehen, eintragen oder ändern soll.",
        key=_text("Schlüssel einer Frage aus einem anderen Werkzeug"),
    ),
    _tool(
        "propose_answer",
        "Zeigt der Person eine Karte mit einer Antwort, die sie mit einem Klick übernehmen kann. Nur mit "
        "einem Wert, den die Person selbst genannt hat. Gespeichert wird erst nach ihrem Klick.",
        key=_text("Schlüssel der Frage aus einem anderen Werkzeug"),
        value=_text(
            "Der Wert: Betrag oder Zahl, ja oder nein, Datum als JJJJ-MM-TT oder der Name der Option"
        ),
    ),
)
_CASE_TOOLS = (
    _tool(
        "get_case_overview",
        "Zeigt den Stand der Steuererklärung: Personen, Ergebnis, Rechenweg mit Namen der Beträge, Zahl der "
        "offenen Fragen und Fristen.",
    ),
    _tool(
        "get_answers",
        "Zeigt gespeicherte Angaben der Person mit ihren Schlüsseln.",
        search=_text("Wörter, nach denen gefiltert wird, zum Beispiel: Kilometer. Leer für alle."),
    ),
    _tool(
        "explain_amount",
        "Zeigt, wie das Programm einen Betrag berechnet hat: Teile, Angaben, Werte und Paragraf.",
        amount=_text("Name des Betrags aus get_case_overview, zum Beispiel: work_expenses@p1"),
    ),
    _tool("list_open_questions", "Zeigt, welche Angaben für das Ergebnis noch fehlen."),
    _tool("show_deadline", "Zeigt, ob und bis wann die Person die Steuererklärung abgeben muss."),
    _tool(
        "what_if",
        "Rechnet das Ergebnis mit geänderten Angaben, ohne etwas zu speichern. Nutze das für jede Frage nach "
        "der Wirkung einer Änderung. Rechne nie selbst.",
        changes={
            "type": "array",
            "description": "Die geänderten Angaben",
            "items": {
                "type": "object",
                "properties": {
                    "key": _text("Schlüssel der Frage aus einem anderen Werkzeug"),
                    "value": _text("Der angenommene Wert"),
                },
                "required": ["key", "value"],
                "additionalProperties": False,
            },
        },
    ),
    _tool(
        "try_out",
        "Zeigt der Person einen Regler, mit dem sie selbst ausprobiert, was ein Betrag, Tage oder Kilometer "
        "am Ergebnis ändern. Nutze das bei „Was bringt mir …“ ohne genannten Wert.",
        key=_text("Schlüssel der Frage aus einem anderen Werkzeug"),
    ),
)


class _Wrong(Exception):
    """A call that cannot be carried out; the message goes to the model."""


def _card(case: Case, stored: str, entry: Entry, value: bool | str) -> dict[str, Any]:
    """The card is for the person, so it shows names and dates as they are."""
    return {
        "type": "proposal",
        "key": stored,
        "value": value,
        "question": case.catalogue.texts[entry.key].question.replace("\u00ad", ""),
        "shown": german_date(str(value)) if entry.type == "date" else case.value_text(stored, value),
    }


def proposal_card(case: Case, key: str, value: bool | str) -> dict[str, Any] | None:
    """The card for an answer that was read from a sentence, None if the question does not take the value."""
    try:
        entry, _ = service.check_key(case.session, case.row, key)
        return _card(case, key, entry, entry.check_value(value))
    except (service.Problem, ValueError):
        return None


def balance_text(balance: Euro) -> str:
    if balance.betrag < 0:
        return f"Erstattung {euro(-balance.betrag)}"
    if balance.betrag > 0:
        return f"Nachzahlung {euro(balance.betrag)}"
    return "weder Erstattung noch Nachzahlung"


def answer_format(entry: Entry, options: dict[str, str]) -> str:
    if entry.type in ("choice", "checks"):
        named = "; ".join(f"{key} = {text}" for key, text in list(options.items())[:20])
        return ("eine Option" if entry.type == "choice" else "Optionen mit Komma") + f": {named}"
    return {
        "amount": "Betrag in Euro",
        "number": "Zahl",
        "yes_no": "ja oder nein",
        "date": "Datum als JJJJ-MM-TT",
        "days": "Tage als JJJJ-MM-TT mit Komma, oder none",
        "text": "Text",
    }[entry.type]


def read_value(entry: Entry, options: dict[str, str], raw: str) -> bool | str:
    """The value a model wrote, in the form of the catalogue; ValueError if it does not fit."""
    text = raw.strip()
    if entry.type == "yes_no":
        known = {"ja": True, "true": True, "yes": True, "nein": False, "false": False, "no": False}
        if text.lower() not in known:
            raise ValueError("Erwartet wird ja oder nein")
        return known[text.lower()]
    if entry.type in ("amount", "number"):
        text = re.sub(r"\s|€|Euro|EUR", "", text)
        if "," in text or re.fullmatch(r"-?\d{1,3}(\.\d{3})+", text):
            text = text.replace(".", "").replace(",", ".")
    if entry.type == "date" and (day := re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", text)):
        text = f"{day[3]}-{int(day[2]):02}-{int(day[1]):02}"
    if entry.type == "choice" and text not in entry.options:
        text = next((key for key, name in options.items() if name.lower() == text.lower()), text)
    return entry.check_value(text)


class Toolbox:
    """The tools of one question. `passages` are numbered, so that an answer can name its sources."""

    def __init__(
        self,
        index: Index,
        open_case: Callable[[], AbstractContextManager[Case]] | None,
        access: Access,
        evidence: Evidence,
        year: int | None = None,
    ) -> None:
        # The tax year of the checked answers; without one only the index is searched.
        self._year = year
        self._index = index
        self._open_case = open_case
        self._access = access
        self._evidence = evidence
        self.passages: list[Passage] = []

    @property
    def definitions(self) -> list[dict[str, Any]]:
        if self._open_case is None:
            return [*_KNOWLEDGE_TOOLS[:2]]
        return [*_KNOWLEDGE_TOOLS, *(_CASE_TOOLS if self._access.case_data else ())]

    # -- knowledge -------------------------------------------------------------------------------------

    def cite(self, passages: list[Passage]) -> str:
        """Passages as numbered text for the model; the number stays the same within one question."""
        texts = []
        for passage in passages:
            if passage not in self.passages:
                self.passages.append(passage)
            lines = [f"[{self.passages.index(passage) + 1}] {passage.title}", passage.body]
            if passage.citation:
                lines.append(f"Rechtsgrundlage: {passage.citation}")
            if passage.kind == "question":
                lines.append(self._question_line(passage.id))
            texts.append("\n".join(line for line in lines if line))
        text = "\n\n".join(texts)
        self._evidence.add(text)
        return text

    def _question_line(self, pattern: str) -> str:
        if self._open_case is None:
            return ""
        with self._open_case() as case:
            entry = next(e for e in case.catalogue.entries if e.key == pattern)
            keys = [pattern]
            if self._access.case_data:
                keys = [f"{case.outside(key)}{case.owner(key)}" for key in case.keys_of(pattern)] or [pattern]
            wanted = answer_format(entry, case.catalogue.texts[pattern].options)
        return f"Schlüssel: {', '.join(keys)}. Antwort: {wanted}"

    # -- calls -----------------------------------------------------------------------------------------

    def run(self, call: ToolCall) -> tuple[str, dict[str, Any] | None]:
        """(what the model reads, what the person sees as well)."""
        event = None
        try:
            arguments = json.loads(call.arguments or "{}", parse_float=Decimal)
            schema = next(d["input_schema"] for d in self.definitions if d["name"] == call.name)
            if not isinstance(arguments, dict) or set(schema["required"]) - set(arguments):
                raise _Wrong(f"Es fehlt eine Angabe: {', '.join(schema['required'])}")
            if call.name == "search_knowledge":
                query = str(arguments["query"])[:300]
                found = [
                    *(passages_of(query, self._year) if self._year else ()),
                    *self._index.search(query, limit=5),
                ]
                return self.cite(found) or "Dazu steht nichts in der eingebauten Hilfe.", None
            if call.name == "search_law":
                laws = law_passages(str(arguments["query"])[:300], self._year) if self._year else []
                return (f"{FITS}\n\n{self.cite(laws)}" if laws else NO_LAW), None
            assert self._open_case is not None
            with self._open_case() as case:
                text, event = getattr(self, f"_{call.name}")(
                    case, **{k: arguments[k] for k in schema["required"]}
                )
                if self._access.masked:
                    text = case.mask.hide(text)
        except StopIteration:
            return "Dieses Werkzeug gibt es nicht.", None
        except _Wrong as error:
            return str(error), None
        except service.Problem as problem:
            return f"{NOT_POSSIBLE} {problem.detail}", None
        except (ValueError, TypeError):
            return "Die Angaben passen nicht zu diesem Werkzeug.", None
        self._evidence.add(text)
        return text, event

    def _key(self, case: Case, key: Any) -> tuple[str, Entry]:
        """The stored key for one the model wrote: a concrete one or a question of the catalogue."""
        if not isinstance(key, str):
            raise _Wrong("Der Schlüssel fehlt.")
        concrete = case.inside(key)
        if key in case.catalogue.texts:
            keys = case.keys_of(key)
            if not keys:
                raise _Wrong("Diese Frage gibt es in dieser Steuererklärung noch nicht.")
            if len(keys) > 1 and self._access.case_data:
                named = ", ".join(case.outside(k) + case.owner(k) for k in keys)
                raise _Wrong(f"Nenne einen dieser Schlüssel: {named}")
            concrete = keys[0]
        entry, _ = service.check_key(case.session, case.row, concrete)
        return concrete, entry

    def _open_step(self, case: Case, key: Any) -> tuple[str, dict[str, Any]]:
        stored, entry = self._key(case, key)
        label = case.catalogue.texts[entry.key].question.replace("\u00ad", "")
        return f"Der Knopf wird angezeigt. {NOW_ANSWER}", {"type": "step", "key": stored, "label": label}

    def _propose_answer(self, case: Case, key: Any, value: Any) -> tuple[str, dict[str, Any]]:
        if not self._access.case_data and isinstance(key, str) and len(case.keys_of(key)) > 1:
            raise _Wrong("Die Frage gibt es mehrmals. Nutze open_step, die Person trägt es selbst ein.")
        stored, entry = self._key(case, key)
        texts = case.catalogue.texts[entry.key]
        read = read_value(entry, texts.options, str(value))
        if entry.type in ("amount", "number") and not self._evidence.has_number(str(read).replace(".", ",")):
            raise _Wrong("Diesen Wert hat die Person nicht genannt. Frag sie danach.")
        if entry.type == "date" and not self._evidence.has_date(str(read)):
            raise _Wrong("Dieses Datum hat die Person nicht genannt. Frag sie danach.")
        return "Der Vorschlag wird angezeigt. Gespeichert ist noch nichts.", _card(case, stored, entry, read)

    def _get_case_overview(self, case: Case) -> tuple[str, dict[str, Any] | None]:
        return overview_text(case), _event(result_block(case))

    def _get_answers(self, case: Case, search: Any) -> tuple[str, None]:
        answers = case.answers()
        words = [word for word in re.findall(r"\w{3,}", str(search).lower())]
        hits = [a for a in answers if any(w in f"{a.label} {a.key}".lower() for w in words)]
        lines = [f"{a.label}: {a.value} [{case.outside(a.key)}]" for a in (hits or answers)[:MAX_ANSWERS]]
        # The brackets hold a key, not the number of a passage.
        text = "\n".join(lines) or NO_ANSWER
        return (text if self._access.sensitive else f"{text}\n{HIDDEN}"), None

    def _explain_amount(self, case: Case, amount: Any) -> tuple[str, dict[str, Any] | None]:
        origins = case.overview["origins"]
        node, _, ref = str(amount).partition("@")
        name = f"{node}@{case.inside(ref)}" if ref else node
        if name not in origins:
            same = [key for key in origins if key.partition("@")[0] == node]
            if len(same) != 1:
                raise _Wrong("Diesen Betrag gibt es nicht. Die Namen stehen in get_case_overview.")
            name = same[0]
        if case.origin_hidden(name):
            return HIDDEN, None
        return origin_text(case, name), _event(breakdown_block(case, name))

    def _list_open_questions(self, case: Case) -> tuple[str, dict[str, Any] | None]:
        keys, refusals = case.open
        lines = [f"Es fehlt: {case.label(key)} [{case.outside(key)}]" for key in keys]
        for view in refusals:
            lines.append(
                HIDDEN if case.refusal_hidden(view) else f"{view['title']}: {view['text']} {view['action']}"
            )
        if not lines and case.assessment is None:
            lines = ["Es fehlen noch Personen."]
        text = "\n".join(lines) or "Für das Ergebnis fehlt nichts mehr."
        return text, _event(None if refusals else questions_block(case))

    def _show_deadline(self, case: Case) -> tuple[str, dict[str, Any] | None]:
        kind = case.overview["filing_kind"]
        duty = {
            "mandatory": "Nach den Angaben muss die Person abgeben.",
            "application": "Nach den Angaben muss die Person nicht abgeben.",
        }.get(kind, "Ob die Person abgeben muss, steht noch nicht fest.")
        line = deadline_line(case) or "Für dieses Jahr ist keine Frist hinterlegt."
        return f"{duty} {line}", _event(deadline_block(case, case.row.year))

    def _try_out(self, case: Case, key: Any) -> tuple[str, dict[str, Any]]:
        stored, entry = self._key(case, key)
        if case.hidden(stored):
            raise _Wrong(HIDDEN)
        if not can_try(case, stored, entry):
            raise _Wrong("Dafür gibt es keinen Regler. Nutze what_if oder open_step.")
        block = try_block(case, stored, entry)
        if block is None:
            raise _Wrong("Es gibt noch kein Ergebnis, weil Angaben fehlen. Nutze list_open_questions.")
        return "Der Regler wird angezeigt. Gespeichert ist noch nichts.", block_event(block)

    def _what_if(self, case: Case, changes: Any) -> tuple[str, dict[str, Any] | None]:
        if not isinstance(changes, list) or not 0 < len(changes) <= MAX_CHANGES:
            raise _Wrong("Nenne mindestens eine geänderte Angabe.")
        stored: dict[str, bool | str] = {}
        lines = []
        for change in changes:
            key, entry = self._key(case, change["key"])
            if case.hidden(key):
                raise _Wrong(HIDDEN)
            read = read_value(entry, case.catalogue.texts[entry.key].options, str(change["value"]))
            stored[key] = read
            lines.append(f"Angenommen: {case.label(key)}: {case.value_text(key, read)}")
        if case.assessment is None:
            raise _Wrong("Es fehlen noch Personen.")
        now = balance_of(what_if(case.session, case.row, {}))
        then = balance_of(what_if(case.session, case.row, stored))
        reason = still_lump_sum(case, stored) if now is not None and now == then else None
        lines.append(
            f"Jetzt: {balance_text(now)}"
            if now is not None
            else "Jetzt gibt es noch kein Ergebnis, weil Angaben fehlen."
        )
        if then is None:
            lines.append("Mit der Änderung gibt es kein Ergebnis, weil Angaben fehlen.")
        else:
            lines.append(f"Mit der Änderung: {balance_text(then)}")
            if now is not None:
                gain = now - then
                better = "mehr für dich" if gain.betrag > 0 else "weniger für dich"
                lines.append(
                    f"Unterschied: {euro(abs(gain.betrag))} {better}" if gain.betrag else "Das ändert nichts."
                )
        if reason:
            lines.append(f"Grund: {reason}")
        elif now is not None and now == then:
            lines.append("Der Grund ist nicht bekannt. Sag das so und vermute keinen.")
        lines.append("Gespeichert ist nichts.")
        return "\n".join(lines), _event(compare_block(case, stored, now, then, reason))


def _event(block: Block | None) -> dict[str, Any] | None:
    return None if block is None else block_event(block)


def deadline_line(case: Case) -> str:
    deadline = case.overview["deadline"]
    if not deadline:
        return ""
    return (
        f"Abgabefrist: {german_date(deadline['mandatory'])}, wenn abgegeben werden muss; "
        f"freiwillig bis {german_date(deadline['voluntary'])}"
    )


def overview_text(case: Case) -> str:
    """The case on one page, also for a model that cannot call tools."""
    overview = case.overview
    keys, refusals = case.open
    people = ", ".join(f"{case.name(e.ref)} [{case.outside(e.ref)}]" for e in case.entities)
    filing = {"single": "allein", "joint": "zusammen als Ehepaar", "separate": "als Ehepaar getrennt"}
    lines = [f"Steuerjahr {case.row.year}, Abgabe {filing[case.row.filing]}."]
    if people:
        lines.append(f"Beteiligte: {people}")
    settlement = overview["settlement"]
    if settlement:
        lines.append(f"Ergebnis: {balance_text(Euro(settlement['balance']))}")
        lines.append(
            f"Steuer für das Jahr: {euro(settlement['tax'])}, schon gezahlt: {euro(settlement['paid'])}"
        )
    else:
        lines.append("Es gibt noch kein Ergebnis.")
    lines.append(f"Offene Fragen: {len(keys)}, nicht berechenbar: {len(refusals)}")
    if line := deadline_line(case):
        lines.append(line)
    hidden = False
    for step in overview["steps"]:
        if case.node_hidden(step["node"]) or case.origin_hidden(step["origin"]):
            hidden = True
            continue
        sign = {"add": "+", "subtract": "-", "equals": "="}[step["op"]]
        owner = f" ({case.name(step['entity'])})" if step["entity"] else ""
        origin = f" [{outside_origin(case, step['origin'])}]" if step["origin"] else ""
        lines.append(f"{sign} {step['label']}{owner}: {euro(step['amount'])}{origin}")
    if hidden or not case.access.sensitive:
        lines.append(HIDDEN)
    return "\n".join(lines).replace("\u00ad", "")


def outside_origin(case: Case, origin: str) -> str:
    node, _, ref = origin.partition("@")
    return f"{node}@{case.outside(ref)}" if ref else node


def origin_text(case: Case, name: str, *, names: bool = True) -> str:
    """How an amount of the overview came about; `names` adds what a model calls the parts."""
    entry = case.overview["origins"][name]
    owner = f" ({case.name(entry['entity'])})" if entry["entity"] else ""
    lines = [f"{entry['label']}{owner}: {euro(entry['value'])}"]
    if entry["explanation"]:
        lines.append(entry["explanation"])
    for part in entry["parts"]:
        if case.part_hidden(part) or case.origin_hidden(part.get("ref")):
            lines.append("Ein Teil ist ausgeblendet, weil die Person ihn nicht freigegeben hat.")
            continue
        sign = {"add": "+ ", "subtract": "- "}.get(part["op"], "")
        about = f" ({case.name(part['entity'])})" if part["entity"] else ""
        if part["kind"] == "money":
            value = euro(part["value"])
        elif part["kind"] == "yes_no":
            value = "ja" if part["value"] == "true" else "nein"
        else:
            value = german_number(part["value"])
        link = f" [{outside_origin(case, part['ref'])}]" if names and part.get("ref") else ""
        lines.append(f"{sign}{part['label']}{about}: {value}{link}")
    for rule in entry["rules"]:
        lines.append(f"Gesetzlicher Wert, {rule['label']}: {rule_value(rule)} ({rule['citation']})")
    if entry["citation"]:
        lines.append(f"Rechtsgrundlage: {entry['citation']}")
    return "\n".join(lines).replace("\u00ad", "")
