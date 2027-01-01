"""The tax law on the device: the official text of a section for a year, and a search for everyday words.

`law/library.json.gz` holds the texts and a ready index; scripts/law_library makes it from official
sources (docs/app/e10-law-library.md). It is read at the first question. In the browser edition it is a file
of its own and may be missing; then nothing is found and nothing fails.

The library only quotes. Nothing here goes into a calculation, and no amount here counts as the value of a
year: those come from the rule files. Where no source proves a wording for the asked year, a section comes
without its text.
"""

from __future__ import annotations

import gzip
import itertools
import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from steuerkern.yaml_loader import load_file

__all__ = ["Section", "cited", "create_router", "index_of", "search", "section"]

Kind = Literal["law", "guideline", "letter", "decision"]

FORMAT = 1
CUT = "[…]"
_FILE = Path(__file__).resolve().parent.joinpath("law", "library.json.gz")
_WORDS = _FILE.with_name("everyday-words.yaml")

NOT_PROVEN = "Den Wortlaut für {year} haben wir nicht. Der Link führt zur Fassung von {other}."
CHANGED = "Bei […] weichen zwei amtliche Fassungen für {year} voneinander ab. Schau im Original nach."
NO_TEXT_YET = "Der Wortlaut für {year} ist noch nicht dabei. Der Link führt zur Fassung von {other}."


@dataclass(frozen=True)
class Section:
    """A passage of an official text. `text` and `excerpt` are verbatim; cuts are marked with "[…]"."""

    id: str
    law: str
    paragraph: str
    title: str
    text: str
    citation: str
    url: str
    # Day of the version the text comes from.
    as_of: str
    kind: Kind
    excerpt: str
    excerpt_citation: str
    # Whether a source proves this wording for the asked year. If not, `text` and `excerpt` are empty.
    same_year: bool
    note: str


# -- words --------------------------------------------------------------------------------------------------

_STOPWORDS = frozenset(
    re.findall(
        r"[a-z]+",
        """
        aber alle allem allen aller alles als also am an andere anderen anderer auch auf aus bei
        beim bekomme bekommen bin bis bist bitte brauche da dabei dadurch damit dann darf darum das
        dass davon dazu dem den denn der deren des dessen die dies diese diesem diesen dieser dieses
        dir doch du duerfen durch ein eine einem einen einer eines er es etwas eure fuer gehoert
        geht gelten gibt gilt habe haben hast hat heisst hier hoch ich ihm ihn ihnen ihr ihre ihrem
        ihren ihrer im in ins ist ja jede jedem jeden jeder jedes kann kannst kein keine keinen
        koennen macht mal man mein meine meinem meinen meiner meines mich mir mit mittels muss
        muessen nach nicht noch nur ob oder ohne sein seine seinem seinen seiner seit sich sie sind
        so sofern soll sollen soweit sowie steht ueber um und uns unser unsere unter viel vom von
        vor wann war waren warum was weil welche welcher welches wem wen wenn wer werde werden wie
        wieviel wieso will wir wird wo wofuer wohin wurde wurden zu zum zur zwar absatz abs satz
        nummer nr buchstabe sinne steuer steuern steuerlich absetzen absetzbar abziehen angeben
        """,
    )
)
_SUFFIXES = ("ungen", "ung", "en", "er", "es", "em", "e", "n", "s")
_LINKS = ("", "s", "es", "n", "en", "e")
_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def _every_word(text: str) -> list[str]:
    return [word for word in re.findall(r"[a-z]+|\d+", text.lower().translate(_UMLAUTS)) if len(word) > 1]


def words_of(text: str) -> list[str]:
    return [word for word in _every_word(text) if word not in _STOPWORDS]


@cache
def stem(word: str) -> str:
    for suffix in _SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word.removesuffix(suffix)
    return word


def parts_of(word: str, known: Mapping[str, object] | set[str]) -> tuple[str, ...]:
    """Stems of the parts of a compound, or nothing: "handwerkerkosten" -> kost, handwerk."""
    if len(word) < 8:
        return ()
    for cut in range(4, len(word) - 3):
        right = stem(word[cut:])
        if right not in known:
            continue
        for link in _LINKS:
            left = word[:cut].removesuffix(link) if link else word[:cut]
            if len(left) < 4 or (link and not word[:cut].endswith(link)):
                continue
            if stem(left) in known:
                return stem(left), right, *parts_of(word[cut:], known)
    return ()


# -- units: what is found and quoted ------------------------------------------------------------------------


