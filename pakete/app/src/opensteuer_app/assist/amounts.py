"""No number without evidence: every amount in an answer of the model has to occur in what it was given.

`Guard` reads the answer as it streams in. It holds text back while a number may still be going on, takes out
numbers that occur in no evidence, collects the `[2]` marks of the passages and removes Markdown.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from decimal import Decimal

__all__ = ["REMOVED", "Evidence", "Guard"]

# Stands in the answer where a number was taken out.
REMOVED = "(Zahl entfernt)"

_MONTHS = (
    *("januar", "februar", "märz", "april", "mai", "juni", "juli"),
    *("august", "september", "oktober", "november", "dezember"),
)
_MONTH = "|".join(_MONTHS)
_NUMBER = r"\d{1,3}(?:[.\u00a0\u202f ]\d{3})+(?:,\d+)?(?!\d)|\d{1,3}(?:,\d{3})+\.\d+|\d+[.,]\d+|\d+"
_UNIT = r"[ \u00a0\u202f]?(?:€|Euro\b|EUR\b|Cent\b|%|Prozent\b)"
_WORD = (
    r"\b[a-zäöüß]*(?:hundert|tausend|million|zehn|zwanzig|dreißig|vierzig|fünfzig|sechzig|siebzig|achtzig|"
    r"neunzig|zwei|drei|vier|fünf|sechs|sieben|acht|neun|elf|zwölf)[a-zäöüß]*"
)
_FOUND = re.compile(
    rf"(?P<date>\b\d{{1,2}}\.[ \u00a0]?(?:\d{{1,2}}\.(?:[ \u00a0]?\d{{4}}\b)?"
    rf"|(?:{_MONTH})\b(?:[ \u00a0]\d{{4}}\b)?))"
    rf"|(?P<iso>\b\d{{4}}-\d\d-\d\d\b)"
    rf"|(?<![\w.,])(?P<number>{_NUMBER})(?![\w])(?P<unit>{_UNIT})?"
    rf"|(?<![\w])(?P<glued>\d+)(?=€|EUR|km\b)"
    rf"|(?P<word>{_WORD}(?=[ \u00a0](?:Euro|Prozent|Cent)\b))",
    re.IGNORECASE,
)
# A number right after one of these names a place in the law or on a form, not an amount.
_REFERENCE = re.compile(
    r"(?:§{1,2}|\b(?:Abs|Absatz|Satz|Nr|Nummer|Zeilen?|Kz|Kennzahl|Kennziffer|Buchst|Buchstabe|Anlage|Schritt|"
    r"Steuerklasse|Pflegegrad|GdB|Seite)\b\.?)[ \u00a0]*(?:\d+[a-z]?(?:,| und| bis| oder)?[ \u00a0]*)*$",
    re.IGNORECASE,
)
# The end of a text that may still become a number or the start of a list: "1.2", "zweitausend Eu", "* ".
_UNFINISHED = re.compile(
    rf"(?:(?<!\w)\d[\d.,\u00a0\u202f ]*|{_WORD}[ \u00a0]?[a-z]{{0,7}}|(?:\n|^) *[#*•]+ ?)$", re.IGNORECASE
)
_LINE_SIGN = re.compile(r"(?:\n|^) *[#*•]+$")
_MARK = re.compile(r"[ \u00a0]?\[(\d{1,3}(?:[,;] ?\d{1,3})*)\]")
# A name in brackets instead of a number, for example "[balance]".
_LABEL = re.compile(r"[ \u00a0]?\[[^\W\d][\w@. -]{0,40}\]")
# The name of a key or amount from a tool: "[src.s1.gross_wage]"; nothing for people.
_NAME = re.compile(r"[ \u00a0]?\[[a-z_]+(?:[.@][a-z0-9_.-]+)+\]|[ \u00a0]?\[[a-z]+_[a-z_]+\]")
_SMALL = 12
# The longest text after a number that still belongs to it: " Dezember 2027".
_LOOKAHEAD = 16


def _values(text: str) -> set[Decimal]:
    """What a written number can mean: "1.230" is 1230, "0,38" is 0.38, "12,348" may be either."""
    plain = re.sub(r"[ \u00a0\u202f]", "", text)
    found = {Decimal(plain.replace(".", "").replace(",", "."))} if plain.count(",") < 2 else set()
    if "." in plain or "," in plain:
        english = plain.replace(",", "")
        if english.count(".") < 2:
            found.add(Decimal(english))
    return found


def _date(text: str) -> tuple[int, int, int | None]:
    if re.fullmatch(r"\d{4}-\d\d-\d\d", text):
        year, month, day = (int(part) for part in text.split("-"))
        return day, month, year
    lowered = text.lower()
    named = next((n for n, name in enumerate(_MONTHS, start=1) if name in lowered), None)
    numbers = [int(part) for part in re.findall(r"\d+", text)]
    if named is not None:
        numbers.insert(1, named)
    return numbers[0], numbers[1], numbers[2] if len(numbers) > 2 else None


class Evidence:
    """All numbers of the texts the model may quote."""

    def __init__(self) -> None:
        self._numbers: set[Decimal] = set()
        self._dates: set[tuple[int, int, int | None]] = set()
        self._words: set[str] = set()

    def add(self, text: str) -> None:
        for found in _FOUND.finditer(text):
            if day := found["date"] or found["iso"]:
                read = _date(day)
                self._dates |= {read, (*read[:2], None)}
            elif found["word"]:
                self._words.add(found["word"].lower())
            else:
                self._numbers |= _values(found["number"] or found["glued"])

    def has_number(self, text: str) -> bool:
        return bool(_values(text) & self._numbers)

    def has_date(self, iso: str) -> bool:
        return _date(iso) in self._dates

    def covers(self, found: re.Match[str], before: str) -> bool:
        if day := found["date"] or found["iso"]:
            return _date(day) in self._dates
        if found["word"]:
            return found["word"].lower() in self._words
        text = found["number"] or found["glued"]
        if self.has_number(text):
            return True
        if found["glued"] or found["unit"]:
            return False
        if _REFERENCE.search(before[-60:]):
            return True
        return text.isdigit() and (int(text) <= _SMALL or (len(text) == 4 and 1900 <= int(text) <= 2100))


class Guard:
    def __init__(self, evidence: Evidence, show: Callable[[str], str] = str) -> None:
        self._evidence = evidence
        # Applied to whole words only, e.g. to put names back in.
        self._show = show
        self._text = ""
        self._done = 0
        self.removed = 0
        self.marks: list[int] = []

    def feed(self, piece: str) -> str:
        """The part of the answer that can be shown now."""
        self._text += piece if self._text else piece.lstrip()
        # The space stays back as well: a mark takes the one in front of it along.
        cut = max(self._text.rfind(" "), self._text.rfind("\n"))
        open_mark = self._text.rfind("[", self._done)
        if open_mark >= 0 and "]" not in self._text[open_mark:]:
            cut = min(cut, open_mark - 1)
        for mark in _MARK.finditer(self._text, self._done):
            if mark.start() < cut < mark.end():
                cut = mark.start()
        for found in _FOUND.finditer(self._text, self._done):
            if found.end() + _LOOKAHEAD > len(self._text) and not self._is_mark(found):
                cut = min(cut, found.start())
                break
        tail = _UNFINISHED.search(self._text[self._done :])
        if tail:
            cut = min(cut, self._done + tail.start())
        # The sign of a heading or a list goes out together with its line.
        sign = _LINE_SIGN.search(self._text[: max(cut, 0)])
        return self._take(sign.start() if sign else cut)

    def finish(self) -> str:
        return self._take(len(self._text))

    def _take(self, cut: int) -> str:
        if cut <= self._done:
            return ""
        start, self._done = self._done, cut
        parts, position = [], start
        for found in _FOUND.finditer(self._text, start, cut):
            if self._evidence.covers(found, self._text[: found.start()]) or self._is_mark(found):
                continue
            parts += [self._text[position : found.start()], REMOVED]
            position = found.end()
            self.removed += 1
        parts.append(self._text[position:cut])
        text = _MARK.sub(self._collect, "".join(parts))
        text = _NAME.sub("", _LABEL.sub("", text))
        text = re.sub(r"\*\*|`", "", text)
        text = re.sub(r"(?m)^(\s*)(?:\*|•) ", r"\1- ", text)
        return self._show(re.sub(r"(?m)^#+ ", "", text))

    def _is_mark(self, found: re.Match[str]) -> bool:
        return any(m.start() < found.start() < m.end() for m in _MARK.finditer(self._text))

    def _collect(self, mark: re.Match[str]) -> str:
        self.marks += [int(number) for number in re.findall(r"\d+", mark[1])]
        return ""
