#!/usr/bin/env python3
"""Platzhalter-Sperre: Markierungen für offene Arbeit, übersprungene Tests und leere Testkörper.

Geprüft werden Code, Skripte, Tests und Konfiguration (py, sh, toml, yaml, yml, json außer Testdaten);
`docs/`, Doku (md), LICENSES, Lockdatei und Testdaten sind ausgenommen. Keine geprüfte Datei heißt Fehler.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
ENDUNGEN = {".py", ".sh", ".toml", ".yaml", ".yml", ".json"}
AUSGENOMMEN = {
    "docs",
    "LICENSES",
    ".git",
    ".venv",
    "node_modules",
    ".omc",
    ".ruff_cache",
    ".pytest_cache",
    ".hypothesis",
}
AUSGENOMMENE_DATEIEN = {"uv.lock", "pruefe-platzhalter.py"}

# Muster werden zusammengesetzt, damit dieses Skript sich nicht selbst meldet.
MUSTER = [
    (re.compile(r"\b" + "TO" + "DO" + r"\b", re.IGNORECASE), "offene Aufgabe"),
    (re.compile(r"\b" + "FIX" + "ME" + r"\b", re.IGNORECASE), "offener Fehler"),
    (re.compile(r"\b" + "X" * 3 + r"\b", re.IGNORECASE), "Platzhaltermarke"),
    (re.compile(r"pytest\." + "skip"), "übersprungener Test"),
    (re.compile(r"mark\." + "skip"), "übersprungener Test"),
    (re.compile(r"pytest\." + "importor" + "skip"), "übersprungener Test"),
    (re.compile(r"unittest\." + "skip"), "übersprungener Test"),
    (re.compile(r"\." + "only" + r"\b"), "fokussierter Test"),
    (re.compile(r"\bx" + "fail" + r"\b"), "erwarteter Fehlschlag"),
    (re.compile(r"raise\s+" + "NotImple" + "mentedError"), "nicht implementierter Zweig"),
]


def _leer(funktion: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Leer: nur Docstring, `pass`, `...` oder ein bloßes `return` (Konstanten-Ausdrücke zählen nicht)."""
    return all(
        isinstance(k, ast.Pass)
        or (isinstance(k, ast.Expr) and isinstance(k.value, ast.Constant))
        or (isinstance(k, ast.Return) and (k.value is None or isinstance(k.value, ast.Constant)))
        for k in funktion.body
    )


def leere_testkoerper(quelltext: str, name: str) -> list[str]:
    funde = []
    for knoten in ast.walk(ast.parse(quelltext)):
        if (
            isinstance(knoten, ast.FunctionDef | ast.AsyncFunctionDef)
            and knoten.name.startswith("test")
            and _leer(knoten)
        ):
            funde.append(f"{name}:{knoten.lineno}: leerer Testkörper {knoten.name}")
    return funde


def dateien() -> list[Path]:
    ergebnis = []
    for pfad in sorted(WURZEL.rglob("*")):
        teile = pfad.relative_to(WURZEL).parts
        if not pfad.is_file() or pfad.suffix not in ENDUNGEN or pfad.name in AUSGENOMMENE_DATEIEN:
            continue
        if AUSGENOMMEN & set(teile) or "daten" in teile or teile[:2] == ("web", "dist"):
            continue
        ergebnis.append(pfad)
    return ergebnis


def main() -> int:
    geprueft = dateien()
    funde: list[str] = []
    for pfad in geprueft:
        name = str(pfad.relative_to(WURZEL))
        text = pfad.read_text(encoding="utf-8")
        for nummer, zeile in enumerate(text.splitlines(), start=1):
            funde += [f"{name}:{nummer}: {grund}" for muster, grund in MUSTER if muster.search(zeile)]
        if pfad.suffix == ".py" and "tests" in pfad.parts:
            funde += leere_testkoerper(text, name)
    if funde:
        print("\n".join(funde))
        print(f"Platzhalterprüfung: {len(funde)} Funde")
        return 1
    if not geprueft:
        print("Platzhalterprüfung: keine Dateien gefunden")
        return 1
    print(f"Platzhalterprüfung: {len(geprueft)} Dateien ohne Funde")
    return 0


if __name__ == "__main__":
    sys.exit(main())
