"""Short checked answers to what people ask around their return (catalogue/de/guides.yaml), found by topic.

A guide answers only if all words of one of its lines occur in the same sentence. So a question without one is
left to the search or to "I don't know", instead of getting a text that only shares a word with it. Dialect,
small typos and compounds are evened out before.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

from steuerkern.yaml_loader import load_file

from opensteuer_app.assist.knowledge import Passage, index_of, stem, words_of
from opensteuer_app.explanations import filled
from opensteuer_app.rule_data import current, per_data_set

__all__ = [
    "Guide",
    "Steps",
    "cited",
    "guides_of",
    "matching",
    "plain",
    "sentences_of",
    "source_url",
    "surely",
]

MAX_GUIDES = 3
_LAWS = {"EStG": "estg", "EStDV": "estdv_1955", "AO": "ao_1977", "UStG": "ustg_1980", "StBerG": "stberg"}
# "Arbeitslosengeld" has nothing to do with the way to work.
_OTHER_WORD = {"arbeit": ("los", "geb", "nehm", "lohn"), "steuer": ("klass", "numm", "berat")}
# Short words that are found in a compound all the same.
_SHORT_PARTS = frozenset({"kita"})
# Words nearly every question around taxes has: two guides may share them and still answer different things.
_COMMON_TEXT = (
    "steuer steuererklaerung absetzen absetze absetzbar angeben eintragen geld kosten was wie wann muss "
    "kann ich nicht abgeben abgebe jahr bekomme finanzamt bezahlt bezahlen zahlen viel "
)
_COMMON = frozenset(_COMMON_TEXT.split())


@dataclass(frozen=True)
class Steps:
    title: str
    items: tuple[str, ...]
    ordered: bool = False


@dataclass(frozen=True)
class _Line:
    """All of `needed` have to occur, each in one of its forms, and none of `without`."""

    needed: tuple[tuple[str, ...], ...]
    without: tuple[str, ...]


@dataclass(frozen=True)
class Guide:
    id: str
    title: str
    text: str
    # None: nothing about tax law.
    law: str | None
    source: str | None
    steps: Steps | None
    # The pattern of a question of the catalogue.
    open: str | None
    next: tuple[str, ...]
    lines: tuple[_Line, ...]
    # The whole answer, whatever else the message asks.
    alone: bool


# -- words --------------------------------------------------------------------------------------------------


def _folded(text: str) -> str:
    text = text.lower()
    for umlaut, plain_letter in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(umlaut, plain_letter)
    return text


@per_data_set
def _everyday() -> tuple[tuple[re.Pattern[str], str], ...]:
    raw = _file().get("everyday", {})
    return tuple(
        (re.compile(rf"(?<![a-z0-9])(?:{'|'.join(map(re.escape, words))})(?![a-z0-9])"), plain_word)
        for plain_word, words in raw.items()
    )


def plain(text: str) -> str:
    """The message in lower case without umlauts, with everyday and dialect words in their usual form."""
    text = _folded(text)
    for pattern, word in _everyday():
        text = pattern.sub(word, text)
    return text


def sentences_of(text: str) -> list[str]:
    """Parts at sentence ends; "1.200 €", "Nr. 4" and "z. B." are no end."""
    return [part for part in re.split(r"(?<=[a-z0-9€%)][.!?])\s+(?=[A-ZÄÖÜ])|(?<=[!?])\s+|\n+", text) if part]


def _core(word: str) -> str:
    return stem(re.sub(r"(.)\1", r"\1", word))


def _close(a: str, b: str) -> bool:
    """One slip of the finger, two in long words; the first letter is right."""
    if a[:1] != b[:1] or abs(len(a) - len(b)) > 2 or min(len(a), len(b)) < 5:
        return False
    allowed = 2 if min(len(a), len(b)) >= 9 else 1
    before = list(range(len(b) + 1))
    older: list[int] = []
    for i, x in enumerate(a, 1):
        row = [i]
        for j, y in enumerate(b, 1):
            best = min(before[j] + 1, row[j - 1] + 1, before[j - 1] + (x != y))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                best = min(best, older[j - 2] + 1)
            row.append(best)
        older, before = before, row
    return before[-1] <= allowed


@per_data_set
def _vocabulary(year: int) -> frozenset[str]:
    """Words of the program's own texts: none of them is a typo."""
    passages = index_of(year).passages
    return frozenset(_core(word) for p in passages for word in words_of(f"{p.title} {p.body} {p.also}"))


def _same(wanted: str, word: str, known: frozenset[str]) -> bool:
    a, b = _core(wanted), _core(word)
    if a == b:
        return True
    # With its ending: "arbeitslos" is no part of "Arbeitslohn".
    whole, full = (re.sub(r"(.)\1", r"\1", w) for w in (wanted, word))
    if wanted.isdigit() or word.isdigit():
        return False
    if len(whole) >= 5 or whole in _SHORT_PARTS:
        rest = full.removeprefix(whole)
        if rest != full:
            return not rest.startswith(_OTHER_WORD.get(whole, ("\0",)))
        if full.endswith(whole):
            return True
    return b not in known and _close(a, b)


def _words(text: str) -> list[str]:
    found = []
    for word in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text):
        found.append(word.replace("-", ""))
        if "-" in word:
            found += word.split("-")
    return found


# -- guides -------------------------------------------------------------------------------------------------


def _file() -> Mapping[str, Any]:
    # A rule package from before the guides has none.
    path = current().catalogue.joinpath("de", "guides.yaml")
    return load_file(path) if path.is_file() else {}


