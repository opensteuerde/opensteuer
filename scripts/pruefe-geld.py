#!/usr/bin/env python3
"""Geldprüfung (AST): in `pakete/**/src` kein float, kein round(), kein Decimal(<float>).

Gemeldet werden float-Literale, `float(...)`, `round(...)`, `Decimal(...)` mit einem float-Literal oder
`float(...)` als Argument, die Division `/` außerhalb von `steuerkern/geld.py` (Division nur über die
Hilfen dort), `import math`, `import fractions` und `json.load(s)` ohne `parse_float=Decimal`.
Keine geprüfte Datei heißt Fehler.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent


def _ist_float(knoten: ast.AST) -> bool:
    if isinstance(knoten, ast.Constant):
        return isinstance(knoten.value, float)
    if isinstance(knoten, ast.UnaryOp):
        return _ist_float(knoten.operand)
    return isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Name) and knoten.func.id == "float"


GESPERRTE_MODULE = {"math", "fractions"}


def _ist_json_laden(aufruf: ast.Call) -> bool:
    ziel = aufruf.func
    return (
        isinstance(ziel, ast.Attribute)
        and ziel.attr in {"load", "loads"}
        and isinstance(ziel.value, ast.Name)
        and ziel.value.id == "json"
    )


def _hat_parse_float(aufruf: ast.Call) -> bool:
    return any(
        k.arg == "parse_float" and isinstance(k.value, ast.Name) and k.value.id == "Decimal"
        for k in aufruf.keywords
    )


def pruefe_quelle(quelltext: str, name: str) -> list[str]:
    baum = ast.parse(quelltext, filename=name)
    funde: list[str] = []
    teilen_erlaubt = name.replace("\\", "/").endswith("steuerkern/geld.py")
    for knoten in ast.walk(baum):
        zeile = getattr(knoten, "lineno", 0)
        if (
            isinstance(knoten, ast.BinOp | ast.AugAssign)
            and isinstance(knoten.op, ast.Div)
            and not teilen_erlaubt
        ):
            funde.append(f"{name}:{zeile}: Division `/` außerhalb von steuerkern.geld (geteilt_durch nutzen)")
        elif isinstance(knoten, ast.Import):
            funde += [
                f"{name}:{zeile}: import {a.name} (gesperrt)"
                for a in knoten.names
                if a.name.split(".")[0] in GESPERRTE_MODULE
            ]
        elif isinstance(knoten, ast.ImportFrom):
            if (knoten.module or "").split(".")[0] in GESPERRTE_MODULE:
                funde.append(f"{name}:{zeile}: from {knoten.module} (gesperrt)")
        elif isinstance(knoten, ast.Call) and _ist_json_laden(knoten) and not _hat_parse_float(knoten):
            funde.append(f"{name}:{zeile}: json.load(s) ohne parse_float=Decimal")
        if isinstance(knoten, ast.Constant) and isinstance(knoten.value, float):
            funde.append(f"{name}:{zeile}: float-Literal {knoten.value!r}")
        elif isinstance(knoten, ast.Call):
            ziel = knoten.func
            bezeichner = ziel.id if isinstance(ziel, ast.Name) else getattr(ziel, "attr", "")
            if bezeichner == "float":
                funde.append(f"{name}:{zeile}: float(...)")
            elif bezeichner == "round":
                funde.append(f"{name}:{zeile}: round(...)")
            elif bezeichner == "Decimal" and any(_ist_float(a) for a in knoten.args):
                funde.append(f"{name}:{zeile}: Decimal(<float>)")
    return funde


def main() -> int:
    dateien = sorted(WURZEL.glob("pakete/*/src/**/*.py"))
    funde: list[str] = []
    for datei in dateien:
        funde += pruefe_quelle(datei.read_text(encoding="utf-8"), str(datei.relative_to(WURZEL)))
    if funde:
        print("\n".join(funde))
        print(f"Geldprüfung: {len(funde)} Verstöße")
        return 1
    if not dateien:
        print("Geldprüfung: keine Quelldateien gefunden")
        return 1
    print(f"Geldprüfung: {len(dateien)} Dateien ohne float, round() und Decimal(<float>)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
