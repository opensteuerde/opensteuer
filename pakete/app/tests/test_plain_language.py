"""Rules of docs/app/plain-language.md that a machine can check."""

from __future__ import annotations

import re
from collections.abc import Iterator

import pytest
from opensteuer_app.catalogue import Catalogue, available_years, load_catalogue

# Words of tax offices. Quoted words are allowed: they are printed on the paper the person looks at.
TERMS = re.compile(
    r"bemessungsgrundlage|werbungskosten|sonderausgabe|außergewöhnliche belastung|vorsorgeaufw|einkünfte|"
    r"abzugsfähig|absetzbar|steuerpflicht|veranlag|maßgeblich|pauschal versteuert|entfernungspauschale|"
    r"abschreibung|anrechenbar|arbeitsverhältnis|zu versteuernd|tätigkeitsstätte|progression|gewinneinkünfte|"
    r"hinzurechn|festgesetzt|festsetzung|unentgeltlich|entgeltlich|anteilig|kalendermonat|veräußer|"
    r"aufwendung|bezüge|zufluss|zugeflossen|ansetzen|geltend machen|erwerbsmindernd|inanspruchnahme|"
    r"\bafa\b|§|\bgem\.",
    re.IGNORECASE,
)
QUOTED = re.compile(r"„[^“]*“")
QUESTION, HINT, LABEL, SENTENCE_WORDS, SENTENCES = 95, 100, 40, 20, 3


def _plain(text: str | None) -> str:
    return re.sub(r"\{param:[^}]*\}", "0 Euro", (text or "").replace("\u00ad", "")).strip()


def _terms(text: str) -> list[str]:
    return TERMS.findall(QUOTED.sub("", text))


def _sentences(text: str) -> list[str]:
    # A dot after a digit or a short abbreviation does not end a sentence.
    return [s for s in re.split(r"(?<=[^\d\s]{3}[.!?])\s+|(?<=[“)][.!?])\s+", text) if s]


def _problems(catalogue: Catalogue, group: str) -> Iterator[str]:
    screens = {screen.id for screen in catalogue.screens if screen.group == group}
    for screen in sorted(screens):
        heading = catalogue.screen_texts[screen]
        for text in (heading.title, heading.title_named, heading.intro):
            for term in _terms(_plain(text)):
                yield f"screen {screen}: term {term!r}"
    for topic in catalogue.topics:
        if topic.group != group:
            continue
        shown = catalogue.topic_texts[topic.id]
        for term in _terms(_plain(shown.label)) + _terms(_plain(shown.hint)):
            yield f"tile {topic.id}: term {term!r}"
    for entry in catalogue.entries:
        if entry.screen not in screens:
            continue
        text = catalogue.texts[entry.key]
        for name, value, limit in (
            ("question", text.question, QUESTION),
            ("question_named", text.question_named, QUESTION + 10),
            ("hint", text.hint, HINT),
            ("label", text.label, LABEL),
        ):
            plain = _plain(value)
            if len(plain) > limit:
                yield f"{entry.key} {name}: {len(plain)} characters, at most {limit}"
            for term in _terms(plain):
                yield f"{entry.key} {name}: term {term!r}"
        if not _plain(text.question).endswith("?"):
            yield f"{entry.key} question: is not a question"
        sentences = _sentences(_plain(text.help))
        if len(sentences) > SENTENCES:
            yield f"{entry.key} help: {len(sentences)} sentences, at most {SENTENCES}"
        for sentence in sentences:
            if len(sentence.split()) > SENTENCE_WORDS:
                yield f"{entry.key} help: {len(sentence.split())} words in {sentence[:40]!r}"


GROUPS = sorted({screen.group for screen in load_catalogue(available_years()[0]).screens})


@pytest.mark.parametrize("year", available_years())
@pytest.mark.parametrize("group", GROUPS)
def test_texts_are_plain(year: int, group: str) -> None:
    assert list(_problems(load_catalogue(year), group)) == []


@pytest.mark.parametrize("year", available_years())
def test_rare_questions_are_optional_and_steps_stay_short(year: int) -> None:
    catalogue = load_catalogue(year)
    assert [entry.key for entry in catalogue.entries if entry.rare and entry.required is True] == []
    crowded = {}
    for screen in catalogue.screens:
        always = [
            e for e in catalogue.entries if e.screen == screen.id and not e.rare and e.required is False
        ]
        if len(always) > 4 and not screen.id.startswith("cert_"):
            crowded[screen.id] = len(always)
    assert crowded == {}