@dataclass(frozen=True)
class Unit:
    """A piece of one version of a document: lines `start` to `end`, below the lines of `head`."""

    document: int
    version: int
    start: int
    end: int
    head: tuple[int, int] = (0, 0)
    clause: str = ""
    number: str = ""
    heading: str = ""
    years: frozenset[str] = frozenset()


def lines_of(document: dict[str, Any], version: int) -> list[str]:
    """A version names the runs of the lines it is made of: start and end, start and end, …"""
    places = document["versions"][version]["text"]
    return [
        line
        for start, end in zip(places[::2], places[1::2], strict=True)
        for line in document["lines"][start:end]
    ]


_CLAUSE = re.compile(r"\((\d+[a-z]*)\) ")
_NUMBER = re.compile(r"\t+(\d+[a-z]*)\. ")
_MARGIN = re.compile(r"\t*Rz\. (\d+[a-z]*(?:\.\d+)*) ")
_SUPERSCRIPTS = "⁰¹²³⁴⁵⁶⁷⁸⁹"
_SENTENCE = re.compile(f"[{_SUPERSCRIPTS}]+")
# A paragraph of the law longer than this is taken apart at its numbers.
_LONG = 900


def _law_units(document: int, version: int, lines: list[str]) -> Iterator[Unit]:
    starts = [n for n, line in enumerate(lines) if _CLAUSE.match(line)]
    if not starts or starts[0] > 0:
        starts.insert(0, 0)
    for start, end in zip(starts, [*starts[1:], len(lines)], strict=True):
        clause = _CLAUSE.match(lines[start])
        name = clause[1] if clause else ""
        numbers = [n for n in range(start, end) if _NUMBER.match(lines[n])]
        if len(numbers) < 2 or sum(len(line) for line in lines[start:end]) < _LONG:
            yield Unit(document, version, start, end, clause=name)
            continue
        # A paragraph again on the outermost level, after the numbers, belongs to the whole.
        rest = [n for n in range(numbers[0], end) if not lines[n].startswith("\t")]
        borders = sorted({*numbers, *rest, end})
        if numbers[0] > start:
            yield Unit(document, version, start, numbers[0], clause=name)
        intro = (start, numbers[0])
        for first, last in itertools.pairwise(borders):
            number = _NUMBER.match(lines[first])
            if number:
                # The numbers may begin anew after a sentence in between; then that sentence is their head.
                yield Unit(document, version, first, last, intro, name, number[1])
            else:
                yield Unit(document, version, first, last, clause=name)
                intro = (first, last)


def _other_units(document: int, version: int, lines: list[str]) -> Iterator[Unit]:
    heading, start = "", 0
    for number, line in enumerate([*lines, "# "]):
        opens = line.startswith("# ") or _CLAUSE.match(line) or _MARGIN.match(line)
        if not opens:
            continue
        if any(text != CUT for text in lines[start:number]):
            clause = _CLAUSE.match(lines[start]) or _MARGIN.match(lines[start])
            yield Unit(document, version, start, number, clause=clause[1] if clause else "", heading=heading)
        if line.startswith("# "):
            heading, start = line[2:], number + 1
        else:
            start = number


def _split(number: int, version: int, document: dict[str, Any]) -> list[Unit]:
    split = _law_units if document["kind"] == "law" else _other_units
    return [unit for unit in split(number, version, lines_of(document, version)) if unit.start < unit.end]


def units_of(documents: list[dict[str, Any]]) -> list[Unit]:
    """A unit that several versions share is there once, with the years of all of them."""
    found: dict[tuple[Any, ...], Unit] = {}
    for number, document in enumerate(documents):
        for version, content in enumerate(document["versions"]):
            lines = lines_of(document, version)
            for unit in _split(number, version, document):
                key = (
                    number,
                    unit.clause,
                    unit.number,
                    unit.heading,
                    *lines[slice(*unit.head)],
                    *lines[unit.start : unit.end],
                )
                known = found.get(key, unit)
                found[key] = replace(known, years=known.years | content["years"].keys())
    return list(found.values())


# -- index --------------------------------------------------------------------------------------------------

# How often a word counts: in the heading, in the text, as a part of a compound in the text.
_IN_TITLE, _IN_TEXT, _IN_PART = 12, 4, 2
# Postings are strings: for each unit the distance to the one before and the weight of the word, as
# characters.
_SHIFT = 35


