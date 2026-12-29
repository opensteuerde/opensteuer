#!/usr/bin/env python3
"""Writes a wage tax certificate with invented people and amounts as PDF: `sample-certificate.py out.pdf`.

For tests and for trying out the import (docs/app/e4a-certificate-import.md). The layout follows the official
template: boxes on the left, numbered lines on the right, euro and cent in separate columns.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

A4 = (595, 842)
# (x, y from the top, size, text); right-aligned if the size is negative.
Text = tuple[float, float, float, str]
Line = tuple[float, float, float, float]

LINES = [
    ("1.", ["Bescheinigungszeitraum"]),
    ("2.", ["Zeiträume ohne Anspruch auf Arbeitslohn"]),
    ("", ["Großbuchstaben (S, M, F, FR)"]),
    ("3.", ["Bruttoarbeitslohn einschl. Sachbezüge"]),
    ("4.", ["Einbehaltene Lohnsteuer von 3."]),
    ("5.", ["Einbehaltener Solidaritätszuschlag von 3."]),
    ("6.", ["Einbehaltene Kirchensteuer des Arbeitnehmers von 3."]),
    (
        "7.",
        [
            "Einbehaltene Kirchensteuer des Ehegatten/Lebenspartners",
            "von 3. (nur bei Konfessionsverschiedenheit)",
        ],
    ),
    ("8.", ["In 3. enthaltene Versorgungsbezüge"]),
    ("9.", ["Versorgungsbezüge für mehrere Kalenderjahre", "(in 3. enthalten)"]),
    (
        "10.",
        [
            "Arbeitslohn für mehrere Kalenderjahre, Entschädigungen, z.B.",
            "Abfindungen (in 3. enthalten, ohne 9.)",
        ],
    ),
    ("11.", ["unbesetzt"]),
    ("12.", ["unbesetzt"]),
    ("13.", ["- 14. unbesetzt"]),
    ("15.", ["Leistungen, die dem Progressionsvorbehalt unterliegen", "(z.B.Lohnersatzleistungen)"]),
    ("15a.", ["(Saison-)Kurzarbeitergeld in 15. enthalten"]),
    ("16a", ["a) Doppelbesteuerungsabkommen (DBA)"]),
    ("16b", ["b) Auslandstätigkeitserlass"]),
    ("17.", ["Steuerfreie Arbeitgeberleistungen, die auf die", "Entfernungspauschale anzurechnen sind"]),
    (
        "18.",
        [
            "Pauschal mit 15 % besteuerte Arbeitgeberleistungen für",
            "Fahrten zwischen Wohnung und erster Tätigkeitsstätte",
        ],
    ),
    ("19.", ["unbesetzt"]),
    ("20.", ["Steuerfreie Verpflegungszuschüsse bei Auswärtstätigkeit"]),
    ("21.", ["Steuerfreie Arbeitgeberleistungen bei doppelter", "Haushaltsführung"]),
    ("22a", ["a) zur gesetzlichen Rentenversicherung"]),
    ("22b", ["b) an berufsständische Versorgungs-", "einrichtungen"]),
    ("23a", ["a) zur gesetzlichen Rentenversicherung"]),
    ("23b", ["b) an berufsständische Versorgungs-", "einrichtungen"]),
    ("24a", ["a) zur gesetzlichen Krankenversicherung"]),
    ("24b", ["b) zur privaten Krankenversicherung"]),
    ("24c", ["c) zur gesetzlichen Pflegeversicherung"]),
    ("25.", ["Arbeitnehmerbeiträge zur gesetzlichen Krankenversicherung"]),
    ("26.", ["Arbeitnehmerbeiträge zur sozialen Pflegeversicherung"]),
    ("27.", ["Arbeitnehmerbeiträge zur Arbeitslosenversicherung"]),
    ("28.", ["unbesetzt"]),
    ("29.", ["Bemessungsgrundlage für den Versorgungsfreibetrag zu 8."]),
    ("30.", ["Maßgebendes Kalenderjahr des Versorgungsbeginns zu 8.", "und/oder 9."]),
    (
        "31.",
        [
            "Zu 8. bei unterjähriger Zahlung: Erster und letzter Monat, für",
            "den Versorgungsbezüge gezahlt wurden",
        ],
    ),
    (
        "32.",
        [
            "Sterbegeld; Kapitalauszahlungen/Abfindungen und Nach-",
            "zahlungen von Versorgungsbezügen - in 3. und 8. enthalten",
        ],
    ),
    ("33.", ["unbesetzt"]),
    ("34.", ["Freibetrag DBA Türkei"]),
]
PRIVATE_INSURANCE = [
    "Beiträge zur privaten Kranken- und Pflege-Pflicht-",
    "versicherung oder Mindestvorsorgepauschale",
]
# Until 2024: pay taxed at the reduced rate stands beside the gross wage (Nr. 9 to 14); no Nr. 15a.
REDUCED_RATE_LAYOUT = {
    "3.": ["Bruttoarbeitslohn einschl. Sachbezüge ohne 9.", "und 10."],
    "9.": ["Ermäßigt besteuerte Versorgungsbezüge für", "mehrere Kalenderjahre"],
    "10.": [
        "Ermäßigt besteuerter Arbeitslohn für mehrere Kalenderjahre",
        "(ohne 9.) und ermäßigt besteuerte Entschädigungen",
    ],
    "11.": ["Einbehaltene Lohnsteuer von 9. und 10."],
    "12.": ["Einbehaltener Solidaritätszuschlag von 9. und 10."],
    "13.": ["Einbehaltene Kirchensteuer des Arbeitnehmers", "von 9. und 10."],
    "14.": [
        "Einbehaltene Kirchensteuer des Ehegatten/Lebenspartners",
        "von 9. und 10. (nur bei Konfessionsverschiedenheit)",
    ],
    "15.": [
        "(Saison-)Kurzarbeitergeld, Zuschuss zum Mutterschaftsgeld,",
        "Verdienstausfallentschädigung (Infektionsschutzgesetz),",
        "Aufstockungsbetrag und Altersteilzeitzuschlag",
    ],
    "19.": [
        "Steuerpflichtige Entschädigungen und Arbeitslohn für mehrere",
        "Kalenderjahre, die nicht ermäßigt besteuert wurden - in 3.",
        "enthalten",
    ],
    "28.": PRIVATE_INSURANCE,
}
GROUPS = {
    "16a": ["16. Steuerfreier", "Arbeitslohn", "nach"],
    "22a": ["22. Arbeitgeber-", "anteil/", "-zuschuss"],
    "23a": ["23. Arbeitnehmer-", "anteil"],
    "24a": ["24. Steuerfreie", "Arbeitgeber-", "zuschüsse"],
}
SAMPLE = {
    "1": "01.01.2025 - 31.12.2025",
    "letters": "M",
    "3": "51.266 00",
    "4": "8.013 00",
    "6": "721 17",
    "20": "336 00",
    "22a": "4.767 74",
    "23a": "4.767 74",
    "25": "4.383 24",
    "26": "1.230 38",
    "27": "666 46",
}


def write_pdf(texts: Sequence[Text], lines: Sequence[Line] = (), size: tuple[int, int] = A4) -> bytes:
    """A PDF of one page with Helvetica text; coordinates are points from the top left corner."""
    return write_pages([(texts, lines)], size)


def write_pages(pages: Sequence[tuple[Sequence[Text], Sequence[Line]]], size: tuple[int, int] = A4) -> bytes:
    count = len(pages)
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(count))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {count} >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    for index, (texts, lines) in enumerate(pages):
        content = [f"{x0} {size[1] - y0} m {x1} {size[1] - y1} l S".encode() for x0, y0, x1, y1 in lines]
        content.insert(0, b"0.5 w")
        for x, y, font_size, text in texts:
            left = x if font_size > 0 else x - _width(text, -font_size)
            raw = text.encode("cp1252")
            escaped = raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
            place = f"BT /F1 {abs(font_size)} Tf {left:.2f} {size[1] - y:.2f} Td (".encode()
            content.append(place + escaped + b") Tj ET")
        stream = b"\n".join(content)
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {size[0]} {size[1]}] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * index} 0 R >>".encode()
        )
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    return assemble(objects)


def assemble(objects: Sequence[bytes], trailer: bytes = b"") -> bytes:
    """Numbers the objects and adds the cross-reference table; the first object is the catalogue."""
    data = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(data))
        data += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    table = b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    table += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    end = b"trailer\n<< /Size %d /Root 1 0 R %s >>\nstartxref\n%d\n%%%%EOF\n"
    return data + table + end % (len(objects) + 1, trailer, len(data))


def _width(text: str, font_size: float) -> float:
    """Width in Helvetica for the characters of an amount or a date."""
    narrow = {".": 278, ",": 278, " ": 278, "-": 333}
    return sum(narrow.get(char, 556) for char in text) * font_size / 1000


def _layout(year: int) -> list[tuple[str, list[str]]]:
    """Numbers and labels of the official template of the year."""
    if year == 2025:
        return [(number, PRIVATE_INSURANCE if number == "28." else label) for number, label in LINES]
    if year > 2025:
        return LINES
    numbers = [number for number, _ in LINES if number != "15a."]
    numbers.insert(numbers.index("15."), "14.")
    labels = dict(LINES) | REDUCED_RATE_LAYOUT
    if year < 2024:
        labels["33."] = ["Ausgezahltes Kindergeld"]
    return [(number, labels[number]) for number in numbers]


def certificate(
    values: dict[str, str],
    year: int = 2025,
    employer: Sequence[str] = (
        "Muster GmbH",
        "Beispielweg 1",
        "12345 Musterstadt",
        "Steuernummer 00/000/00000",
    ),
    tax_class: str = "1",
    allowance: str = "",
    extra: Sequence[tuple[str, str]] = (),
) -> tuple[list[Text], list[Line]]:
    """Texts and rules of a page like the official template. An amount is written as `51.266 00`."""
    left, sub, box, cent, right = 308, 360, 491, 564, 586
    texts: list[Text] = [
        (48, 34, 17, f"Ausdruck der elektronischen Lohnsteuerbescheinigung für {year}"),
        (48, 48, 11, "Nachstehende Daten wurden maschinell an die Finanzverwaltung übertragen."),
        (60, 105, 10, "Erika Musterfrau"),
        (60, 118, 10, "Beispielstraße 2"),
        (60, 131, 10, "12345 Musterstadt"),
        (48, 255, 8.5, "Datum:"),
        (160, 255, 8.5, f"15.01.{year + 1}"),
        (48, 270, 8.5, "Identifikationsnummer:"),
        (160, 270, 8.5, "00 000 000 000"),
        (48, 285, 8.5, "Personalnummer:"),
        (160, 285, 8.5, "4711"),
        (48, 300, 8.5, "Geburtsdatum:"),
        (160, 300, 8.5, "01.01.1990"),
        (76, 402, 7, "Steuerklasse/Faktor"),
        (76, 420, 10, tax_class),
        (66, 456, 7, "Zahl der Kinderfreibeträge"),
        (69, 513, 7, "Steuerfreier Jahresbetrag"),
        (76, 531, 10, allowance),
        (65, 570, 7, "Jahreshinzurechnungsbetrag"),
        (71, 627, 7, "Kirchensteuermerkmale"),
        (76, 645, 10, "ev"),
        (48, 674, 8.5, "Anschrift und Steuernummer des Arbeitgebers:"),
    ]
    texts += [(48, 690 + 13 * i, 10, line) for i, line in enumerate(employer)]
    height = 17
    y = 78
    rules: list[Line] = [(left, y, right, y)]
    top = y
    for number, label in [*_layout(year), *(("", [text]) for text, _ in extra)]:
        if number == "3.":
            texts += [(520, y + 8, 6, "EUR"), (570, y + 8, 6, "Ct")]
            y += 10
            rules.append((left, y, right, y))
        marked = number[-1:] in {"a", "b", "c"}
        for i, part in enumerate(GROUPS.get(number, [])):
            texts.append((left + 3 + (9 if i else 0), y + 14 + 7 * i, 6, part))
        if number and not marked:
            texts.append((left + 3, y + (7 if len(label) > 1 else 11), 6, number))
        for i, part in enumerate(label):
            x = sub if marked else left + 16
            texts.append((x + (8 if marked and i else 0), y + (7 if len(label) > 1 else 11) + 7 * i, 6, part))
        key = number.strip(".") if number else "letters"
        value = values.get(key, "") if label[0] not in dict(extra) else dict(extra)[label[0]]
        amount = value.rsplit(" ", 1)
        if len(amount) == 2 and len(amount[1]) == 2 and amount[1].isdigit() and key != "31":
            texts += [(cent - 4, y + 12, -9, amount[0]), (cent + 5, y + 12, 9, amount[1])]
        elif value:
            texts.append((box + 5, y + 12, 8 if key == "1" else 9, value))
        y += height
        rules.append((sub - 3 if number in {"16a", "22a", "23a", "24a", "24b"} else left, y, right, y))
    rules += [(left, top, left, y), (box, top, box, y), (right, top, right, y), (cent, top + 51, cent, y)]
    texts.append(
        (left + 3, y + 7, 6, "Finanzamt, an das die Lohnsteuer abgeführt wurde (Name und vierstellige Nr.)")
    )
    texts.append((left + 3, y + 17, 8, "Musterstadt 1234"))
    return [text for text in texts if text[3]], rules


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--year", type=int, default=2025)
    args = parser.parse_args()
    values = {key: text.replace("2025", str(args.year)) for key, text in SAMPLE.items()}
    args.out.write_bytes(write_pdf(*certificate(values, args.year)))


if __name__ == "__main__":
    main()
