"""German numbers written as words, as a recogniser often writes them down."""

from __future__ import annotations

__all__ = ["read_number"]

_ONES = {
    **{"null": 0, "ein": 1, "eins": 1, "eine": 1, "einen": 1, "einem": 1, "einer": 1, "zwei": 2, "zwo": 2},
    **{"drei": 3, "vier": 4, "fünf": 5, "sechs": 6, "sieben": 7, "acht": 8, "neun": 9, "zehn": 10, "elf": 11},
    **{"zwölf": 12, "dreizehn": 13, "vierzehn": 14, "fünfzehn": 15, "sechzehn": 16, "siebzehn": 17},
    **{"achtzehn": 18, "neunzehn": 19},
}
_TENS = {
    **{"zwanzig": 20, "dreißig": 30, "vierzig": 40, "fünfzig": 50, "sechzig": 60, "siebzig": 70},
    **{"achtzig": 80, "neunzig": 90},
}
# "ein Auto" is no number.
_ARTICLES = frozenset({"ein", "eine", "einen", "einem", "einer"})


def _below_hundred(word: str) -> int | None:
    if word in _ONES:
        return _ONES[word]
    if word in _TENS:
        return _TENS[word]
    ones, joined, tens = word.partition("und")
    if joined and tens in _TENS and _ONES.get(ones, 10) < 10:
        return _TENS[tens] + _ONES[ones]
    return None


def read_number(word: str) -> int | None:
    """ "vierundzwanzig" -> 24, "zweitausenddreihundert" -> 2300; None for anything else."""
    word = word.lower()
    if not word or word in _ARTICLES:
        return None
    total = 0
    for name, size in (("tausend", 1000), ("hundert", 100)):
        head, found, rest = word.partition(name)
        if found:
            many = 1 if not head else (_hundreds(head) if size == 1000 else _below_hundred(head))
            if many is None or many == 0:
                return None
            total, word = total + many * size, rest.removeprefix("und")
    if not word:
        return total
    last = _below_hundred(word)
    return None if last is None else total + last


def _hundreds(word: str) -> int | None:
    head, found, rest = word.partition("hundert")
    if not found:
        return _below_hundred(word)
    many = _below_hundred(head) if head else 1
    last = _below_hundred(rest.removeprefix("und")) if rest else 0
    return None if many is None or last is None else many * 100 + last