def _unit_words(unit: Unit, document: dict[str, Any]) -> tuple[list[str], list[str]]:
    lines = lines_of(document, unit.version)
    return words_of(f"{document['title']} {unit.heading}"), words_of(" ".join(lines[unit.start : unit.end]))


def index_of(documents: list[dict[str, Any]]) -> dict[str, Any]:
    """Made once by scripts/law_library/build.py, as it would take seconds on a phone."""
    units = units_of(documents)
    texts = [_unit_words(unit, documents[unit.document]) for unit in units]
    counted = Counter(name for title, body in texts for name in {stem(word) for word in (*title, *body)})
    known = {name for name, often in counted.items() if often > 2 and len(name) >= 4 and name.isalpha()}
    split: dict[str, tuple[str, ...]] = {}
    postings: dict[str, list[str]] = defaultdict(list)
    last: dict[str, int] = defaultdict(int)
    for number, (title, body) in enumerate(texts):
        weights: Counter[str] = Counter()
        for words, weight in ((title, _IN_TITLE), (body, _IN_TEXT)):
            for word in words:
                weights[stem(word)] += weight
                if word not in split:
                    split[word] = parts_of(word, known)
                for part in split[word]:
                    weights[part] += weight * _IN_PART // _IN_TEXT
        for name, weight in weights.items():
            postings[name].append(chr(number - last[name] + _SHIFT) + chr(min(weight, 2000) + _SHIFT))
            last[name] = number
    return {
        "lengths": [len(title) + len(body) for title, body in texts],
        "postings": {name: "".join(found) for name, found in sorted(postings.items())},
    }


