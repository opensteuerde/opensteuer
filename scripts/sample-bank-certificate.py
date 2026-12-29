#!/usr/bin/env python3
"""Writes the tax certificate of an invented bank as PDF: `sample-bank-certificate.py out.pdf`.

For tests and for trying out the import (docs/app/e6a-bank-certificate.md). The wording is that of the
official pattern (Muster I of BMF 23.05.2022 for income up to 2025, of BMF 16.05.2025 from 2026), typed off
here on its own and not taken from the reader. People, banks and amounts are invented. Layouts:

- `pattern`: like the printed pattern, the number of the Anlage KAP below every line;
- `table`: number, wording and amount in columns, words divided at the end of a row, minus behind the amount;
- `short`: one row for each line, no numbers, the euro sign glued to the amount.
"""

from __future__ import annotations

import argparse
import importlib.util
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType


def _writer() -> ModuleType:
    path = Path(__file__).resolve().with_name("sample-certificate.py")
    spec = importlib.util.spec_from_file_location("sample_certificate_writer", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


writer = _writer()

INCOME = [
    "Höhe der Kapitalerträge",
    "nach Berücksichtigung der teilweisen Steuerfreistellung im Sinne des § 20 Abs. 1 Nr. 6 Satz 9",
    "EStG",
    "(ohne Kapitalerträge aus Lebensversicherungen im Sinne des § 20 Abs. 1 Nr. 6 Satz 2 EStG)",
]
# (name, number until 2025, number from 2026, printed rows until 2025, printed rows from 2026 if they differ)
Entry = tuple[str, str, str, list[str], list[str] | None]
LINES: list[Entry] = [
    ("income", "7", "7", INCOME, None),
    (
        "share_gain",
        "8",
        "8",
        ["davon: Gewinn aus Aktienveräußerungen im Sinne des", "§ 20 Abs. 2 Satz 1 Nr. 1 EStG"],
        ["davon: Gewinne aus der Veräußerung von Aktien", "im Sinne des § 20 Abs. 2 Satz 1 Nr. 1 EStG"],
    ),
    (
        "derivative_gain",
        "9",
        "",
        [
            "davon: Einkünfte aus Stillhalterprämien im Sinne des",
            "§ 20 Abs. 1 Nr. 11 EStG und Gewinne aus",
            "Termingeschäften im Sinne des",
            "§ 20 Abs. 2 Satz 1 Nr. 3 EStG",
        ],
        None,
    ),
    (
        "old_fund",
        "10",
        "9",
        [
            "davon: Gewinne aus der Veräußerung bestandsgeschützter",
            "Alt-Anteile im Sinne des § 56 Abs. 6 Satz 1 Nr. 2 InvStG1",
            "(nach Teilfreistellung)",
        ],
        None,
    ),
    (
        "substitute",
        "11",
        "10",
        [
            "Ersatzbemessungsgrundlage im Sinne des § 43a Abs. 2 Satz 7, 10, 13 und 14 EStG",
            "nach Teilfreistellung und im Sinne des § 56 Abs. 3 Satz 4 InvStG",
            "Enthalten in den bescheinigten Kapitalerträgen",
        ],
        None,
    ),
    (
        "other_loss",
        "12",
        "11",
        ["Höhe des nicht ausgeglichenen Verlustes ohne Verlust aus der Veräußerung", "von Aktien"],
        None,
    ),
    (
        "share_loss",
        "13",
        "12",
        [
            "Höhe des nicht ausgeglichenen Verlustes aus der Veräußerung von Aktien im Sinne",
            "des § 20 Abs. 2 Satz 1 Nr. 1 EStG",
        ],
        None,
    ),
    ("derivative_loss", "14", "", ["Höhe des Verlustes im Sinne des § 20 Abs. 6 Satz 5 EStG"], None),
    ("worthless_loss", "15", "", ["Höhe des Verlustes im Sinne des § 20 Abs. 6 Satz 6 EStG"], None),
    (
        "allowance",
        "16 oder 17",
        "13 oder 14",
        ["Höhe des in Anspruch genommenen Sparer-Pauschbetrages"],
        None,
    ),
    (
        "insurance",
        "30",
        "26",
        [
            "Höhe der Kapitalerträge aus Lebensversicherungen im Sinne",
            "des § 20 Abs. 1 Nr. 6 Satz 2 EStG nach Berücksichtigung der",
            "teilweisen Steuerfreistellung im Sinne des § 20 Abs. 1 Nr. 6 Satz 9 EStG",
        ],
        None,
    ),
    ("insurance_tax", "43", "45", ["einbehaltene Kapitalertragsteuer"], None),
    ("insurance_soli", "44", "46", ["Solidaritätszuschlag"], None),
    ("insurance_church", "45", "47", ["Kirchensteuer zur Kapitalertragsteuer"], None),
    ("tax", "37", "39", ["Kapitalertragsteuer"], None),
    ("soli", "38", "40", ["Solidaritätszuschlag"], None),
    ("church", "39", "41", ["Kirchensteuer zur Kapitalertragsteuer"], None),
    ("church_2", "39", "41", ["Kirchensteuer zur Kapitalertragsteuer"], None),
    ("foreign_credited", "40", "42", ["Summe der angerechneten ausländischen Steuer"], None),
    (
        "foreign_open",
        "41",
        "43",
        ["Summe der anrechenbaren noch nicht angerechneten ausländischen Steuer"],
        None,
    ),
    (
        "accumulated",
        "",
        "",
        [
            "Summe der als zugeflossen geltenden, noch nicht dem Steuerabzug unterworfenen Erträge aus",
            "Anteilen an ausländischen Investmentfonds im Sinne des § 7 Abs. 1 Satz 1 Nr. 3 InvStG 2004",
            "in Verbindung mit § 56 Abs. 3 Satz 6 InvStG",
        ],
        None,
    ),
    (
        "share_gain_before",
        "",
        "",
        [
            "Gewinn aus Aktienveräußerungen im Sinne des § 20 Abs. 2 Satz 1",
            "Nr. 1 EStG vor Verrechnung mit sonstigen Verlusten",
            "im Sinne des § 20 Abs. 2 EStG",
        ],
        [
            "Gewinne aus der Veräußerung von Aktien im Sinne",
            "des § 20 Abs. 2 Satz 1 Nr. 1 EStG vor Verrechnung mit sonstigen",
            "Verlusten im Sinne des § 20 Abs. 2 EStG",
        ],
    ),
    (
        "compensation",
        "35 oder 36",
        "37 oder 38",
        ["Entschädigungen, die als Ersatz für entgangene oder entgehende Einnahmen gewährt wurden"],
        None,
    ),
]
# The boilerplate of the pattern, which holds the words of the lines but no amounts of its own.
FOOTNOTE = [
    "1Die ausgewiesenen Gewinne sind nach § 56 Abs. 6 Satz 1 Nr. 2 InvStG steuerfrei, soweit die insgesamt",
    "ab dem 1. Januar 2018 eingetretenen und durch Veräußerung realisierten Wertveränderungen den",
    "persönlichen Freibetrag von 100.000 € nicht übersteigen.",
]
NEGATIVE = [
    "Wir weisen Sie darauf hin, dass Sie bei negativem Ausweis verpflichtet sind, die hieraus resultierenden",
    "Erträge in Ihrer Einkommensteuererklärung - Zeile 19 der Anlage KAP - gemäß § 32d Abs. 3 EStG",
    "anzugeben.",
]
ABOUT_ACCUMULATED = [
    "(Diese Summe ist in der bescheinigten Höhe der Kapitalerträge enthalten und in der Anlage KAP von der",
    "Höhe der Kapitalerträge abzuziehen.)",
]
SAMPLE = {
    "income": "1.834,56",
    "share_gain": "412,30",
    "allowance": "1.000,00",
    "tax": "208,64",
    "soli": "11,47",
    "foreign_open": "0,00",
}
LAYOUTS = ("pattern", "table", "short")
_LEFT, _RIGHT, _BOTTOM = 56, 540, 780

Pages = list[tuple[list[tuple[float, float, float, str]], list[tuple[float, float, float, float]]]]


class _Paper:
    """Texts from top to bottom over as many pages as they need."""

    def __init__(self) -> None:
        self.pages: Pages = [([], [])]
        self.y = 60

    def room(self, height: int) -> None:
        if self.y + height > _BOTTOM:
            self.pages.append(([], []))
            self.y = 60

    def put(self, x: float, size: float, text: str, y: float | None = None) -> None:
        self.pages[-1][0].append((x, self.y if y is None else y, size, text))

    def rule(self) -> None:
        self.pages[-1][1].append((_LEFT, self.y, _RIGHT, self.y))

    def down(self, by: int = 12) -> None:
        self.y += by


def _head(
    paper: _Paper, year: int, bank: str, holders: Sequence[str], title: str, mark: str, when: str
) -> None:
    paper.put(_LEFT, 14, bank)
    paper.put(400, 8, "Kundenservice 0800 000 00 00")
    paper.down(12)
    paper.put(400, 8, f"Erstellt am 15.03.{year + 1}")
    paper.down(40)
    paper.put(_LEFT, 7, f"{bank} · Beispielplatz 1 · 12345 Musterstadt")
    for text in (*holders, "Beispielstraße 2", "12345 Musterstadt"):
        paper.down(14)
        paper.put(_LEFT, 10, text)
    paper.down(40)
    paper.put(_LEFT, 14, title)
    paper.down(22)
    paper.put(_LEFT, 9, "Bescheinigung für alle Privatkonten und/oder -depots")
    if mark:
        paper.down(14)
        paper.put(_LEFT, 9, mark)
    paper.down(20)
    paper.put(_LEFT, 9, "Für")
    paper.down(13)
    paper.put(_LEFT, 9, f"{', '.join(holders)}, Beispielstraße 2, 12345 Musterstadt")
    paper.down(13)
    paper.put(
        _LEFT, 6, "(Name und Anschrift der Gläubigerin/des Gläubigers/der Gläubiger der Kapitalerträge)"
    )
    paper.down(16)
    paper.put(_LEFT, 9, f"werden {when} folgende Angaben bescheinigt:")
    paper.down(26)


def _pattern(paper: _Paper, name: str, number: str, rows: list[str], amount: str) -> None:
    paper.room(14 * len(rows) + 26)
    if name in ("accumulated", "share_gain_before", "compensation"):
        paper.put(_LEFT, 9, "nur nachrichtlich:")
        paper.down()
    inset = 14 if rows[0].startswith(("davon", "einbehaltene")) or name.startswith("insurance_") else 0
    # The amount of the first line stands beside its first row, the others beside the last one.
    beside = 0 if name == "income" else len(rows) - 1
    for at, text in enumerate(rows):
        paper.put(_LEFT + inset, 9, text)
        if at == beside:
            paper.put(_RIGHT, -9, amount)
            paper.put(_RIGHT + 4, 9, "EUR")
        paper.down()
    if number:
        paper.put(_LEFT + inset, 9, f"Zeile {number} Anlage KAP")
        paper.down()
    paper.down(8)
    after = {"old_fund": FOOTNOTE, "foreign_open": NEGATIVE, "accumulated": ABOUT_ACCUMULATED}.get(name, [])
    for text in after:
        paper.put(_LEFT + 14, 7, text)
        paper.down(9)


def _wrapped(text: str, width: int) -> list[str]:
    """Rows of at most `width` characters; long words are divided like on paper."""
    rows, row = [], ""
    for word in text.split():
        free = width - len(row) - 1
        if len(word) <= free:
            row = f"{row} {word}".strip()
        elif len(word) > 14 and free > 6 and word[: free - 1].isalpha() and word.isalpha():
            rows.append(f"{row} {word[: free - 1]}-")
            row = word[free - 1 :]
        else:
            rows.append(row)
            row = word
    return [*rows, row]


def _table(paper: _Paper, number: str, rows: list[str], amount: str) -> None:
    text = _wrapped(" ".join(rows), 62)
    height = 12 * len(text) + 8
    paper.room(height + 12)
    paper.rule()
    paper.down(12)
    # The number and the amount stand in the middle of their cell.
    middle = paper.y + 6 * (len(text) - 1)
    if number:
        paper.put(_LEFT, 8, f"Zeile {number}", middle)
    minus = f"{amount[1:]}-" if amount.startswith("-") else amount
    paper.put(_RIGHT, -9, minus, middle)
    for row in text:
        paper.put(_LEFT + 90, 9, row)
        paper.down()
    paper.down(-4)


def bank_certificate(
    amounts: dict[str, str],
    year: int = 2025,
    layout: str = "pattern",
    *,
    bank: str = "Musterbank AG",
    holders: Sequence[str] = ("Erika Musterfrau",),
    title: str = "Steuerbescheinigung",
    mark: str = "",
    when: str = "",
    extra: Sequence[tuple[str, str]] = (),
    wordings: dict[str, list[str]] | None = None,
    numbers: dict[str, str] | None = None,
    lost_pages: int = 0,
) -> bytes:
    """The PDF. A line without an amount in `amounts` is left out, as Rn. 3 of the letter allows."""
    paper = _Paper()
    _head(paper, year, bank, holders, title, mark, when or f"für das Kalenderjahr {year}")
    if layout == "table":
        for x, size, text in ((_LEFT, 8, "Anlage KAP"), (_LEFT + 90, 8, "Bezeichnung"), (_RIGHT, 8, "")):
            paper.put(x, size, text)
        paper.put(_RIGHT - 58, 8, "Betrag in EUR")
        paper.down(6)
    for name, until_2025, from_2026, before, now in LINES:
        if name not in amounts:
            continue
        rows = (wordings or {}).get(name) or (now if year > 2025 and now else before)
        number = (numbers or {}).get(name) or (from_2026 if year > 2025 else until_2025)
        if layout == "pattern":
            _pattern(paper, name, number, rows, amounts[name])
        elif layout == "table":
            _table(paper, number, rows, amounts[name])
        else:
            # Long wordings are set small enough to fit.
            text = " ".join(rows[:1] if name == "income" else rows).replace("InvStG1", "InvStG")
            paper.room(16)
            paper.put(_LEFT, 9 if len(text) < 80 else 4.5, text)
            paper.put(_RIGHT, -9, amounts[name])
            paper.put(_RIGHT + 0.5, 9, "€")
            paper.down(16)
        if name in ("church", "church_2"):
            paper.put(_LEFT, 8, "kirchensteuererhebende Religionsgemeinschaft")
            paper.put(400, 8, "Bistum Musterstadt" if name == "church" else "Landeskirche Muster")
            paper.down(16)
    for text, amount in extra:
        paper.room(16)
        paper.down(6)
        paper.put(_LEFT, 8, text)
        paper.put(_RIGHT, -8, amount)
        paper.put(_RIGHT + 4, 8, "EUR")
        paper.down(10)
    count = len(paper.pages)
    for at, (texts, _) in enumerate(paper.pages, start=1):
        texts.append((_LEFT, 815, 7, "Dieser Beleg wurde maschinell erstellt und wird nicht unterschrieben."))
        texts.append((500, 815, 7, f"Seite {at} von {count}"))
    return writer.write_pages(paper.pages[: count - lost_pages])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--year", type=int, default=2025)
    parser.add_argument("--layout", choices=LAYOUTS, default="pattern")
    args = parser.parse_args()
    args.out.write_bytes(bank_certificate(SAMPLE, args.year, args.layout))


if __name__ == "__main__":
    main()
