"""Gemeinsame Hilfen der Tests."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from steuerkern.regeln import RegelJahr, lade_regeljahr

BMF_VERZEICHNIS = Path(__file__).parent / "daten" / "bmf-est"
JAHRE = (2021, 2022, 2023, 2024, 2025, 2026)


def bmf_datensaetze(jahr: int) -> list[dict]:
    """Lädt die BMF-Fixtures; Zahlen kommen als Decimal, nie als float."""
    text = (BMF_VERZEICHNIS / f"{jahr}.json").read_text(encoding="utf-8")
    return json.loads(text, parse_float=Decimal)["records"]


def regeln_fuer(jahr: int) -> RegelJahr:
    return lade_regeljahr(jahr)
