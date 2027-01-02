"""Answers without a language model: the few questions people ask about their own case are recognised,
anything else is looked up in the knowledge index."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from steuerkern.geld import Euro

from opensteuer_app.assist.blocks import (
    Block,
    breakdown_block,
    deadline_block,
    questions_block,
    result_block,
    with_followups,
)
from opensteuer_app.assist.case import Case, euro, german_date
from opensteuer_app.assist.guides import plain
from opensteuer_app.assist.knowledge import Passage, words_of
from opensteuer_app.assist.tools import balance_text, origin_text
from opensteuer_app.assist.topics import Checked, checked_answer
from opensteuer_app.assist.try_out import NEEDS, asked_to_try, can_try, named, try_block
from opensteuer_app.overview import filing_deadline

__all__ = ["Builtin", "builtin_answer"]

NOTHING_FOUND = (
    "Das weiß ich nicht sicher, deshalb rate ich nicht. Frag mich kürzer und nach einer Sache, oder öffne "
    "die Frage in opensteuer, um die es geht."
)
# What the built-in help can answer for everybody.
ASK_INSTEAD = (
    "Muss ich eine Steuererklärung abgeben?",
    "Was kann ich beim Homeoffice absetzen?",
    "Was zählt bei einer Handwerkerrechnung?",
)
ONLY_OPEN_QUESTION = (
    "Zu deiner Nachricht habe ich nichts Passendes gefunden. Das steht zur aktuellen Frage in der Hilfe:"
)
NOTHING_MISSING = (
    "Für das Ergebnis fehlt nichts mehr. Geh trotzdem alle Themen unter Angaben durch, vielleicht kannst du "
    "noch etwas absetzen."
)
DEPENDS = "Ob du abgeben musst, hängt von deinen Angaben ab. Sind sie da, steht es in der Übersicht."
NO_PEOPLE = "Fang mit den Angaben zu dir an. Danach sehe ich, was noch fehlt."
NO_CASE = "Das rechne ich aus, sobald deine Angaben da sind. Leg dafür eine Steuererklärung an."
NO_RESULT = "Ein Ergebnis gibt es noch nicht, weil Angaben fehlen."
TRY_IT = "Probier es aus. Gespeichert wird erst, wenn du es übernimmst."
TRY_NEEDS = "Damit ich das ausrechnen kann, fehlt noch eine Angabe:"
TRY_NOT_ASKED = "Das hängt an anderen Angaben. Trag es hier ein, dann rechne ich mit:"
# What the page shows above a block instead of the whole text.
SHORT_RESULT = "So steht es nach deinen Angaben."
SHORT_SUM = "So kommt der Betrag zustande."
SHORT_MUST = "Nach deinen Angaben musst du für {year} abgeben."
SHORT_NEED_NOT = "Nach deinen Angaben musst du für {year} nicht abgeben. Freiwillig geht es noch."
SHORT_NEED_NOT_OVER = "Nach deinen Angaben musstest du für {year} nicht abgeben."
SHORT_DEPENDS = "Ob du abgeben musst, hängt von deinen Angaben ab."
MAX_STEPS = 3
MAX_PASSAGES = 3
MAX_LEVERS = 3

_OPEN = re.compile(
    r"fehlt|noch offen|offene? (?:frage|angabe)|muss ich noch|noch (?:machen|ausfüllen|eintragen|tun)"
)
_DEADLINE = re.compile(
    r"\bfrist|bis wann|wann muss ich .*abgeben|wann .*abgeben muss|abgabetermin|letzter tag|abgabefrist"
)
# Asks for the day itself, whatever else the message is about.
_LAST_DAY = re.compile(r"bis wann muss|wann muss ich .*(?:steuererklärung|abgeben)|abgabetermin|letzter tag")
# Deadlines of something else than the return.
_OTHER_DEADLINE = re.compile(r"einspruch|bescheid|beleg|aufheben|aufbewahr|zahlen|überweisen|nachzahl")
_MUST = re.compile(r"muss ich .*(?:abgeben|erklärung)|abgabepflicht|pflicht zur abgabe")
_RESULT = re.compile(
    # "Wie viel bekomme ich pro Tag im Homeoffice?" asks for something else.
    r"(?:wie ?viel|was) (?:geld )?bekomme ich(?:\s*(?:\?|$)|.*(?:zurück|raus|erstatt))|"
    r"wie ?viel .*(?:zurück|nachzahl)|"
    r"mein(?:e|em)? (?:ergebnis|erstattung)|senkt .*steuer"
)
# Somebody with a case means the own amount, and a general answer only helps in part.
_OWN_RESULT = re.compile(r"nachzahl|erstatt|ergebnis|meine? steuer\b")
_MADE_OF = re.compile(r"wie (?:kommt|setzt|wird|entsteht)|woraus|zusammen|berechnet|warum")
# The same about the result as a whole, wherever it is asked.
_RESULT_MADE_OF = re.compile(
    r"(?:wie setzt sich|woraus|wie kommt|wie wird) .*mein(?:e|em)? (?:ergebnis|erstattung|nachzahlung)"
)
_WHERE = re.compile(r"\bwo\b|woher")
_FORM = re.compile(r"formular|zeile|anlage|elster")
# Words that only point at the open screen.
_SCREEN_WORDS = {
    *("formular", "formulare", "zeile", "zeilen", "anlage", "elster"),
    *("angabe", "betrag", "feld", "frage", "zahl", "setzt", "zusammen", "berechnet", "kommt", "entsteht"),
    "zustande",
}


@dataclass
class Builtin:
    text: str = ""
    passages: list[Passage] = field(default_factory=list)
    # Keys of questions to open, with their words.
    steps: list[tuple[str, str]] = field(default_factory=list)
    # The sentence that stands above the blocks on the page; the history and the voice get `text`.
    short: str = ""
    blocks: list[Block] = field(default_factory=list)
    # What to ask next, if the answer has its own idea.
    next: tuple[str, ...] = ()
    # Worked out or checked by hand, and not about the amounts of this case: a model could only make it worse.
    final: bool = False


def builtin_answer(
    case: Case | None,
    year: int,
    message: str,
    pinned: list[Passage],
    found: list[Passage],
) -> Builtin:
    """`pinned` is what the open screen is about, `found` what the message is about."""
    answer = _answer(case, year, message, pinned, found)
    answer.blocks = with_followups(case, answer.blocks, answer.next)
    return answer


def _answer(
    case: Case | None, year: int, message: str, pinned: list[Passage], found: list[Passage]
) -> Builtin:
    # As it was typed, and once more with dialect and slips evened out.
    text = f"{message.lower()}\n{plain(message)}"
    if case is not None and (pattern := asked_to_try(message)) and (tried := _try(case, pattern, message)):
        return tried
    about_screen = set(words_of(message)) <= _SCREEN_WORDS
    # "Was wäre bei 10 Tagen mehr?" is about the own result, a general answer would miss it.
    about_result = case is not None and (asked_to_try(message) is not None or "was wäre" in text)
    if not (about_screen and pinned) and not about_result and (checked := checked_answer(message, year)):
        return _checked(case, year, text, checked)
    if case is not None and _OPEN.search(text):
        return _open_questions(case)
    due = _DEADLINE.search(text) and not _OTHER_DEADLINE.search(text)
    if (due or _MUST.search(text)) and (answer := _deadline(case, year)):
        return answer
    if case is not None and _RESULT_MADE_OF.search(text) and "balance" in case.overview["origins"]:
        return _made_of(case, "balance")
    if _RESULT.search(text):
        return _result(case) if case is not None else Builtin(NO_CASE, next=ASK_INSTEAD)
    node = next((p for p in pinned if p.kind == "node"), None)
    if case is not None and node is not None and about_screen and _MADE_OF.search(text):
        origins = case.overview["origins"]
        name = next((key for key in origins if key.partition("@")[0] == node.id), None)
        if name is not None:
            return _made_of(case, name)
    question = next((p for p in pinned if p.kind == "question"), None)
    if question is not None and about_screen:
        for wanted, start in ((_FORM, "Im Formular: "), (_WHERE, "Wo du das findest: ")):
            line = next((x for x in question.body.split("\n") if x.startswith(start)), None)
            if wanted.search(text) and line:
                return Builtin(
                    _place(line.removeprefix(start)) if start.startswith("Wo ") else line.removeprefix(start)
                )
    if about_screen and pinned:
        return Builtin(passages=pinned[:1])
    if found:
        return Builtin(passages=found[:MAX_PASSAGES])
    if pinned:
        return Builtin(ONLY_OPEN_QUESTION, pinned[:1])
    return Builtin(NOTHING_FOUND, next=ASK_INSTEAD)


def _checked(case: Case | None, year: int, text: str, checked: Checked) -> Builtin:
    """What was worked out or stands in a guide, with the question of the app it leads to."""
    keys = [key for pattern in checked.open for key in case.keys_of(pattern)[:1]] if case is not None else []
    found = Builtin(
        checked.text,
        steps=[(key, case.label(key)) for key in keys[:2]] if case is not None else [],
        short=checked.lead,
        blocks=[checked.block] if checked.block else [],
        next=checked.next,
        final=checked.worked or case is None or not _OWN_RESULT.search(text),
    )
    if _LAST_DAY.search(text) and not _OTHER_DEADLINE.search(text) and (deadline := _deadline(case, year)):
        # "… and until when?" is a question of its own.
        found.text = f"{found.text}\n\n{deadline.text}"
        found.blocks += deadline.blocks
    return found


def _place(where: str) -> str:
    """The name of a paper as an answer; whole sentences and own knowledge stay as they are."""
    return where if where.startswith(("Das ", "Dafür ", "Eigene ")) else f"Schau hier nach: {where}"


def _made_of(case: Case, name: str) -> Builtin:
    block = breakdown_block(case, name)
    return Builtin(origin_text(case, name, names=False), short=SHORT_SUM, blocks=[block] if block else [])


def _try(case: Case, pattern: str, message: str) -> Builtin | None:
    """A slider for the question; without a result, or if other answers come first, what is missing."""
    keys = case.keys_of(pattern)
    if not keys:
        return None
    if case.overview["settlement"] is None:
        return _result(case)
    entry = next(e for e in case.catalogue.entries if e.key == pattern)
    key = next((k for k in keys if can_try(case, k, entry)), None)
    if key is None:
        first, other = keys[0], NEEDS.get(pattern)
        if other is None:
            return Builtin(TRY_NOT_ASKED, steps=[(first, case.label(first))])
        first = f"{first.rpartition('.')[0]}.{other}"
        return Builtin(TRY_NEEDS, steps=[(first, case.label(first))])
    block = try_block(case, key, entry, named(entry, message))
    return Builtin(TRY_IT, blocks=[block]) if block else None


def _open_questions(case: Case) -> Builtin:
    if case.assessment is None:
        return Builtin(NO_PEOPLE)
    keys, refusals = case.open
    if refusals:
        view = refusals[0]
        text = f"{view['title']}. {view['text']} {view['action']}"
        return Builtin(text, steps=[(view["key"], case.label(view["key"]))] if view["key"] else [])
    if not keys:
        return Builtin(NOTHING_MISSING)
    count = "Es fehlt noch eine Angabe" if len(keys) == 1 else f"Es fehlen noch {len(keys)} Angaben"
    more = "" if len(keys) <= MAX_STEPS else " Fang mit diesen an:"
    block = questions_block(case)
    return Builtin(
        f"{count} für dein Ergebnis.{more}",
        steps=[(key, case.label(key)) for key in keys[:MAX_STEPS]],
        # Without the count: the card counts pages, and one page may ask for several answers.
        short="Das brauche ich noch für dein Ergebnis.",
        blocks=[block] if block else [],
    )


def _deadline(case: Case | None, year: int) -> Builtin | None:
    """Whether and until when a return is due; the engine knows the first for a case with enough answers."""
    deadline = filing_deadline(year)
    if deadline is None:
        return None
    mandatory, voluntary = german_date(deadline["mandatory"]), german_date(deadline["voluntary"])
    kind = case.overview["filing_kind"] if case is not None else None
    block = deadline_block(case, year)
    assert block is not None
    over = block["last"]["days"] < 0
    if kind == "mandatory":
        text = (
            f"Nach deinen Angaben musst du für {year} abgeben. "
            f"Der letzte Tag {'war' if over else 'ist'} der {mandatory}."
        )
        source = deadline["mandatory_citation"]
    elif kind == "application":
        text = (
            f"Nach deinen Angaben musst du für {year} nicht abgeben. "
            f"Freiwillig {'ging' if over else 'geht'} es bis zum {voluntary}."
        )
        source = deadline["voluntary_citation"]
    else:
        text = (
            f"{DEPENDS} "
            f"Musst du für {year} abgeben, {'war' if over else 'ist'} der {mandatory} der letzte Tag. "
            f"Freiwillig geht es bis zum {voluntary}."
        )
        source = deadline["mandatory_citation"]
    short = SHORT_DEPENDS
    if block["must"] is not None:
        free = SHORT_NEED_NOT_OVER if over else SHORT_NEED_NOT
        short = (SHORT_MUST if block["must"] else free).format(year=year)
    return Builtin(f"{text}\nRechtsgrundlage: {source}", short=short, blocks=[block])


def _result(case: Case) -> Builtin:
    settlement = case.overview["settlement"]
    if settlement is None:
        missing = _open_questions(case)
        return Builtin(
            f"{NO_RESULT} {missing.text}",
            steps=missing.steps,
            short=f"{NO_RESULT} {missing.short}" if missing.blocks else "",
            blocks=missing.blocks,
        )
    lines = [
        f"Nach dem jetzigen Stand: {balance_text(Euro(settlement['balance']))}.",
        f"Deine Steuer für das Jahr ist {euro(settlement['tax'])}. "
        f"Schon gezahlt sind {euro(settlement['paid'])}.",
    ]
    levers = case.overview["deductions"][:MAX_LEVERS]
    if levers:
        lines.append("Diese Abzüge zählen bei dir am meisten:")
        lines += [f"- {item['label']}: {euro(item['amount'])}".replace("\u00ad", "") for item in levers]
    block = result_block(case)
    return Builtin("\n".join(lines), short=SHORT_RESULT, blocks=[block] if block else [])
