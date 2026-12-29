"""Reads the annual tax certificate of a bank ("Steuerbescheinigung", official pattern Muster I).

The wording and the order of the lines are prescribed (BMF 16.05.2025, before that BMF 23.05.2022), only the
layout belongs to the bank. So a line counts only if its whole printed wording is found, and the number of the
Anlage KAP beside it has to fit the year. An amount that belongs to no known line is reported, never guessed.
Lines and texts are in catalogue/de/bank-certificate.yaml, the rules in docs/app/e6a-bank-certificate.md.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from steuerkern.geld import Euro
from steuerkern.yaml_loader import load_file

from opensteuer_app.rule_data import current, per_data_set
from opensteuer_app.wage_certificate import Word

__all__ = ["Found", "amount_of", "load_bank_lines", "load_tables", "read_bank_certificate"]

# Words of a picture below this are not certain.
_MIN_CONFIDENCE = 60
# A label wraps over at most so many printed rows.
_MAX_ROWS = 9
_AMOUNT = re.compile(r"([-+]?)(\d{1,3}(?:\.\d{3})+|\d+),(\d\d)(-?)")
# Printed like money, but not the way this pattern prints it: 1,234.56 or 1.234 without cents.
_ODD = re.compile(r"[-+]?\d{1,3}(?:[.,']\d{3})*(?:[.,]\d\d)?-?")
# The minus sign and the en dash.
_DASHES = {0x2212: "-", 0x2013: "-"}
_CURRENCY = {"EUR", "Euro", "€"}
_LEADER = re.compile(r"[.…_·]{2,}")
_LINE_NUMBER = re.compile(
    r"\(?Zeilen?\s*(\d{1,2}[a-z]?(?:\s*(?:oder|und|/|-|bis)\s*\d{1,2}[a-z]?)?)(?:\s*(?:der\s+)?Anlage\s*KAP\b)?\)?"
)
_NUMBERING = re.compile(r"^(?:\d{1,2}[.)]?|[a-z][.)]|[-\u2013•*·])\s+")
_OF_WHICH = re.compile(r"^(?:davon|darin enthalten)\s*:?\s*", re.IGNORECASE)
_FOOTNOTE = re.compile(r"(InvStG|EStG)\s?(?:[1-3]\)|\*+|(?<=InvStG)[1-3](?!\d)|(?<=InvStG\s)[1-3](?!\d))")
_ISIN = re.compile(r"\b[A-Z]{2}[A-Z0-9]{9}\d\b")
_YEAR = re.compile(r"kalenderjahr(20\d\d)")
_PERIOD = re.compile(
    r"Zeitraum\s*(?:vom\s*)?(\d\d?\.\d\d?\.(20\d\d))\s*(?:-|\u2013|bis)\s*(?:zum\s*)?(\d\d?\.\d\d?\.(20\d\d))"
)
_PAYMENT_DAY = re.compile(r"zahlungstag:?(\d{1,2}\.\d{1,2}\.(20\d\d))", re.IGNORECASE)
_PART = re.compile(r"(Seite|Blatt)?:?\s*\b(\d) von (\d)\b")
_PAGE = re.compile(r"\bSeite:? (\d{1,2}) (?:von|/) (\d{1,2})\b|\bSeite:? (\d{1,2})/(\d{1,2})\b")
_COMPANY = re.compile(
    r"\b(?:Bank|\w*bank|\w*Sparkasse|\w*sparkasse|AG|GmbH|eG|SE|KG|KGaA|N\.V\.|S\.A\.|Bausparkasse)\b"
)
_SALUTATION = re.compile(r"\b(?:Herrn?|Frau|Eheleute|Dr\.|Prof\.)\s+")
_TRUST = re.compile(
    r"treuhand(?:konto|depot)|niessbrauch(?:s?konto|s?depot)|ander(?:konto|depot)|wohnungseigentum"
)
_COMMUNITY = re.compile(r"gemeinschaft|\bGbR\b|\bNachlass\b|\bVerein\b|[Cc]lub\b")
_TICKED = re.compile(r"^\s*(?:[☒☑✓✔✗✘■]|\[?[xX]\]?\s)")


@dataclass
class Found:
    """What one certificate says. `lines` are (id, amount); only the church tax may come twice."""

    years: set[int] = field(default_factory=set)
    issuer: str | None = None
    holders: list[str] = field(default_factory=list)
    period: str | None = None
    part: tuple[int, int] | None = None
    lines: list[tuple[str, str]] = field(default_factory=list)
    unread: list[str] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)
    tables: list[str] = field(default_factory=list)
    # Reasons not to take the certificate at all, as stable codes.
    refused: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class _Row:
    words: list[Word]
    text: str = ""
    amounts: list[str] = field(default_factory=list)
    # Numbers that may be money but are not printed like it.
    odd: list[str] = field(default_factory=list)
    numbers: list[str] = field(default_factory=list)

    @property
    def printed(self) -> str:
        return " ".join(word.text for word in self.words)


# -- texts ------------------------------------------------------------------------------------------------


@per_data_set
def _definition() -> dict[str, Any]:
    return load_file(current().catalogue.joinpath("de", "bank-certificate.yaml"))


@per_data_set
def load_bank_lines(year: int) -> dict[str, dict[str, Any]]:
    """The lines of the pattern with the numbers of the Anlage KAP of the year."""
    definition = _definition()
    moved = definition["years"].get(year, {})
    unknown = moved.keys() - definition["lines"].keys()
    if unknown:
        raise ValueError(f"Unknown lines in bank-certificate.yaml: {sorted(unknown)}")
    return {
        name: {**line, "zeile": moved.get(name, line.get("zeile"))}
        for name, line in definition["lines"].items()
    }


@per_data_set
def load_tables() -> dict[str, dict[str, Any]]:
    return _definition()["tables"]


def _plain(text: str) -> str:
    """Only letters and digits, so that spaces, hyphens and line breaks do not matter."""
    text = _FOOTNOTE.sub(r"\1", unicodedata.normalize("NFKC", text))
    text = re.sub(r"\bi\. ?S\. ?d\.", "im Sinne des", text).lower()
    for umlaut, letters in (("ä", "a"), ("ö", "o"), ("ü", "u"), ("ß", "ss")):
        text = text.replace(umlaut, letters)
    text = re.sub(r"\babsatz\b", "abs", re.sub(r"\bnummer\b", "nr", text))
    return re.sub(r"[^a-z0-9]", "", text)


@per_data_set
def _targets(year: int) -> list[tuple[str, str]]:
    """Every permitted wording of every line, the longest first."""
    found = []
    for name, line in load_bank_lines(year).items():
        for first, *more in line["texts"]:
            wordings = [first]
            for text in more:
                wordings += [f"{wording} {text}" for wording in wordings]
            found += [(_plain(wording), name) for wording in wordings]
    return sorted(set(found), key=lambda each: (-len(each[0]), each[1]))


# -- rows -------------------------------------------------------------------------------------------------


def _decimal(text: str) -> str | None:
    match = _AMOUNT.fullmatch(text)
    if match is None or (match[1] and match[4]):
        return None
    minus = "-" if "-" in (match[1], match[4]) else ""
    return str(Euro(f"{minus}{match[2].replace('.', '')}.{match[3]}").betrag)


def _rows(words: Sequence[Word]) -> list[_Row]:
    """Words of one height, from top to bottom and from left to right."""
    rows: list[list[Word]] = []
    for word in sorted(words, key=lambda w: (w.page, w.y, w.x0)):
        last = rows[-1] if rows else None
        # The first word of a row decides, so that a row cannot creep down the page.
        if last and last[0].page == word.page and (word.y - last[0].y) * 2 < max(word.height, last[0].height):
            last.append(word)
        else:
            rows.append([word])
    return [_parse(sorted(row, key=lambda w: w.x0)) for row in rows]


def _money_words(words: list[Word]) -> list[Word]:
    """Joins what belongs to one amount: a minus or thousands set apart by a small gap, a glued currency."""
    result: list[Word] = []
    for word in words:
        text = unicodedata.normalize("NFKC", word.text).translate(_DASHES)
        text = re.sub(r"^(?:EUR|€)(?=[-+\d])|(?<=[\d-])(?:EUR|€)$", "", text)
        last = result[-1] if result else None
        near = last is not None and (word.x0 - last.x1) * 5 < 3 * word.height
        joined = None
        if last is not None and near and _AMOUNT.fullmatch(text):
            if last.text == "-":
                joined = last.text + text
            elif re.fullmatch(r"-?\d{1,3}", last.text) and re.match(r"\d{3},", text):
                joined = f"{last.text}{text}"
        elif last is not None and near and text == "-" and _AMOUNT.fullmatch(last.text):
            joined = last.text + text
        if joined and last is not None and _AMOUNT.fullmatch(joined):
            confidence = min(last.confidence, word.confidence)
            result[-1] = Word(word.page, last.x0, last.y0, word.x1, word.y1, joined, confidence)
        else:
            result.append(Word(word.page, word.x0, word.y0, word.x1, word.y1, text, word.confidence))
    return result


def _parse(words: list[Word]) -> _Row:
    row = _Row(words)
    kept: list[str] = []
    money = _money_words(words)
    for at, word in enumerate(money):
        following = money[at + 1].text if at + 1 < len(money) else ""
        amount = None if following.startswith("%") else _decimal(word.text)
        if amount is not None:
            (row.amounts if word.confidence >= _MIN_CONFIDENCE else row.odd).append(amount)
            continue
        if word.text in _CURRENCY or _LEADER.fullmatch(word.text):
            continue
        apart = at > 0 and word.x0 - money[at - 1].x1 > 3 * word.height
        last = all(later.text in _CURRENCY for later in money[at + 1 :])
        if apart and last and _ODD.fullmatch(word.text) and (at + 1 < len(money) or not word.text.isdigit()):
            row.odd.append(word.text)
            continue
        if apart and last and re.fullmatch(r"\d{1,6}", word.text):
            row.odd.append(word.text)
            continue
        kept.append(word.text)
    text = " ".join(kept)
    row.numbers = [re.sub(r"\s+", " ", match[1]) for match in _LINE_NUMBER.finditer(text)]
    row.text = _LINE_NUMBER.sub(" ", text).strip()
    return row


def _readings_of(row: _Row, first: bool) -> set[str]:
    """The row with and without what a bank may print before a label."""
    texts = {row.text, _NUMBERING.sub("", row.text)}
    if first:
        texts |= {_OF_WHICH.sub("", text) for text in texts}
    return {_plain(text) for text in texts}


def _covers(rows: list[_Row], start: int, wanted: str) -> int | None:
    """Index of the row where the wording ends that begins at `start`; it has to fill its rows completely."""
    end = None
    pending = {(start, wanted)}
    while pending:
        at, rest = pending.pop()
        if at >= len(rows) or at - start >= _MAX_ROWS:
            continue
        texts = _readings_of(rows[at], at == start)
        if texts == {""} and at > start:
            pending.add((at + 1, rest))
        for text in texts - {""}:
            if text == rest:
                end = at if end is None else min(end, at)
            elif rest.startswith(text):
                pending.add((at + 1, rest[len(text) :]))
    return end


# -- lines ------------------------------------------------------------------------------------------------


def _same_number(printed: str, wanted: str) -> bool:
    return re.findall(r"\d+[a-z]?", printed) == re.findall(r"\d+[a-z]?", wanted)


def _find_lines(rows: list[_Row], year: int, found: Found) -> None:
    lines, targets, tables = load_bank_lines(year), _targets(year), load_tables()
    hits: list[tuple[str, list[str]]] = []
    previous = ""
    table: str | None = None
    at = 0
    while at < len(rows):
        row = rows[at]
        matches = [
            (wanted, name, end) for wanted, name in targets if (end := _covers(rows, at, wanted)) is not None
        ]
        if not matches:
            table = _table_at(rows, at, tables) or table
            _unknown(row, table, tables, found)
            at += 1
            continue
        # The longest wording wins; lines of the same wording differ by their number or by what came before.
        wording, _, end = matches[0]
        names = [name for wanted, name, _ in matches if wanted == wording]
        after = _after(rows, end)
        numbers = [number for r in rows[at : after + 1] for number in r.numbers]
        name = _which(names, numbers, previous, lines)
        table = None
        amounts = [amount for r in rows[at : after + 1] for amount in r.amounts]
        odd = any(r.odd for r in rows[at : after + 1])
        wanted_number = lines[name]["zeile"]
        fits = not numbers or (wanted_number is not None and _same_number(numbers[0], wanted_number))
        if odd or not fits or len(amounts) > 1:
            found.unread.append(name)
        else:
            hits.append((name, amounts))
        previous = name
        at = after + 1
    _collect(hits, lines, found)


def _after(rows: list[_Row], end: int) -> int:
    """Rows below the wording that hold nothing but its number or its amount."""
    after = end
    while after + 1 < len(rows) and not _plain(rows[after + 1].text):
        after += 1
    return after


def _which(names: list[str], numbers: list[str], previous: str, lines: dict[str, dict[str, Any]]) -> str:
    if len(names) == 1:
        return names[0]
    for name in names:
        if numbers and _same_number(numbers[0], lines[name]["zeile"] or ""):
            return name
    # Without numbers: the taxes on an insurance stand directly below the one that begins them.
    below = {previous, lines.get(previous, {}).get("after")}
    for name in names:
        if lines[name].get("after") in below:
            return name
    return next(name for name in names if "after" not in lines[name])


def _table_at(rows: list[_Row], at: int, tables: dict[str, dict[str, Any]]) -> str | None:
    text = "".join(_plain(_NUMBERING.sub("", row.text)) for row in rows[at : at + 4])
    # A box to tick stands in front of these headings.
    return next((name for name, each in tables.items() if _plain(each["start"]) in text[:140]), None)


def _unknown(row: _Row, table: str | None, tables: dict[str, dict[str, Any]], found: Found) -> None:
    money = row.amounts or (row.odd and any(word.text in _CURRENCY for word in row.words))
    if not money:
        return
    if table is not None and (_ISIN.search(row.printed) or not _plain(row.text)):
        if table not in found.tables:
            found.tables.append(table)
        return
    found.unknown.append(" ".join(row.printed.split()))


def _collect(hits: list[tuple[str, list[str]]], lines: dict[str, dict[str, Any]], found: Found) -> None:
    printed = Counter(name for name, amounts in hits if amounts)
    for name, amounts in hits:
        line = lines[name]
        if name in found.unread or not amounts:
            continue
        twice = printed[name] > (2 if line.get("several") else 1)
        if twice or (Euro(amounts[0]) < Euro(0) and not line.get("negative")):
            found.unread.append(name)
        else:
            found.lines.append((name, amounts[0]))
    found.lines = [(name, amount) for name, amount in found.lines if name not in found.unread]
    found.unread = list(dict.fromkeys(found.unread))


# -- head -------------------------------------------------------------------------------------------------


def _head(rows: list[_Row], found: Found) -> bool:
    """Year, bank and names; False if this is no certificate."""
    texts = [row.printed for row in rows]
    title = next((n for n, text in enumerate(texts) if _plain(text).startswith("steuerbescheinigung")), None)
    whole = " ".join(texts)
    plain = _plain(whole)
    if title is None and "steuerbescheinigung" not in plain:
        return False
    if "einerleistendenkorperschaft" in plain or re.search(r"kapitalertrageimsinnedes43abs1satz1nr", plain):
        found.refused.append("other_pattern")
    if "bescheinigt" not in plain and not found.refused:
        return False
    found.years = {int(year) for year in _YEAR.findall(plain)}
    if period := _PERIOD.search(whole):
        found.period = f"{period[1]} - {period[3]}"
        found.years |= {int(period[2]), int(period[4])}
    single = _PAYMENT_DAY.search(re.sub(r"\s", "", whole))
    if single and not found.years:
        found.years = {int(single[2])}
        found.refused.append("single_payment")
    if not found.years and not found.refused:
        found.refused.append("year_unclear")
    if len(found.years) > 1 and "other_pattern" not in found.refused:
        found.refused.append("several_years")
    if title is not None:
        near = " ".join(texts[title : title + 3])
        parts = [(int(m[2]), int(m[3])) for m in _PART.finditer(near) if not m[1]]
        found.part = next((part for part in parts if part[1] > 1), None)
    if "wurdediesteuerbescheinigungberichtigt" in plain or "berichtigtesteuerbescheinigung" in _plain(
        " ".join(texts[: (title or 0) + 2])
    ):
        found.notes.append("corrected")
    _trust(rows, found)
    found.issuer = _issuer(rows[: title if title is not None else 12])
    found.holders = _holders(texts)
    if any(_COMMUNITY.search(name) for name in found.holders):
        found.refused.append("held_for_others")
    return True


def _trust(rows: list[_Row], found: Found) -> None:
    """An account held for somebody else. The pattern lists all kinds in one line with a box to tick."""
    for at, row in enumerate(rows):
        if _TRUST.fullmatch(_plain(row.printed)):
            found.refused.append("held_for_others")
            return
        plain = _plain(" ".join(each.printed for each in rows[at : at + 2]))
        if not _TRUST.search(_plain(row.printed)) or "steuerbescheinigungfurein" not in plain:
            continue
        kinds = len(set(re.findall(r"treuhand|niessbrauch|ander(?:konto|depot)|tafelgesch", plain)))
        if kinds <= 1 or _TICKED.match(row.printed):
            found.refused.append("held_for_others")
        elif not re.match(r"\s*[☐□◻❏❑]", row.printed):
            # The box is drawn, so nobody can tell from the text whether it is ticked.
            found.notes.append("trust_box")
        return


def _issuer(rows: list[_Row]) -> str | None:
    """The bank: the first part of the head that looks like the name of a company."""
    for row in rows:
        part: list[Word] = []
        for word in [*row.words, None]:
            if word is None or (part and word.x0 - part[-1].x1 > 2 * word.height):
                text = re.split(r"\s*[|·∙•,;]\s*", " ".join(w.text for w in part))[0]
                if _COMPANY.search(text) and len(text) <= 60 and not re.search(r"\d", text):
                    return text
                part = []
            if word is not None:
                part.append(word)
    return None


def _holders(texts: list[str]) -> list[str]:
    """The names between "Für" and "werden für das Kalenderjahr"."""
    end = next((n for n, text in enumerate(texts) if _plain(text).startswith("werdenfur")), None)
    if end is None:
        return []
    start = next((n for n in range(end - 1, max(-1, end - 8), -1) if re.match(r"Für\b", texts[n])), None)
    if start is None:
        return []
    names: list[str] = []
    for text in [re.sub(r"^Für\b:?\s*", "", texts[start]), *texts[start + 1 : end]]:
        for part in re.split(
            r"\s*,\s*|\s+und\s+|\s+u\.\s+|\s*[&/;]\s*|(?<=\w)\s+(?=(?:Herrn?|Frau)\s)", text
        ):
            if re.search(r"\d", part) or part.startswith("("):
                return _whole_names(names)
            name = _SALUTATION.sub("", part).strip()
            if name and name not in names:
                names.append(name)
    return _whole_names(names)


def _whole_names(names: list[str]) -> list[str]:
    """ "Mustermann, Max" is one person."""
    return [f"{names[1]} {names[0]}"] if len(names) == 2 and not any(" " in name for name in names) else names


# -- certificate ------------------------------------------------------------------------------------------


def _read(words: Sequence[Word], year: int) -> Found | None:
    found = Found()
    rows = _rows(words)
    if not _head(rows, found):
        return None
    printed_year = min(found.years, default=year)
    if {"other_pattern", "single_payment", "several_years"} & set(found.refused):
        return found
    _find_lines(rows, printed_year, found)
    pages = [(int(m[1] or m[3]), int(m[2] or m[4])) for row in rows for m in _PAGE.finditer(row.printed)]
    if pages and max(last for _, last in pages) > max(word.page for word in words) + 1:
        found.refused.append("pages_missing")
    return found


def _agreed(readings: Sequence[Found]) -> Found:
    """Two readings of a picture have to say the same; what differs is unread."""
    first, second = readings[0], readings[-1]
    if first is second:
        return first
    left, right = Counter(first.lines), Counter(second.lines)
    doubtful = {name for name, _ in ((left - right) + (right - left))}
    first.unread = list(dict.fromkeys([*first.unread, *second.unread, *sorted(doubtful)]))
    first.lines = [(name, amount) for name, amount in first.lines if name not in first.unread]
    first.unknown = list(dict.fromkeys([*first.unknown, *second.unknown]))
    first.tables = list(dict.fromkeys([*first.tables, *second.tables]))
    first.refused = list(dict.fromkeys([*first.refused, *second.refused]))
    first.notes = list(dict.fromkeys([*first.notes, *second.notes]))
    if first.years != second.years:
        first.years = set()
        first.refused.append("year_unclear")
    if first.holders != second.holders:
        first.holders = []
    if first.issuer != second.issuer:
        first.issuer = None
    return first


def read_bank_certificate(readings: Sequence[Sequence[Word]], year: int) -> Found | None:
    """What the certificate says; None if it is none. `year` counts only if the certificate names none."""
    found = [_read(words, year) for words in readings]
    if not found or any(each is None for each in found):
        return None
    result = _agreed([each for each in found if each is not None])
    if not result.lines and not result.unread and not result.refused:
        return None
    return result


def amount_of(found: Sequence[tuple[str, str]], name: str) -> Decimal:
    """The sum printed for a line, 0 if it is not there."""
    total = Euro(0)
    for line, amount in found:
        if line == name:
            total = total + Euro(amount)
    return total.betrag