@dataclass
class _Library:
    years: tuple[int, ...]
    documents: list[dict[str, Any]]
    lengths: list[int]
    postings: dict[str, str]
    units: list[Unit] = field(init=False)
    names: dict[tuple[str, str], int] = field(init=False)
    entries: list[tuple[frozenset[str], list[tuple[str, int]], list[str]]] = field(init=False)
    lines: dict[tuple[int, int], list[str]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.units = units_of(self.documents)
        self.names = {
            (_short(document["law"]), document["number"]): number
            for number, document in enumerate(self.documents)
            if document["kind"] == "law"
        }
        self.entries = []
        for entry in load_file(_WORDS)["words"]:
            sections = [
                (target, self.names[key])
                for target in entry.get("law", ())
                if (key := _key(target)) in self.names
            ]
            for say in entry["say"]:
                self.entries.append(
                    (frozenset(stem(word) for word in _every_word(say)), sections, entry.get("words", []))
                )

    def text(self, document: int, version: int) -> list[str]:
        key = (document, version)
        if key not in self.lines:
            self.lines[key] = lines_of(self.documents[document], version)
        return self.lines[key]


_kept: _Library | None = None


def loaded() -> _Library | None:
    """Read once. Not remembered while the file is missing, because it can still arrive."""
    global _kept
    if _kept is None and _FILE.is_file():
        content = json.loads(gzip.decompress(_FILE.read_bytes()), parse_float=Decimal)
        if content["format"] != FORMAT:
            return None
        _kept = _Library(tuple(content["years"]), content["documents"], **content["index"])
    return _kept


# -- search -------------------------------------------------------------------------------------------------

_ONE = 1000
# BM25 with k1 = 1.2 and b = 0.5, in thousandths: floats are banned in this package (scripts/pruefe-geld.py).
_K1, _B = 1200, 500
_PRIOR: Mapping[str, int] = {"law": 100, "guideline": 72, "letter": 66, "decision": 62}
_SIMILAR = 600


def _rarity(library: _Library, count: int) -> int:
    share = Decimal(2 * len(library.units) + 2).ln() - Decimal(2 * count + 1).ln()
    return int(share * _ONE)


def _trigrams(word: str) -> set[str]:
    padded = f"  {word} "
    return {padded[i : i + 3] for i in range(len(padded) - 2)}


def _similar(library: _Library, name: str) -> list[str]:
    """Known words that differ by a typo; only asked for words nothing contains."""
    if len(name) < 5 or not name.isalpha():
        return []
    grams, found = _trigrams(name), []
    everyday = {word for say, _, _ in library.entries for word in say}
    for other in (*library.postings, *everyday):
        if abs(len(other) - len(name)) > 2 or len(other) < 5:
            continue
        others = _trigrams(other)
        shared = 2 * _ONE * len(grams & others) // (len(grams) + len(others))
        if shared >= _SIMILAR:
            found.append((shared, other))
    return [other for _, other in sorted(found, reverse=True)[:2]]


@dataclass
class _Question:
    """One group of weighted stems for each word, and the sections the table of everyday words names."""

    groups: list[dict[str, int]]
    sections: dict[int, tuple[int, str]]


def _understand(library: _Library, text: str) -> _Question:
    words = list(dict.fromkeys(words_of(text)))
    # "Bis wann" tells a deadline from a duty, so the table hears the small words that the search leaves out.
    groups, spoken = [], {stem(word) for word in _every_word(text)}
    heard = set(spoken)
    everyday = {word for say, _, _ in library.entries for word in say}
    for word in words:
        name = stem(word)
        group = {name: 10}
        for part in parts_of(word, library.postings):
            group.setdefault(part, 5)
        if name not in library.postings and name not in everyday:
            for other in _similar(library, name):
                group.setdefault(other, 8)
        groups.append(group)
        heard |= group.keys()
    sections: dict[int, tuple[int, str]] = {}
    for say, targets, also in library.entries:
        if not say or not say <= heard:
            continue
        # What is said more exactly counts more: "Zweitwohnung Studium" before "Zweitwohnung".
        weight = len(say) * 10 - len(say - spoken)
        for place, (target, document) in enumerate(targets):
            if weight - place > sections.get(document, (0, ""))[0]:
                sections[document] = (weight - place, target)
        for word in also:
            groups.append({stem(part): 7 for part in words_of(word)})
    return _Question(groups, sections)


def _decoded(postings: str) -> Iterator[tuple[int, int]]:
    number = 0
    for place in range(0, len(postings), 2):
        number += ord(postings[place]) - _SHIFT
        yield number, ord(postings[place + 1]) - _SHIFT


def _found(library: _Library, question: _Question, year: int) -> list[int]:
    """Units of this year, best first, at most one of each document."""
    average = max(sum(library.lengths) // max(len(library.lengths), 1), 1)
    scores: dict[int, int] = defaultdict(int)
    for group in question.groups:
        best: dict[int, int] = {}
        for name, weight in group.items():
            postings = library.postings.get(name, "")
            rarity = _rarity(library, len(postings) // 2)
            for number, count in _decoded(postings):
                often = count * _ONE // _IN_TEXT
                norm = _K1 * (_ONE - _B + _B * library.lengths[number] // average) // _ONE
                score = weight * rarity * often // (often + norm)
                if score > best.get(number, 0):
                    best[number] = score
        for number, score in best.items():
            scores[number] += score
    top: dict[int, tuple[int, int]] = {}
    for number, unit in enumerate(library.units):
        document = library.documents[unit.document]
        named = question.sections.get(unit.document)
        if (not named and number not in scores) or str(year) not in unit.years:
            continue
        score = scores.get(number, 0) * _PRIOR[document["kind"]]
        if named:
            weight, target = named
            # The table of everyday words decides which section, the words of the question which part of it.
            score += weight * 1_000_000 * (3 if _fits(unit, target) else 2)
        if score > top.get(unit.document, (0, 0))[0]:
            top[unit.document] = (score, number)
    ranked = sorted(top.values(), key=lambda entry: (-entry[0], entry[1]))
    # Only what is close to the best, so that one common word brings no noise.
    return [number for score, number in ranked if 3 * score >= ranked[0][0]]


def search(query: str, year: int, limit: int = 5) -> list[Section]:
    """The passages that fit a question in everyday words, best first.

    The section the question is about comes first even if its wording for the year is not proven, then without
    its text.
    """
    library = loaded()
    if library is None:
        return []
    direct = cited(query, year) if _CITATION.search(query) else None
    question = _understand(library, query)
    names = frozenset(name for group in question.groups for name in group)
    found = []
    for number in _found(library, question, year)[: limit + 1]:
        unit = library.units[number]
        found.append(_quote(library, unit, _place(library, unit), _lines_of(library, unit), year, names))
    if direct is None and question.sections:
        about = library.documents[max(question.sections, key=lambda number: question.sections[number][0])]
        if not any(str(year) in version["years"] for version in about["versions"]):
            direct = _unproven(about, year)
    if direct is not None:
        same = (direct.law, direct.paragraph.split(" ")[0])
        found = [direct, *(hit for hit in found if (hit.law, hit.paragraph.split(" ")[0]) != same)]
    return found[:limit]


# -- quotes -------------------------------------------------------------------------------------------------


def _short(law: str) -> str:
    """ "SolzG 1995" and "solzg" are the same law."""
    return re.sub(r"\s+(19|20)\d\d$", "", law.strip()).lower().replace(" ", "").replace(".", "")


_CITATION = re.compile(
    r"§§?\s*(?P<number>\d+[a-z]*)(?P<inner>(?:\s*(?:,|Abs\.|Absatz|S\.|Satz|Nr\.|Nummer|Buchst\.|Buchstabe|Doppelbuchst\.|Halbsatz|Hs\.)"
    r"\s*[0-9a-z]+)*)[^§;]{0,80}?\b(?P<law>EStG|EStDV|AO|SolzG|BKGG|LStDV|BRKG|UStG|5\.\s*VermBG|WoPG|SvEV|AltZertG)\b"
)


def _key(citation: str) -> tuple[str, str]:
    found = _CITATION.search(citation)
    return (_short(found["law"]), found["number"]) if found else ("", "")


def _inner(text: str) -> tuple[str, str]:
    clause = re.search(r"Abs(?:\.|atz)\s*(\d+[a-z]*)", text)
    number = re.search(r"(?:Nr\.|Nummer)\s*(\d+[a-z]*)", text)
    return clause[1] if clause else "", number[1] if number else ""


def _fits(unit: Unit, citation: str) -> bool:
    clause, number = _inner(citation)
    return (not clause or unit.clause == clause) and (not number or unit.number == number)


def covers(found: Section, citation: str) -> bool:
    """Whether a passage is in the section a citation names, or is that one itself: for measuring the
    search."""
    law, number = _key(citation)
    if not law:
        return found.citation.startswith(citation)
    if (_short(found.law), found.paragraph.split(" ")[0]) != (law, number):
        return False
    clause, _ = _inner(citation)
    return not clause or _inner(found.paragraph)[0] in ("", clause)


def _plain(lines: Iterable[str]) -> str:
    return "\n".join(line.strip("\t").removeprefix("# ") for line in lines)


def _last_sentence(text: str) -> str:
    found = _SENTENCE.findall(text)
    return (
        str(sum(_SUPERSCRIPTS.index(c) * 10**place for place, c in enumerate(reversed(found[-1]))))
        if found
        else ""
    )


def _place(library: _Library, unit: Unit) -> str:
    """ "35a Abs. 2", "9 Abs. 1 Satz 3 Nr. 4"."""
    document = library.documents[unit.document]
    place = document["number"]
    if document["kind"] == "letter":
        return f"Rz. {unit.clause}" if unit.clause else ""
    if unit.clause:
        place += f" Abs. {unit.clause}"
    if unit.number:
        sentence = _last_sentence(" ".join(library.text(unit.document, unit.version)[slice(*unit.head)]))
        place += f" Satz {sentence} Nr. {unit.number}" if sentence else f" Nr. {unit.number}"
    return place


def _cite(document: dict[str, Any], place: str, heading: str, year: int) -> str:
    law = document["law"]
    match document["kind"]:
        case "law":
            return f"§ {place} {law}"
        case "guideline" if law == "AEAO":
            return f"AEAO zu § {document['of']}{place.removeprefix(document['number'])}"
        case "guideline" if law in ("EStH", "LStH"):
            return f"H {place}{f' ({heading})' if heading else ''} {law} {year}"
        case "guideline":
            return f"R {place} {law}"
        case "letter":
            return f"{law}, {place}" if place else law
        case _:
            return f"BFH, {document['head']}"


def _excerpt(lines: list[str], names: frozenset[str]) -> tuple[str, str]:
    """The sentences that fit best, as they stand there, and the number of the first one."""
    pieces: list[str] = []
    for line in lines:
        text = line.strip("\t").removeprefix("# ")
        cuts = [0, *(m.start() for m in _SENTENCE.finditer(text) if m.start() > 8), len(text)]
        pieces += [text[a:b].strip() for a, b in itertools.pairwise(cuts)]
        pieces[-1] += "\n"

    def worth(piece: str) -> int:
        words = {word for word in words_of(piece)}
        hits = {stem(word) for word in words} & names
        hits |= {name for name in names if len(name) > 5 and any(name in word for word in words)}
        return len(hits)

    best = max(range(len(pieces)), key=lambda n: (worth(pieces[n]), -n), default=0)
    first = last = best
    while last + 1 < len(pieces) and sum(map(len, pieces[first : last + 2])) < 420:
        last += 1
    quoted = " ".join(pieces[first : last + 1]).replace("\n ", "\n").strip()
    shortened = len(quoted) > 600
    if shortened:
        quoted = quoted[:560].rsplit(" ", 1)[0]
    before = f"{CUT} " if first else ""
    after = f" {CUT}" if shortened or last + 1 < len(pieces) else ""
    return before + quoted + after, _last_sentence(" ".join(pieces[: first + 1]))


def _lines_of(library: _Library, unit: Unit) -> tuple[list[str], list[str]]:
    """The sentence a number belongs to, and the lines themselves."""
    lines = library.text(unit.document, unit.version)
    return lines[slice(*unit.head)], lines[unit.start : unit.end]


def _quote(
    library: _Library,
    unit: Unit,
    place: str,
    lines: tuple[list[str], list[str]],
    year: int,
    names: frozenset[str],
) -> Section:
    document = library.documents[unit.document]
    content = next(version for version in document["versions"] if str(year) in version["years"])
    url, as_of = content["years"][str(year)]
    head, body = lines
    excerpt, sentence = _excerpt(body, names)
    exact = f"{place} Satz {sentence}" if sentence and document["kind"] in ("law", "guideline") else place
    return Section(
        id="-".join(
            filter(None, (document["id"], *re.findall(r"\d+[a-z]*", place.removeprefix(document["number"]))))
        ),
        law=document["law"],
        paragraph=place,
        title=document["title"] or unit.heading,
        text=_plain([*head, CUT, *body] if head else body),
        citation=_cite(document, place, unit.heading, year),
        url=url,
        as_of=as_of,
        kind=document["kind"],
        excerpt=excerpt,
        excerpt_citation=_cite(document, exact, unit.heading, year),
        same_year=True,
        note=CHANGED.format(year=year) if "changed" in content and any(CUT in line for line in body) else "",
    )


def _unproven(document: dict[str, Any], year: int) -> Section:
    """Only what it is and where it stands: no word of another year, and so no amount of one."""
    other = max(int(y) for version in document["versions"] for y in version["years"])
    url, as_of = next(
        version["years"][str(other)] for version in document["versions"] if str(other) in version["years"]
    )
    citation = _cite(document, document["number"], "", year)
    return Section(
        id=document["id"],
        law=document["law"],
        paragraph=document["number"],
        title=document["title"],
        text="",
        citation=citation,
        url=url,
        as_of=as_of,
        kind=document["kind"],
        excerpt="",
        excerpt_citation=citation,
        same_year=False,
        note=(NO_TEXT_YET if year > other else NOT_PROVEN).format(year=year, other=other),
    )


def section(law: str, paragraph: str, year: int) -> Section | None:
    """A section of a law in the wording of the year, narrowed to "Abs." and "Nr." if they are named."""
    library = loaded()
    number = re.match(r"\s*(?:§\s*)?(\d+[a-z]*)", paragraph)
    if library is None or number is None:
        return None
    place = library.names.get((_short(law), number[1]))
    if place is None:
        return None
    document = library.documents[place]
    version = next((n for n, v in enumerate(document["versions"]) if str(year) in v["years"]), None)
    if version is None:
        return _unproven(document, year)
    units = _split(place, version, document)
    clause, item = _inner(paragraph)
    wanted = [unit for unit in units if _fits(unit, paragraph)]
    if item and wanted:
        return _quote(
            library, wanted[0], _place(library, wanted[0]), _lines_of(library, wanted[0]), year, frozenset()
        )
    # A paragraph that this year does not have is answered with the whole section.
    found = wanted if clause and wanted else units
    whole = Unit(place, version, found[0].start, found[-1].end)
    name = f"{number[1]} Abs. {clause}" if clause and wanted else number[1]
    return _quote(library, whole, name, _lines_of(library, whole), year, frozenset())


def cited(citation: str, year: int) -> Section | None:
    """The first section a citation names: "§ 35a Abs. 5 EStG"."""
    found = _CITATION.search(citation)
    return section(found["law"], found["number"] + found["inner"], year) if found else None


def create_router() -> APIRouter:
    router = APIRouter(prefix="/law", tags=["law"])

    @router.get("/search")
    def read_search(
        q: str = Query(min_length=2, max_length=500), year: int = Query(), limit: int = Query(5, ge=1, le=10)
    ) -> list[Section]:
        return search(q, year, limit)

    @router.get("/section")
    def read_section(citation: str = Query(min_length=3, max_length=200), year: int = Query()) -> Section:
        found = cited(citation, year)
        if found is None:
            raise HTTPException(404, "unknown_section")
        return found

    return router
