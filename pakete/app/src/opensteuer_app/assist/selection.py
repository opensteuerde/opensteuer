"""What the small model of the device gets to read: what fits a question, the best first."""

from __future__ import annotations

import re
from dataclasses import dataclass

from opensteuer_app.assist.case import Case
from opensteuer_app.assist.grounding import Source
from opensteuer_app.assist.knowledge import Index, Passage, stem, words_of
from opensteuer_app.assist.naming import everyday_of
from opensteuer_app.assist.told import OpenQuestion

__all__ = ["Chosen", "open_question", "questions_on_screen", "sources_for"]

MAX_EXPLANATIONS = 5
MAX_QUESTIONS = 2
MAX_FORM_LINES = 3
MAX_ANSWERS = 6
# No reasons of the app for refusing a case: "Deutschland besteuert diesen Lohn" holds for that case alone.
_EXPLAINS = ("term", "parameter", "section", "node", "tip")
_FORM = re.compile(r"formular|zeile|anlage|vordruck|elster|kennzahl", re.IGNORECASE)
_OWN = re.compile(r"\bmein|\bbei mir\b|\bich\b.*\b(?:eingetragen|angegeben|eingegeben)\b", re.IGNORECASE)
_FROM_YEAR = re.compile(
    r"\bab (?:dem )?(?:(?:steuer)?jahr |1\. januar |januar |01\.01\.)?(20\d\d)\b", re.IGNORECASE
)
_GENERAL = frozenset(
    stem(word) for word in words_of("angabe betrag steuer steuererklärung jahr wert höhe zeile")
)


@dataclass(frozen=True)
class Chosen:
    source: Source
    # None: an answer of the person.
    passage: Passage | None


def sources_for(
    index: Index, year: int, query: str, pinned: list[Passage], case: Case | None
) -> list[Chosen]:
    """Only what was checked at the law: a small model does not pass a "worth checking" on."""
    explains = index.search(query, MAX_EXPLANATIONS, _EXPLAINS)
    asks = index.search(query, MAX_QUESTIONS, ("question",))
    forms = index.search(query, MAX_FORM_LINES, ("form",)) if _FORM.search(query) else []
    found = [*pinned, *forms, *explains[:3], *asks, *explains[3:]]
    chosen = [
        Chosen(_source(p, query, p in pinned), p)
        for p in dict.fromkeys(found)
        if p.checked and not _later(p, year) and (p in pinned or not _own_condition(p))
    ]
    if case is not None and _OWN.search(query):
        wanted = {stem(word) for word in words_of(query)} - _GENERAL
        lines = [
            f"{answer.label}: {answer.value}."
            for answer in case.answers()
            if any(_alike(a, stem(b)) for a in wanted for b in words_of(answer.label))
        ]
        if lines:
            chosen.insert(0, Chosen(Source("Das hast du eingetragen", "\n".join(lines[:MAX_ANSWERS])), None))
    return chosen


def _alike(a: str, b: str) -> bool:
    """ "Bruttolohn" is meant by "Bruttoarbeitslohn"."""
    shorter = min(len(a), len(b))
    return a == b or (shorter >= 4 and (a in b or b in a)) or (shorter >= 6 and a[:6] == b[:6])


def _later(passage: Passage, year: int) -> bool:
    """Whether a text gives an amount that only a later year has."""
    named = _FROM_YEAR.findall(f"{passage.title} {passage.body}")
    return any(int(later) > year for later in named)


def _own_condition(passage: Passage) -> bool:
    """The hint of a yes-or-no question says when to answer yes. Read alone, "Du musst vor 2005 viel
    eingezahlt haben" sounds like a rule for every pension."""
    return passage.kind == "question" and not re.match(r"W[a-zäöü]+ ", passage.title)


def _source(passage: Passage, query: str, on_screen: bool) -> Source:
    lines = passage.body.split("\n")
    if passage.kind == "question":
        # Where to find the birth date is no answer to where the tax ID stands.
        same = on_screen or {stem(w) for w in words_of(query)} & {stem(w) for w in words_of(passage.title)}
        left_out = tuple(
            start
            for start, wanted in (
                ("Wo du das findest: ", same),
                ("Im Formular: ", same and _FORM.search(query)),
            )
            if not wanted
        )
        kept = [line for line in lines if not line.startswith(left_out)]
        body = "\n".join(kept).replace("Wo du das findest: ", "Das findest du hier: ")
        return Source(passage.title, body, passage.citation, hint=not on_screen)
    if passage.kind == "term" and len(lines) == 3 and re.search(r"\d", lines[1]):
        # Without the example in the middle: its made-up amounts would look like values of the law.
        return Source(passage.title, f"{lines[0]}\n{lines[2]}", passage.citation)
    if passage.kind == "parameter":
        # The model copies whole lines, and "Wert für 2025: 840 €" does not say what it is the value of.
        body = re.sub(r"^Wert für \d{4}: ", f"{passage.title}: ", passage.body)
        return Source(passage.title, body, passage.citation)
    if passage.kind == "tip":
        # "Wann: Du bist Mieter" is a condition; the model turns it into a statement about the person.
        body = "\n".join(line for line in lines if not line.startswith("Wann: "))
        return Source(passage.title, body, passage.citation, alone=True)
    return Source(passage.title, passage.body, passage.citation)


def open_question(case: Case, key: str) -> OpenQuestion | None:
    """The question with this key in its words, None if the catalogue has none."""
    found = case.catalogue.match(key)
    if found is None:
        return None
    text = case.catalogue.texts[found.entry.key]
    number = found.groups.get("n", "")
    return OpenQuestion(
        key,
        found.entry.type,
        text.label.replace("\u00ad", "").replace("{n}", number),
        text.question.replace("\u00ad", "").replace("{n}", number),
        text.hint or "",
        tuple((value, name.replace("\u00ad", "")) for value, name in text.options.items()),
        everyday_of(found.entry.key),
    )


def questions_on_screen(case: Case, key: str) -> list[OpenQuestion]:
    """The questions that stand on one screen with `key`, about the same person, employer or child."""
    found = case.catalogue.match(key)
    if found is None:
        return []
    questions = []
    for entry in case.catalogue.entries:
        names = set(re.findall(r"\{(\w+)\}", entry.key))
        if (
            entry.screen != found.entry.screen
            or entry.entity != found.entry.entity
            or names - set(found.groups)
        ):
            continue
        concrete = re.sub(r"\{(\w+)\}", lambda name: found.groups[name[1]], entry.key)
        question = open_question(case, concrete)
        if question is not None:
            questions.append(question)
    # The question somebody looks at first, then those that few people need last.
    rare = {entry.key for entry in case.catalogue.entries if entry.rare}
    questions.sort(key=lambda q: (q.key != key, (m := case.catalogue.match(q.key)) and m.entry.key in rare))
    return questions