def _line(text: str) -> _Line:
    parts = text.split()
    return _Line(
        tuple(
            tuple(_folded(form).replace("-", "") for form in part.split("|"))
            for part in parts
            if not part.startswith("-")
        ),
        tuple(_folded(part[1:]).replace("-", "") for part in parts if part.startswith("-")),
    )


@per_data_set
def guides_of(year: int) -> Mapping[str, Guide]:
    """The guides of a tax year with the values of that year."""
    found = {}
    for name, raw in _file().get("guides", {}).items():
        if not int(raw.get("from", year)) <= year <= int(raw.get("until", year)):
            continue
        steps = raw.get("steps")
        found[name] = Guide(
            id=name,
            title=raw["title"],
            text=filled(year, raw["text"]),
            law=raw.get("law"),
            source=raw.get("source"),
            steps=Steps(steps["title"], tuple(steps["items"]), bool(steps.get("ordered"))) if steps else None,
            open=raw.get("open"),
            next=tuple(raw.get("next", ())),
            lines=tuple(_line(str(line)) for line in raw["words"]),
            alone=bool(raw.get("alone")),
        )
    return found


def _hit(line: _Line, words: list[str], known: frozenset[str]) -> frozenset[str] | None:
    """The words of the message that the line found."""
    hits = set()
    for forms in line.needed:
        word = next((w for w in words if any(_same(form, w, known) for form in forms)), None)
        if word is None:
            return None
        hits.add(word)
    if any(_same(form, word, known) for form in line.without for word in words):
        return None
    return frozenset(hits)


def matching(message: str, year: int, near: bool = False) -> list[Guide]:
    """The guides of the message, the closest first; several only if each has its own words.

    `near`: only words that stand in one sentence.
    """
    parts = [_words(plain(sentence)) for sentence in sentences_of(message)]
    known = _vocabulary(year)
    everything = [word for words in parts for word in words]
    found: list[tuple[int, int, frozenset[str], Guide]] = []
    wider = [] if near else [[a + b for a, b in pairwise(parts)], [everything]]
    for places in (parts, *wider):
        for guide in guides_of(year).values():
            best = max(
                (
                    (len(line.needed), sum(map(len, hit)), hit)
                    for words in places
                    for line in guide.lines
                    if (hit := _hit(line, words, known)) is not None
                ),
                key=lambda item: item[:2],
                default=None,
            )
            if best is not None:
                found.append((*best, guide))
        # Words far apart only count if nothing stands close together.
        if found:
            break
    found.sort(key=lambda item: item[:2], reverse=True)
    alone = next((guide for *_, guide in found if guide.alone), None)
    if alone is not None:
        return [alone]
    chosen: list[Guide] = []
    used: set[str] = set()
    for _, _, hit, guide in found:
        own = hit - _COMMON
        if chosen and (not own or own & used):
            continue
        chosen.append(guide)
        used |= hit
    return chosen[:MAX_GUIDES]


# Say nothing about what a question is about.
_GENERAL_TEXT = (
    "absetzen absetze absetzbar angeben angabe steuer steuern geld bekommen bekomme eintragen eintrage "
    "finanzamt kosten jahr jahre euro steuererklaerung zaehlt zaehlen zahlen zahle bezahlt bezahlen "
    "gezahlt geben gibt machen mache gemacht brauche brauchen sagen sage moeglich frage fragen wissen "
    "erklaeren bitte gerade sowas etwas dafuer davon dazu darueber trotzdem wegen waere wuerde sollte "
    "muessen muesste stehen stimmt genau arbeit monat tag tage raus zurueck einfach lohnt bringt bringen "
    "betrag wert hoehe anderes alles "
)
_GENERAL = frozenset(stem(word) for word in _GENERAL_TEXT.split())


def surely(query: str, found: Iterable[Passage], year: int) -> list[Passage]:
    """Only passages that are about the same thing: they have the telling words of the question, and one of
    them in the title. A shared "Kosten" or "Monat" is no answer."""
    known = _vocabulary(year)
    telling = list(
        dict.fromkeys(w for w in words_of(plain(query)) if stem(w) not in _GENERAL and not w.isdigit())
    )
    if not telling:
        return []
    kept = []
    for passage in found:
        title = words_of(f"{passage.title} {passage.also}")
        body = words_of(passage.body)
        named = [w for w in telling if any(_same(w, t, known) or _same(t, w, known) for t in title)]
        said = [w for w in telling if w in named or any(_same(w, t, known) for t in body)]
        if named and len(said) == len(telling):
            kept.append(passage)
    return kept


def cited(law: str) -> Iterable[tuple[str, str]]:
    """The paragraphs of "§ 20 Abs. 9, § 43 Abs. 5 EStG" with the short name of their law."""
    rest = law
    name = ""
    found = []
    for part in reversed(re.split(r"(?=§)", rest)):
        if (match := re.search(r"\b(EStG|EStDV|AO|UStG|StBerG)\b", part)) is not None:
            name = match[1]
        if name and (number := re.match(r"§ ?(\d+[a-z]?)", part)):
            found.append((number[1], name))
    return reversed(found)


def source_url(citation: str) -> str | None:
    """The official page of the first paragraph."""
    number, law = next(iter(cited(citation)), ("", ""))
    return f"https://www.gesetze-im-internet.de/{_LAWS[law]}/__{number}.html" if number else None
