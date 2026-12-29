"""Reads the lines of an "Ausdruck der elektronischen Lohnsteuerbescheinigung" from words with positions.

The rules are in docs/app/e4a-certificate-import.md, the printed labels in catalogue/de/wage-certificate.yaml.
The principle: a line is recognised by its number together with its label, an amount belongs to the line at
its height, and whatever is not certain is reported as unread. A wrong amount is worse than a missing one.

Coordinates are whole numbers in any unit with the origin at the top left; distances are measured in the
height of the printed text, so that points of a PDF and pixels of a photo work alike.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher
from itertools import pairwise
from statistics import median_low
from typing import Any

from steuerkern.geld import Euro
from steuerkern.yaml_loader import load_file

from opensteuer_app.catalogue import Catalogue, available_years
from opensteuer_app.rule_data import current, per_data_set

__all__ = ["Word", "load_lines", "read_certificate"]

# Fewer lines with matching number and label than this: another document.
_MIN_LINES = 5
# A printed certificate has about 300 words; the time for a page grows with the square of their number.
_MAX_WORDS = 1_200
# A number and a letter can be glued to a label, nothing more.
_MAX_GLUED = 2
# Words the text recognition itself is less sure of than this count as unreadable (0 to 100).
_MIN_CONFIDENCE = 60
_YEAR = re.compile(r"(?<!\d)(20\d\d)(?!\d)")
_NUMBER = re.compile(r"\(?(\d{1,2})([a-c])?[.):]*")
_MARKER = re.compile(r"\(?([a-c])[.)]+")
_GLUED = (
    re.compile(r"(\d{1,2}[a-c]?\.)(?=[A-Za-zÄÖÜ(-])(.+)"),
    re.compile(r"(\d{1,2}\.?)(?=[a-c]\))(.+)"),
    re.compile(r"([a-c]\))(.+)"),
)
_REFERENCE = re.compile(r"\(?(\d{1,2})[a-c]?[.)]*")
_DATE = re.compile(r"\d{1,2}\.\d{1,2}\.(?:(\d{4})|(\d{2}))?(?!\d)")
_GROUPED = r"(?:\d{1,3}(?:\.\d{3})+|\d{1,3}(?: \d{3})+|\d+)"
_DASHES = "\u2013\u2014-"
_WITH_COMMA = re.compile(rf"({_GROUPED}) ?, ?(\d\d|[{_DASHES}]{{1,2}})")
_CENT_COLUMN = re.compile(rf"({_GROUPED}) (\d\d)")
# Numbers with sub-lines a, b, c; the number itself has no box.
_GROUPS = {"16", "22", "23", "24"}
# Words around an amount that say nothing about it.
_SILENT = {"eur", "euro", "ct", "cent", "vom", "bis", "anzahl", "u"}
# An address: a street with a number, and below it a postcode with a place.
_STREET = re.compile(r"(?=[^\d]*[^\W\d_]{3})[^\d,;:]+ \d{1,4} ?[a-zA-Z]?(?: ?[-/+] ?\d{1,4} ?[a-zA-Z]?)?")
_NO_STREET = re.compile(r"postfach|abteilung|haus\b|geb(?:ä|ae)ude|\w*nummer\b|\w*nr\b", re.IGNORECASE)
_TOWN = re.compile(r"(?:D-? ?)?(\d{5} [^\W\d_][^\d,;:]+)")
_ROMAN = {"I": "1", "II": "2", "III": "3", "IV": "4", "V": "5", "VI": "6"}


@dataclass(frozen=True)
class Word:
    page: int
    x0: int
    y0: int
    x1: int
    y1: int
    text: str
    confidence: int = 100

    @property
    def y(self) -> int:
        return (self.y0 + self.y1) // 2

    @property
    def height(self) -> int:
        return max(1, self.y1 - self.y0)


@dataclass
class _Row:
    """One printed line of the certificate: where it stands and what is in its box."""

    line: str | None
    x: int
    top: int
    bottom: int
    numbered: bool
    unsure: bool = False
    values: list[Word] = field(default_factory=list)


@dataclass
class _PensionParts:
    """Where the numbers 22 and 23 and the lines "a) zur ..." and "b) an ..." below them start."""

    numbers: dict[str, Word] = field(default_factory=dict)
    starts: dict[str, list[Word]] = field(default_factory=lambda: {"a": [], "b": []})


@dataclass(frozen=True)
class _Cell:
    """`text` is the normalised content; None means that something is printed but not certain."""

    text: str | None


@dataclass
class _Reading:
    cells: dict[str, _Cell] = field(default_factory=dict)
    boxes: dict[str, _Cell] = field(default_factory=dict)
    # Amounts on lines without a number, with their printed text.
    extra: list[tuple[str, str]] = field(default_factory=list)
    problems: set[str] = field(default_factory=set)
    years: set[int] = field(default_factory=set)
    year_unsure: bool = False
    employer: str | None = None
    employer_address: str | None = None
    employee_address: str | None = None


@per_data_set
def _definition() -> dict[str, Any]:
    return load_file(current().catalogue.joinpath("de", "wage-certificate.yaml"))


@per_data_set
def load_lines(year: int) -> dict[str, dict[str, Any]]:
    definition = _definition()
    return {**definition["lines"], **definition["years"].get(year, {})}


def _letters(text: str) -> str:
    folded = text.lower()
    for umlaut, plain in (("ä", "a"), ("ö", "o"), ("ü", "u"), ("ß", "ss")):
        folded = folded.replace(umlaut, plain)
    return re.sub(r"[^a-z]", "", folded)


def _alike(left: str, right: str) -> int:
    """Similarity of two texts in percent."""
    return int(SequenceMatcher(None, left, right, autojunk=False).ratio() * 100)


def _starts_like(text: str, label: str, least: int = 9) -> int:
    """How well `text` begins with `label` or with its first part (labels wrap at any word), in percent."""
    wanted = _letters(label)
    length = min(len(text), len(wanted))
    if length < min(len(wanted), least):
        return 0
    return _alike(text[:length], wanted[:length])


# -- words ---------------------------------------------------------------------------------------------


def _split(word: Word) -> list[Word]:
    """Separates a line number and a letter from the label they are glued to."""
    parts: list[Word] = []
    for _ in range(_MAX_GLUED):
        match = next((m for pattern in _GLUED if (m := pattern.fullmatch(word.text))), None)
        if match is None:
            break
        cut = word.x0 + (word.x1 - word.x0) * len(match[1]) // len(word.text)
        parts.append(replace(word, x1=cut, text=match[1]))
        word = replace(word, x0=cut, text=match[2])
    return [*parts, word]


def _slope(words: list[Word]) -> tuple[int, bool]:
    """How far text lines fall per 10,000 units of width; True if that differs too much over the page."""
    slopes: list[tuple[int, int]] = []
    for first in words:
        last = first
        for word in sorted(_right_of(first, words), key=lambda w: w.x0):
            if word.x0 - last.x1 < 3 * first.height and abs(word.y - last.y) * 2 < first.height:
                last = word
        if last.x1 - first.x0 > 15 * first.height:
            run = (last.x0 + last.x1 - first.x0 - first.x1) // 2
            slopes.append((first.y, (last.y - first.y) * 10_000 // max(1, run)))
    if len(slopes) < 6:
        return 0, False
    slopes.sort()
    half = len(slopes) // 2
    upper, lower = (median_low([slope for _, slope in part]) for part in (slopes[:half], slopes[half:]))
    slope = median_low([slope for _, slope in slopes])
    width = max(word.x1 for word in words)
    height = median_low([word.height for word in words])
    return slope, abs(upper - lower) * width // 30_000 > height // 2


def _straight(words: list[Word], slope: int) -> list[Word]:
    straight = []
    for word in words:
        shift = slope * (word.x0 + word.x1) // 20_000
        straight.append(replace(word, y0=word.y0 - shift, y1=word.y1 - shift))
    return straight


def _right_of(word: Word, words: Iterable[Word]) -> list[Word]:
    """The words after `word` at its height, from left to right."""
    return sorted(
        (w for w in words if w.x0 >= word.x1 - 1 and w is not word and abs(w.y - word.y) * 2 < word.height),
        key=lambda w: w.x0,
    )


def _chain(word: Word, words: Iterable[Word]) -> list[Word]:
    """The words after `word` at its height up to the first wide gap."""
    chain: list[Word] = []
    right = word.x1
    for following in _right_of(word, words):
        if following.x0 - right > 5 * word.height:
            break
        chain.append(following)
        right = following.x1
    return chain


def _left_neighbour(word: Word, words: Iterable[Word]) -> Word | None:
    """The word shortly before `word` at its height."""
    near = [
        w
        for w in words
        if w.x1 <= word.x0 + 1
        and w is not word
        and word.x0 - w.x1 < 2 * word.height
        and abs(w.y - word.y) * 2 < word.height
        and re.search(r"\w", w.text)
    ]
    return max(near, key=lambda w: w.x1, default=None)


# -- lines ---------------------------------------------------------------------------------------------


def _scores(text: str, lines: dict[str, dict[str, Any]], least: int = 9) -> dict[str, int]:
    return {
        line: max(_starts_like(text, entry[name], least) for name in ("label", "long") if name in entry)
        for line, entry in lines.items()
    }


def _find_rows(words: list[Word], lines: dict[str, dict[str, Any]], parts: _PensionParts) -> list[_Row]:
    """The printed lines by number and label; the parts of Nr. 22 and 23 are collected for `_pension_rows`."""
    rows: list[_Row] = []
    unmarked = {line: entry for line, entry in lines.items() if not entry.get("marked")}

    def add(line: str | None, word: Word, numbered: bool, unsure: bool = False) -> None:
        rows.append(_Row(line, word.x0, word.y0, word.y1, numbered, unsure))

    for word in words:
        before = _left_neighbour(word, words)
        following = _chain(word, words)
        text = _letters("".join(w.text for w in following))
        number, marker = _NUMBER.fullmatch(word.text), _MARKER.fullmatch(word.text)
        if number and (before is None or _letters(before.text) in {"nr", "zeile"}):
            line, letter = str(int(number[1])), number[2]
            if following and letter is None and (inner := _MARKER.fullmatch(following[0].text)):
                rest = _letters("".join(w.text for w in following[1:]))
                full = lines.get(f"{line}{inner[1]}", {}).get("long")
                if full and _starts_like(rest, full) >= 80:
                    add(f"{line}{inner[1]}", word, True)
                    continue
            if letter and lines.get(line + letter, {}).get("marked"):
                if _scores(text, lines)[line + letter] >= 80:
                    add(line + letter, word, True)
                continue
            line += letter or ""
            if line in _GROUPS:
                parts.numbers.setdefault(line, word)
                continue
            scores = _scores(text, unmarked)
            best = max(scores, key=lambda key: scores[key])
            own = scores.get(line, 0)
            if own >= 60 and own >= scores[best] - 5:
                add(line, word, True)
            elif scores[best] >= 85:
                # Number and label contradict each other: neither line can be trusted.
                add(best, word, False, unsure=True)
                if line in lines:
                    add(line, word, False, unsure=True)
        elif before is None and marker is None and len(_letters(word.text)) >= 4:
            scores = _scores(
                _letters(word.text) + text,
                {line: entry for line, entry in unmarked.items() if entry.get("kind") != "unused"},
                least=16,
            )
            best = max(scores, key=lambda key: scores[key])
            if scores[best] >= 90:
                add(best, word, False)
        if found := _sub_line(word, before, text, lines):
            line, start = found
            if line[:2] in {"22", "23"}:
                starts = parts.starts[line[-1]]
                if all(abs(known.y - start.y) > start.height for known in starts):
                    starts.append(start)
            else:
                add(line, start, True)

    # The same words without a number are a mention, not a second line.
    certain = {row.line for row in rows if row.numbered}
    rows = [row for row in rows if row.numbered or row.unsure or row.line not in certain or row.line is None]
    found = [row.line for row in rows if row.line is not None]
    for row in rows:
        row.unsure = row.unsure or found.count(row.line or "") > 1
    return rows


def _shared(readings: list[list[_Row]]) -> list[list[_Row]]:
    """Where a line stands may come from either reading of a picture, what is in its box from both."""
    if len(readings) < 2:
        return readings
    known: dict[str, _Row] = {}
    contradicting = set()
    for row in (row for rows in readings for row in rows if row.line and row.numbered and not row.unsure):
        first = known.setdefault(row.line or "", row)
        if abs(first.top - row.top) > row.bottom - row.top:
            contradicting.add(row.line)
    shared = []
    for rows in readings:
        own = [
            replace(row, values=[], unsure=row.unsure or row.line in contradicting)
            for row in rows
            if (row.line not in known or not row.unsure)
        ]
        lines = {row.line for row in own}
        own += [
            replace(row, values=[], unsure=line in contradicting)
            for line, row in known.items()
            if line not in lines
        ]
        shared.append(own)
    return shared


def _sub_line(
    word: Word, before: Word | None, text: str, lines: dict[str, dict[str, Any]]
) -> tuple[str, Word] | None:
    """A line "a) zur gesetzlichen ..." that starts with `word`, and its first word."""
    if before is not None and (
        # A misread letter still has its bracket or another odd character.
        len(before.text) > 3 or before.text.isalpha() or _NUMBER.fullmatch(before.text)
    ):
        return None
    own = _letters(word.text)
    marked = {line: entry["label"] for line, entry in lines.items() if entry.get("marked")}
    if not any(_alike(own, _letters(label.split()[0])) >= 75 for label in marked.values()):
        return None
    scores = {line: _starts_like(own + text, label) for line, label in marked.items()}
    best = max(scores, key=lambda key: scores[key])
    rival = max(score for line, score in scores.items() if marked[line] != marked[best])
    marker = _MARKER.fullmatch(before.text) if before is not None else None
    if scores[best] < 80 or scores[best] - rival < 3 or (marker and marker[1] != best[-1]):
        return None
    return best, before or word


def _pension_rows(parts: _PensionParts) -> list[_Row]:
    """Nr. 22 and 23 have the same two labels a and b; only complete groups at their numbers count."""
    first, second = (sorted(parts.starts[letter], key=lambda w: w.y) for letter in "ab")
    lines: list[str | None] = [None] * (len(first) + len(second))
    employer, employee = parts.numbers.get("22"), parts.numbers.get("23")
    if len(first) == len(second) == 2 and employer and employee:
        order = [first[0].y, second[0].y, first[1].y, second[1].y]
        slack = first[0].height
        if (
            order == sorted(order)
            and order[0] - slack <= employer.y <= order[1] + slack
            and order[2] - slack <= employee.y <= order[3] + slack
            and employer.y < order[2]
            and employee.y > order[1]
        ):
            lines = ["22a", "23a", "22b", "23b"]
    return [
        _Row(line, word.x0, word.y0, word.y1, numbered=line is not None)
        for line, word in zip(lines, first + second, strict=True)
    ]


def _in_label(word: Word, label: str) -> bool:
    letters = _letters(word.text)
    if not letters:
        reference = _REFERENCE.fullmatch(word.text)
        return reference is not None and reference[1] in re.findall(r"\d+", label)
    parts = [part for part in (_letters(p) for p in re.split(r"[\s/]+", label)) if part]
    return any(_alike(letters, part) >= 75 or (len(letters) >= 4 and letters in part) for part in parts) or (
        len(letters) >= 4 and letters in _letters(label)
    )


def _measure_labels(rows: list[_Row], words: list[Word], lines: dict[str, dict[str, Any]]) -> tuple[int, set]:
    """Extends every row by the further lines of its label; returns the right edge of all labels."""
    edge, consumed = 0, set()
    tops = sorted(row.top for row in rows)
    for row in rows:
        label = lines[row.line]["label"] + " " + lines[row.line].get("long", "") if row.line else ""
        if row.line is None:
            label = lines["22a"]["long"] + " " + lines["22b"]["long"]
        height = row.bottom - row.top
        next_top = min((top for top in tops if top > row.top + height // 2), default=row.bottom + 4 * height)
        last_bottom = row.bottom
        below = sorted(
            (w for w in words if w.x0 >= row.x - height and row.top - height // 2 < w.y < next_top),
            key=lambda w: (w.y, w.x0),
        )
        lines_below: list[list[Word]] = []
        for word in below:
            if lines_below and abs(word.y - lines_below[-1][0].y) * 2 < height:
                lines_below[-1].append(word)
            else:
                lines_below.append([word])
        for text_line in lines_below:
            if text_line[0].y > last_bottom + 2 * height:
                break
            right = None
            for word in sorted(text_line, key=lambda w: w.x0):
                first = right is None and (word.x0 <= row.x + height or word.x0 - row.x < 6 * height)
                near = first or (right is not None and word.x0 - right < 3 * height)
                own_number = word.x0 <= row.x + height and _NUMBER.fullmatch(word.text)
                if near and (own_number or _MARKER.fullmatch(word.text) or _in_label(word, label)):
                    consumed.add(word)
                    right = word.x1
                    if _letters(word.text):
                        row.bottom = max(row.bottom, word.y1)
                    last_bottom = max(last_bottom, word.y1)
            edge = max(edge, right or 0)
    return edge, consumed


def _fill_rows(
    rows: list[_Row], words: list[Word], lines: dict[str, dict[str, Any]], reading: _Reading
) -> int:
    """Puts every printed value into the one row at its height; returns the left edge of the lines."""
    numbered = [row for row in rows if row.numbered and row.line and row.line[-1].isdigit()]
    left = median_low([row.x for row in numbered]) if numbered else min(row.x for row in rows)
    edge, consumed = _measure_labels(rows, words, lines)
    height = median_low([row.bottom - row.top for row in rows if row.numbered] or [1])
    height = min(height, median_low([word.height for word in consumed] or [height]))
    first, last = min(row.top for row in rows), max(row.bottom for row in rows)
    strays: list[Word] = []
    for word in words:
        if word in consumed or word.x0 < left - height or not re.search(r"\w", word.text):
            continue
        if word.y < first - height:
            continue
        in_box = word.x1 > edge
        has_digit = re.search(r"\d", word.text) is not None
        number = _NUMBER.fullmatch(word.text)
        if not in_box and (not has_digit or (number and number[1] in _GROUPS and word.x0 < left + height)):
            continue
        if not in_box and len(re.sub(r"\D", "", word.text)) <= 2 and _touches(word, consumed):
            continue  # a number inside the label, as in "von 3."
        distances = sorted(
            ((max(row.top - word.y, word.y - row.bottom, 0), index) for index, row in enumerate(rows)),
        )
        nearest, index = distances[0]
        # Two readings of one line share a height; they are both unsure already.
        others = [d for d, i in distances[1:] if rows[i].top != rows[index].top]
        clear = not others or (others[0] - nearest) * 5 >= height * 2
        if not has_digit and nearest > 0:
            continue
        if nearest <= height and clear:
            if in_box:
                rows[index].values.append(word)
            elif not number or nearest == 0:
                rows[index].unsure = True
            continue
        if in_box:
            if nearest <= height:
                for distance, i in distances:
                    if (distance - nearest) * 5 < height * 2:
                        rows[i].unsure = True
            strays.append(word)
    _read_strays(strays, words, last, reading)
    return left


def _touches(word: Word, others: Iterable[Word]) -> bool:
    """Whether another word stands directly before or after it."""
    return any(
        abs(other.y - word.y) * 2 < max(word.height, other.height)
        and max(word.x0 - other.x1, other.x0 - word.x1) < max(word.height, other.height)
        for other in others
    )


def _read_strays(strays: list[Word], words: list[Word], last: int, reading: _Reading) -> None:
    """Amounts beside no known line: with a text of their own they are named, otherwise only reported."""
    done: set[Word] = set()
    for word in strays:
        if word in done or not re.search(r"\d", word.text):
            continue
        same = sorted((w for w in strays if abs(w.y - word.y) * 2 < word.height), key=lambda w: w.x0)
        done.update(same)
        amount = _amount([w for w in same if re.search(r"\d", w.text)])
        before = sorted(
            (w for w in words if abs(w.y - word.y) * 2 < word.height and w.x1 <= word.x0 and w not in same),
            key=lambda w: w.x0,
        )
        # Only what directly belongs to the line, not the other half of the page.
        text = " ".join(w.text for w in before[-6:])
        if amount is not None and len(_letters(text)) >= 4 and word.y > last:
            reading.extra.append((text, amount))
        elif amount is not None or word.y <= last:
            reading.problems.add("stray")


# -- contents of a box ---------------------------------------------------------------------------------


def _printed(values: list[Word]) -> list[Word]:
    """The words of a box that count, from left to right."""
    kept = [w for w in values if re.search(r"\w", w.text) and _letters(w.text) not in _SILENT - {""}]
    return sorted((w for w in kept if w.text.strip("_")), key=lambda w: w.x0)


def _amount(values: list[Word]) -> str | None:
    """Euro and cent as the facts API takes them, only for a complete and unambiguous amount."""
    words = sorted(values, key=lambda w: w.x0)
    if any(word.confidence < _MIN_CONFIDENCE for word in words):
        return None
    text = " ".join(re.sub(r"^[*=]+|(?:€|EUR|\*|=)+$", "", word.text) for word in words).strip()
    comma = _WITH_COMMA.fullmatch(text)
    match = comma or _CENT_COLUMN.fullmatch(text)
    if match is None:
        return None
    if comma is None or len(words) > 1:
        # Groups of thousands stand close together; a wider gap is a border or another number.
        groups = words[: len(match[1].split(" "))]
        if any(b.x0 - a.x1 > a.height for a, b in pairwise(groups)):
            return None
    euros = re.sub(r"[. ]", "", match[1])
    if (len(euros) > 1 and euros.startswith("0")) or len(euros) > 8:
        return None
    cents = match[2] if match[2].isdigit() else "00"
    return str(Euro(f"{euros}.{cents}").betrag)


def _cell(row: _Row, kind: str, reading: _Reading) -> _Cell | None:
    """Content of a row; None for an empty box."""
    words = _printed(row.values)
    if not words:
        # A misread number of an unused line hides nothing as long as its box is empty.
        return _Cell(None) if row.unsure and kind != "unused" else None
    text = " ".join(word.text for word in words)
    if row.unsure or any(word.confidence < _MIN_CONFIDENCE for word in words) or kind == "unused":
        return _Cell(None)
    if kind == "amount":
        return _Cell(_amount(words))
    if kind == "period":
        dates = list(_DATE.finditer(text))
        years = {int(d[1] or f"20{d[2]}") for d in dates if d[1] or d[2]}
        if len(dates) != 2 or len(years) > 1:
            return _Cell(None)
        reading.years |= years
        return _Cell("".join(text.split()))
    if kind == "letters":
        letters = [part for part in re.split(r"[\s,;/]+", text) if part]
        return _Cell(" ".join(letters) if set(letters) <= set(_definition()["letters"]) else None)
    if kind == "count":
        return _Cell(str(int(text)) if re.fullmatch(r"\d{1,3}", text) else None)
    if kind == "start_year":
        return _Cell(text if re.fullmatch(r"(?:19|20)\d\d", text) else None)
    months = re.fullmatch(rf"(\d{{1,2}})\.?(?: ?[{_DASHES}] ?| )(\d{{1,2}})\.?", text)
    if months and 1 <= int(months[1]) <= int(months[2]) <= 12:
        return _Cell(str(12 - (int(months[2]) - int(months[1]) + 1)))
    return _Cell(None)


# -- the boxes beside the lines ------------------------------------------------------------------------


def _read_boxes(words: list[Word], left: int, top: int, bottom: int, reading: _Reading) -> None:
    """Tax class, allowance and employer: the value stands right of the label or below it."""
    area = [w for w in words if w.x0 < left - w.height or not top - w.height <= w.y <= bottom + w.height]
    found: list[tuple[str, Word, list[Word]]] = []
    for word in area:
        if _left_neighbour(word, area) is not None or len(_letters(word.text)) < 4:
            continue
        label_words = [word]
        for following in _right_of(word, area):
            if following.x0 - label_words[-1].x1 < 2 * word.height:
                label_words.append(following)
        text = _letters("".join(w.text for w in label_words))
        for name, entry in _definition()["boxes"].items():
            wanted = _letters(entry["label"])
            size = min(len(wanted), len(text))
            if size >= min(5, len(wanted)) and _alike(text[: len(wanted)], wanted[: len(text)]) >= 90:
                own = [w for w in label_words if _in_label(w, entry["label"])]
                if len(_letters("".join(w.text for w in own))) >= 5:
                    found.append((name, word, own))
                    break
    names = [name for name, _, _ in found]
    for name, anchor, own in found:
        if names.count(name) > 1:
            continue
        values = _box_values(name, anchor, own, [a for _, a, _ in found], area)
        _read_box(name, values, reading)


def _box_values(
    name: str, anchor: Word, own: list[Word], anchors: list[Word], area: list[Word]
) -> list[list[Word]]:
    """The lines of text that belong to a label, first the rest of its own line, then those below."""
    label = _definition()["boxes"][name]["label"]
    height = anchor.height
    right = max(word.x1 for word in own)
    beside = [w for w in _right_of(own[-1], area) if w.x0 - right < 12 * height]
    if any(re.search(r"\w", w.text) for w in beside):
        return [beside]
    if name not in {"tax_class", "allowance", "addition", "private_health", "private_basic", "employer"}:
        return []
    limit = min((a.y0 for a in anchors if a.y0 > anchor.y1), default=anchor.y1 + 12 * height)
    limit = min(limit, anchor.y1 + (12 if name == "employer" else 6) * height)
    below = [
        w
        for w in area
        if anchor.y1 - height // 4 < w.y < limit
        and w.x1 > anchor.x0 - 8 * height
        and w.x0 < right + 12 * height
        and re.search(r"\w", w.text)
        and (name == "employer" or not _in_label(w, label))
        and (name in {"employer", "tax_class"} or re.search(r"\d", w.text))
    ]
    text_lines: list[list[Word]] = []
    for word in sorted(below, key=lambda w: w.y):
        if text_lines and abs(word.y - text_lines[-1][0].y) * 2 < word.height:
            text_lines[-1].append(word)
        else:
            text_lines.append([word])
    return [sorted(text_line, key=lambda w: w.x0) for text_line in text_lines]


def _read_box(name: str, values: list[list[Word]], reading: _Reading) -> None:
    words = [word for text_line in values for word in text_line]
    if not words:
        return
    text = " ".join(word.text for word in words)
    sure = all(word.confidence >= _MIN_CONFIDENCE for word in words)
    if name == "employer":
        named = [line for line in values if len(_letters("".join(w.text for w in line))) >= 3]
        if named and all(word.confidence >= _MIN_CONFIDENCE for word in named[0]):
            reading.employer = " ".join(word.text for word in named[0])[:120]
        parts = [
            (part.strip(), all(word.confidence >= _MIN_CONFIDENCE for word in line))
            for line in values
            for part in " ".join(word.text for word in line).split(",")
        ]
        found = {_address(a, b) for (a, sure_a), (b, sure_b) in pairwise(parts) if sure_a and sure_b} - {None}
        reading.employer_address = found.pop() if len(found) == 1 else None
    elif name in {"cancelled", "cancelled_2025"}:
        if name == "cancelled" or "storn" in text.lower():
            reading.problems.add("cancelled")
    elif name == "tax_class":
        reading.boxes[name] = _Cell(_tax_class(text) if sure else None)
    elif name == "allowance":
        plain = _amount(words) or (text.replace(".", "") if re.fullmatch(r"[\d.]+", text) else None)
        reading.boxes[name] = _Cell(plain if sure else None)
    elif name in {"addition", "private_health", "private_basic"}:
        reading.boxes[name] = _Cell(_amount(words))


def _address(street: str, town: str) -> str | None:
    """Two printed lines as one address; None unless they look exactly like one."""
    place = _TOWN.fullmatch(town)
    if place is None or not _STREET.fullmatch(street) or _NO_STREET.match(street):
        return None
    return f"{street}, {place[1]}"


def _employee_address(words: list[Word], employer: str | None) -> str | None:
    """The address in the window of the letter has no label. It counts only as the one address on the page
    besides that of the employer, which therefore has to be known."""
    if employer is None:
        return None

    def text_line(first: Word) -> list[Word]:
        line = [first]
        for word in _right_of(first, words):
            if word.x0 - line[-1].x1 < 2 * first.height:
                line.append(word)
        return line

    found = set()
    for word in words:
        if not re.fullmatch(r"(?:D-?)?\d{5}", word.text) or _left_neighbour(word, words) is not None:
            continue
        above = [
            w
            for w in words
            if abs(w.x0 - word.x0) < word.height and word.height < 2 * (word.y - w.y) < 5 * word.height
        ]
        if not above:
            continue
        lines = [text_line(max(above, key=lambda w: w.y)), text_line(word)]
        address = _address(*(" ".join(w.text for w in line) for line in lines))
        if address and address != employer:
            sure = all(w.confidence >= _MIN_CONFIDENCE for line in lines for w in line)
            found.add(address if sure else None)
    return found.pop() if len(found) == 1 else None


def _tax_class(text: str) -> str | None:
    """Classes 1 to 6, `4f` for class 4 with a factor below 1."""
    match = re.fullmatch(r"([1-6]|VI|IV|V|I{1,3}) ?(?:/ ?)?(?:(F)|0[.,](\d+))?", text.strip(), re.IGNORECASE)
    if match is None:
        return None
    tax_class = _ROMAN.get(match[1].upper(), match[1])
    if match[2] or match[3]:
        return "4f" if tax_class == "4" and int(match[3] or 1) else None
    return tax_class


# -- one reading ---------------------------------------------------------------------------------------


def _title_years(words: list[Word]) -> tuple[bool, set[int]]:
    """Whether the document calls itself a wage tax certificate, and the years beside that name."""
    named, years = False, set()
    for word in words:
        letters = _letters(word.text)
        if len(letters) < 20 or _alike(letters[:24], "lohnsteuerbescheinigung") < 85:
            continue
        named = True
        same = " ".join([word.text, *(w.text for w in _right_of(word, words))])
        years |= {int(year) for year in _YEAR.findall(same)}
    return named, years


def _read(readings: Sequence[list[Word]], year: int) -> list[_Reading] | None:
    """What every reading says about all pages; None if this is no wage tax certificate."""
    lines = load_lines(year)
    results = [_Reading() for _ in readings]
    named, numbered = False, 0
    title_years: list[set[int]] = [set() for _ in readings]
    for page in sorted({word.page for words in readings for word in words}):
        pages = [
            list(dict.fromkeys(part for word in words if word.page == page for part in _split(word)))
            for words in readings
        ]
        if max(map(len, pages)) > _MAX_WORDS:
            return None
        slope, distorted = _slope(max(pages, key=len))
        pages = [_straight(words, slope) for words in pages]
        titles = [_title_years(words) for words in pages]
        named = named or any(page_named for page_named, _ in titles)
        pension = _PensionParts()
        found = [_find_rows(words, lines, pension) for words in pages]
        for rows in found:
            rows += _pension_rows(pension)
        found = _shared(found)
        if not all(found):
            continue
        parts = [_read_page(words, rows, lines) for words, rows in zip(pages, found, strict=True)]
        lines_here = max(sum(row.numbered for row in rows) for rows in found)
        if numbered and set(parts[0].cells) & set(results[0].cells):
            if parts[0].cells != results[0].cells and lines_here >= _MIN_LINES:
                results[0].problems.add("several")
            continue
        numbered += lines_here
        for result, part, (_, years), in_title in zip(results, parts, titles, title_years, strict=True):
            in_title |= years
            result.cells |= part.cells
            result.boxes |= part.boxes
            result.extra += part.extra
            result.problems |= part.problems | ({"distorted"} if distorted else set())
            result.years |= part.years
            result.employer = result.employer or part.employer
            result.employer_address = result.employer_address or part.employer_address
            result.employee_address = result.employee_address or part.employee_address
    if not named or numbered < _MIN_LINES:
        return None
    for result, years in zip(results, title_years, strict=True):
        result.years |= years
        result.year_unsure = len(result.years) != 1
    return results


def _read_page(words: list[Word], rows: list[_Row], lines: dict[str, dict[str, Any]]) -> _Reading:
    part = _Reading()
    left = _fill_rows(rows, words, lines, part)
    for row in rows:
        if row.line is None:
            part.problems.add("pension_groups")
            continue
        cell = _cell(row, lines[row.line].get("kind", "amount"), part)
        part.cells[row.line] = cell or part.cells.get(row.line) or _Cell("")
    _read_boxes(words, left, min(row.top for row in rows), max(row.bottom for row in rows), part)
    part.employee_address = _employee_address(words, part.employer_address)
    return part


def _agreed(readings: Sequence[_Reading]) -> _Reading:
    """What two independent readings of a picture have in common; everything else becomes unsure."""
    first, *others = readings
    for other in others:
        for mine, theirs in ((first.cells, other.cells), (first.boxes, other.boxes)):
            for key in set(mine) | set(theirs):
                if mine.get(key) != theirs.get(key):
                    empty = {mine.get(key, _Cell("")), theirs.get(key, _Cell(""))} == {_Cell("")}
                    mine[key] = _Cell("") if empty else _Cell(None)
        if first.extra != other.extra:
            first.extra = []
            first.problems.add("stray")
        first.problems |= other.problems
        first.year_unsure = first.year_unsure or first.years != other.years
        if first.employer_address != other.employer_address:
            first.employer_address = None
        if first.employee_address != other.employee_address:
            first.employee_address = None
    return first


# -- result --------------------------------------------------------------------------------------------


def _contradictions(cells: dict[str, _Cell], lines: dict[str, dict[str, Any]]) -> list[tuple[str, ...]]:
    """Lines whose amounts cannot both be right."""

    def euro(*lines: str) -> Euro | None:
        texts = [cells[line].text for line in lines if line in cells]
        return sum((Euro(t) for t in texts if t), Euro("0")) if any(texts) and None not in texts else None

    found: list[tuple[str, ...]] = []
    # (smaller, larger): parts of an amount, taxes on it, and contributions at a lower rate on the same wage.
    for smaller, larger in (
        (("4",), ("3",)),
        (("5",), ("4",)),
        (("6",), ("4",)),
        (("8",), ("3",)),
        # Only from 2025 on they are part of the gross wage; before, they have taxes of their own.
        *(((line,), ("3",)) for line in ("9", "10") if "in 3. enthalten" in lines[line]["label"]),
        (("12",), ("11",)),
        (("13",), ("11",)),
        (("15a",), ("15",)),
        (("32",), ("8",)),
        (("26",), ("25",)),
        (("27",), ("23a", "23b")),
        # The employer never pays less than the employee (§ 168 Abs. 1 Nr. 1 und 1d, Abs. 3 SGB VI, § 172a).
        (("23a",), ("22a",)),
        (("23b",), ("22b",)),
        (("23a", "23b"), ("3",)),
        (("25",), ("3",)),
    ):
        low, high = euro(*smaller), euro(*larger)
        if low is not None and high is not None and low > high:
            found.append((*smaller, *larger))
    return found


def read_certificate(catalogue: Catalogue, readings: Sequence[list[Word]]) -> dict[str, Any] | None:
    """The answer of the API for one or more readings of the same file; None if it is no certificate."""
    texts = _definition()["messages"]
    results = _read(readings, catalogue.year)
    if results is None:
        return None
    reading = _agreed(results)
    year = None if reading.year_unsure else next(iter(reading.years))
    answer: dict[str, Any] = {
        "year": year,
        "employer": reading.employer,
        "employer_address": reading.employer_address,
        "employee_address": reading.employee_address,
        "values": [],
        "unread": [],
        "unseen": [],
        "not_covered": [],
    }
    unread: list[str] = answer["unread"]
    if year is not None and year != catalogue.year:
        if year not in available_years():
            years = " und ".join(str(y) for y in available_years())
            unread.append(texts["other_layout"].format(year=year, years=years))
            return answer
        # The labels of the lines depend on the year.
        return _of_other_year(year, readings)
    if year is None:
        unread.append(texts["year"])
    if "distorted" in reading.problems:
        unread.append(texts["distorted"])
        return answer
    picture = len(readings) > 1
    if picture and not {"22a", "23a"} & set(reading.cells):
        # Both lines are named below.
        reading.problems.discard("pension_groups")
    unread += [
        texts[name]
        for name in ("cancelled", "several", "pension_groups", "stray")
        if name in reading.problems
    ]
    if picture:
        lines = load_lines(catalogue.year)
        # On a picture every line that was not recognised could hold an amount.
        missing = [
            line
            for line, entry in lines.items()
            if line[0].isdigit() and line not in reading.cells and entry.get("kind") != "unused"
        ]
        unread += [_line_text(line, lines[line], texts) for line in missing if lines[line].get("usual")]
        answer["unseen"] += [line.strip() for line in missing if not lines[line].get("usual")]
        # Text recognition can miss a faint amount twice, so an empty box is no proof.
        unread += [
            _line_text(line, entry, texts, "seems_empty")
            for line, entry in lines.items()
            if entry.get("usual") and reading.cells.get(line) == _Cell("")
        ]
    _fill_answer(answer, reading, catalogue, texts, picture)
    return answer


def _of_other_year(year: int, readings: Sequence[list[Word]]) -> dict[str, Any] | None:
    from opensteuer_app.catalogue import load_catalogue

    return read_certificate(load_catalogue(year), readings)


def _fill_answer(
    answer: dict[str, Any], reading: _Reading, catalogue: Catalogue, texts: dict[str, str], picture: bool
) -> None:
    lines, cells = load_lines(catalogue.year), reading.cells
    unread, not_covered = answer["unread"], answer["not_covered"]
    entries = {entry.key: entry for entry in catalogue.entries}

    def propose(suffix: str, line: str, value: str | bool) -> None:
        key = f"src.{{source}}.{suffix}"
        if any(known["suffix"] == suffix for known in answer["values"]):
            return
        answer["values"].append(
            {
                "suffix": suffix,
                "line": line,
                "label": catalogue.texts[key].label,
                "value": entries[key].check_value(value),
            }
        )

    def doubt(line: str, entry: dict[str, Any]) -> None:
        """Few people have a rare line, and a picture leaves many of them open: these are only counted up."""
        if picture and line[0].isdigit() and not entry.get("usual"):
            answer["unseen"].append(line.strip())
        else:
            unread.append(_line_text(line, entry, texts) if line[0].isdigit() else entry["label"])

    for pair in _contradictions(cells, lines):
        printed = [line for line in pair if line in cells and cells[line].text]
        unread.append(texts["contradiction"].format(lines=", ".join(printed)))
        for line in printed:
            cells[line] = _Cell(None)

    tax_class = reading.boxes.get("tax_class", _Cell(""))
    if tax_class.text:
        propose("tax_class", "", tax_class.text)
    elif tax_class.text is None:
        unread.append(texts["tax_class"])
    allowance = reading.boxes.get("allowance", _Cell(""))
    if allowance.text is None:
        unread.append(texts["allowance"])
    elif allowance.text and Euro(allowance.text) > Euro("0"):
        propose("allowance_on_card", "", True)

    for line, entry in lines.items():
        cell, name = cells.get(line), line.strip() if line.strip()[0].isdigit() else ""
        if cell is None:
            if line in {"3", "4"} and _line_text(line, entry, texts) not in unread:
                unread.append(_line_text(line, entry, texts))
            continue
        if cell.text is None:
            doubt(line, entry)
            continue
        if not cell.text or entry.get("kind") == "period":
            continue
        suffix = entry.get("suffix")
        if entry.get("kind") == "start_year":
            suffix = _start_year_question(cells)
            if suffix is None:
                doubt(line, entry)
                continue
        if suffix and f"src.{{source}}.{suffix}" in entries:
            if suffix in {"pension_employer", "pension_employee"}:
                both = [f"{line[:2]}{letter}" for letter in "ab"]
                parts = {part: cells[part].text for part in both if part in cells}
                if None in parts.values():
                    # The other half is unread, so the sum is unknown.
                    doubt(line, entry)
                    continue
                printed_parts = {part: text for part, text in parts.items() if text}
                total = sum((Euro(text) for text in printed_parts.values()), Euro("0"))
                propose(suffix, ", ".join(printed_parts), str(total.betrag))
                continue
            propose(suffix, name, cell.text)
            if suffix.startswith("employer_subsidy_") and Euro(cell.text) > Euro("0"):
                propose("employer_subsidy", "24", True)
            if suffix in {"service_pension_special", "service_pension_multi_year"}:
                propose("service_pension_one_off", name, True)
        elif entry.get("kind") == "letters":
            for letter in cell.text.split():
                not_covered.append({"line": name, "text": _definition()["letters"][letter]})
        elif entry.get("kind") == "count":
            not_covered.append(
                {"line": name, "text": texts["count"].format(note=entry["note"], amount=cell.text)}
            )
        elif Euro(cell.text) > Euro("0"):
            not_covered.append(_with_amount(name, entry["note"], cell.text, texts))
    for name in ("addition", "private_health", "private_basic"):
        cell, entry = reading.boxes.get(name), _definition()["boxes"][name]
        if cell is not None and cell.text is None:
            unread.append(texts["box"].format(label=entry["label"]))
        elif cell is not None and cell.text and Euro(cell.text) > Euro("0"):
            not_covered.append(_with_amount("", entry["note"], cell.text, texts))
    for text, amount in reading.extra:
        not_covered.append({"line": "", "text": texts["extra"].format(text=text, amount=_german(amount))})
    answer["unseen"] = [name for name in dict.fromkeys(map(str.strip, lines)) if name in answer["unseen"]]
    if unread or answer["unseen"]:
        return
    # The interview asks for these lines elsewhere. An empty box is a 0 once everything was legible.
    for line, entry in lines.items():
        suffix = entry.get("suffix")
        known = entries.get(f"src.{{source}}.{suffix}")
        if known is not None and known.topic == "commute" and cells.get(line) == _Cell(""):
            propose(suffix, line.strip(), "0")


def _start_year_question(cells: dict[str, _Cell]) -> str | None:
    """Nr. 30 belongs to Nr. 8, or to Nr. 9 if only that one is filled; None if neither is certain."""
    pension, several_years = (cells.get(line, _Cell("")).text for line in ("8", "9"))
    if pension and several_years == "":
        return "service_pension_start_year"
    if several_years and pension == "":
        return "service_pension_one_off_start_year"
    return None


def _line_text(line: str, entry: dict[str, Any], texts: dict[str, str], message: str = "line") -> str:
    return texts[message].format(line=line.strip(), label=entry.get("short", entry["label"]))


def _with_amount(line: str, note: str, amount: str, texts: dict[str, str]) -> dict[str, str]:
    return {"line": line, "text": texts["amount"].format(note=note, amount=_german(amount))}


def _german(amount: str) -> str:
    euros, _, cents = amount.partition(".")
    return f"{int(euros):,}".replace(",", ".") + f",{cents}"
