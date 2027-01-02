"""What a message says in numbers: amounts, days, kilometres, months, each with the words around it."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from opensteuer_app.assist.guides import plain, sentences_of
from opensteuer_app.assist.numerals import read_number

__all__ = ["Number", "Said"]

_UNITS = {
    "eur": r"€|euros?\b|eur\b",
    "km": r"km\b|kilometern?\b",
    "days": r"(?:arbeits|homeoffice)?tagen?\b|tage\b|tag\b",
    "months": r"monaten?\b|monate\b|monat\b",
    "hours": r"stunden\b|std\b|h\b",
    "percent": r"%|prozent\b",
    "kwp": r"kwp\b|kw\b",
    "age": r"jahre\b|jaehrig\w*|-jaehrig\w*",
}
_UNIT = "|".join(f"(?P<{name}>{words})" for name, words in _UNITS.items())
_NUMBER = re.compile(
    r"(?<![\w.,§])(?P<number>\d{1,3}(?:[.\u00a0]\d{3})+(?:,\d{1,2})?|\d+(?:,\d{1,2})?|[a-z]{3,})"
    rf"(?P<thousand>\s?(?:tausend|tsd\.?|k))?[\s-]?(?:{_UNIT})"
)
_MONTHLY = re.compile(r"(?:jeden|pro|im|je|den) monat|monatlich|mtl|/ ?monat")
_WEEKLY = re.compile(r"(?:jede|pro|die|in der|je) woche|woechentlich|/ ?woche")
_YEAR = re.compile(r"\b(20\d\d)\b")
_MONTHS = (
    *("januar", "februar", "maerz", "april", "mai", "juni", "juli"),
    *("august", "september", "oktober", "november", "dezember"),
)
_MONTH = re.compile(
    rf"(?:\b\d{{1,2}}\. ?)?\b({'|'.join(_MONTHS)})\b(?: (20\d\d))?|\b\d{{1,2}}\.(\d{{1,2}})\.(20\d\d)"
)
# A number belongs to a word at most this far away; the next part of the sentence is further off.
_REACH = 70
_NEXT_PART = 20
# "Im Mai gekauft und im Juni verkauft": the verb comes after its date.
_AFTER_VERB = 25


@dataclass(frozen=True)
class Number:
    value: Decimal
    unit: str
    sentence: int
    start: int
    end: int
    monthly: bool = False
    weekly: bool = False


class Said:
    def __init__(self, message: str) -> None:
        self.sentences = [plain(sentence) for sentence in sentences_of(message)]
        self.text = "\n".join(self.sentences)
        self.numbers = [n for at, sentence in enumerate(self.sentences) for n in _numbers(at, sentence)]

    def has(self, pattern: str) -> bool:
        return re.search(pattern, self.text) is not None

    def near(self, pattern: str, unit: str = "eur") -> Number | None:
        """The number of a unit closest to a word, in the same sentence."""
        found: list[tuple[int, int, Number]] = []
        for number in self.numbers:
            if number.unit != unit:
                continue
            for word in re.finditer(pattern, self.sentences[number.sentence]):
                gap = _gap(self.sentences[number.sentence], word.span(), (number.start, number.end))
                if gap <= _REACH:
                    found.append((gap, number.sentence, number))
        return min(found, key=lambda item: item[:2])[2] if found else None

    def years(self) -> list[int]:
        return sorted({int(year) for year in _YEAR.findall(self.text)})

    def year_near(self, pattern: str) -> int | None:
        found = []
        for sentence in self.sentences:
            for word in re.finditer(pattern, sentence):
                for year in _YEAR.finditer(sentence):
                    gap = _gap(sentence, word.span(), year.span()) + _AFTER_VERB * (
                        year.start() >= word.end()
                    )
                    if gap <= _REACH:
                        found.append((gap, int(year[1])))
        return min(found)[1] if found else None

    def month_near(self, pattern: str) -> tuple[int, int] | None:
        """Year and month closest to a word; only if the year is said, too."""
        found = []
        for sentence in self.sentences:
            for month in _MONTH.finditer(sentence):
                year = month[2] or month[4]
                number = _MONTHS.index(month[1]) + 1 if month[1] else int(month[3])
                if year is None or not 1 <= number <= 12:
                    continue
                for word in re.finditer(pattern, sentence):
                    gap = _gap(sentence, word.span(), month.span()) + _AFTER_VERB * (
                        month.start() >= word.end()
                    )
                    if gap <= _REACH:
                        found.append((gap, (int(year), number)))
        return min(found)[1] if found else None


def _gap(sentence: str, one: tuple[int, int], other: tuple[int, int]) -> int:
    first, second = sorted((one, other))
    between = sentence[first[1] : second[0]]
    return len(between) + _NEXT_PART * len(re.findall(r", | und ", between))


def _numbers(at: int, sentence: str) -> list[Number]:
    found = []
    for match in _NUMBER.finditer(sentence):
        written = match["number"]
        if written[0].isdigit():
            value = Decimal(written.replace(".", "").replace("\u00a0", "").replace(",", "."))
        else:
            # numerals.py reads words with umlauts.
            word = re.sub(
                r"fuenf", "fünf", re.sub(r"zwoelf", "zwölf", re.sub(r"dreissig", "dreißig", written))
            )
            number = read_number(word)
            if number is None:
                continue
            value = Decimal(number)
        if match["thousand"]:
            value *= 1000
        unit = next(name for name in _UNITS if match[name])
        around = sentence[max(0, match.start() - 16) : match.end() + 24]
        # "40 € im Monat und 300 € im Jahr": only up to the next number.
        after = re.split(r"\d", around[match.end() - max(0, match.start() - 16) :])[0]
        before = re.split(r"\d", around[: match.start() - max(0, match.start() - 16)])[-1]
        near = f"{before} | {after}"
        found.append(
            Number(
                value,
                unit,
                at,
                match.start(),
                match.end(),
                monthly=_MONTHLY.search(near) is not None,
                weekly=_WEEKLY.search(near) is not None,
            )
        )
    return found
