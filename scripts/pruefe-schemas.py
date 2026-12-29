#!/usr/bin/env python3
"""Prüft alle Regeldateien (`regeln/<jahr>/*.yaml`) und alle Tipps (`tipps/*.yaml`) gegen ihr Schema.

Schema der Regeldatei: `regeln/schema/<name>.schema.json` zum Dateinamen `<name>.yaml`, sonst
`regeln/schema/parameters.schema.json` (parameter files; `topic` and `year` must match file name and folder).
Schema der Tipps: `tipps/schema.json`. Keine Datei geprüft heißt Fehler.

Das Tippschema ist streng und wird nicht aufgeweicht. Bekannte Abweichungen einzelner Tipps stehen in
`tipps/schema-abweichungen.txt` (eine Zeile je Verstoß, Schlüssel `Datei: Tipp-ID: Pfad`); sie werden
gezählt und gemeldet. Neue Verstöße und veraltete Einträge der Liste lassen die Prüfung scheitern.
`--abweichungen-schreiben` erzeugt die Liste neu.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

WURZEL = Path(__file__).resolve().parent.parent


ABWEICHUNGEN = WURZEL / "tipps" / "schema-abweichungen.txt"


def pruefe(datei: Path, schema_datei: Path) -> list[tuple[str, str]]:
    """Liefert (Schlüssel, Meldung) je Verstoß; bei Tipps trägt der Schlüssel die Tipp-ID."""
    daten = yaml.safe_load(datei.read_text(encoding="utf-8"))
    schema = json.loads(schema_datei.read_text(encoding="utf-8"))
    fehler = sorted(Draft202012Validator(schema).iter_errors(daten), key=lambda f: list(map(str, f.path)))
    ergebnis = []
    for f in fehler:
        pfad = list(f.absolute_path)
        if pfad[:1] == ["tipps"] and len(pfad) > 1 and isinstance(pfad[1], int):
            kennung = daten["tipps"][pfad[1]].get("id", str(pfad[1]))
            rest = "/".join(map(str, pfad[2:]))
            schluessel = f"{datei.relative_to(WURZEL)}: {kennung}: {rest}"
        else:
            schluessel = f"{datei.relative_to(WURZEL)}: {'/'.join(map(str, pfad))}"
        ergebnis.append((schluessel, f"{schluessel}: {f.message[:200]}"))
    return ergebnis


def main() -> int:
    schreiben = "--abweichungen-schreiben" in sys.argv
    regel_meldungen: list[str] = []
    tipp_verstoesse: list[tuple[str, str]] = []
    regeln = tipps = 0
    for datei in sorted((WURZEL / "regeln").glob("[0-9][0-9][0-9][0-9]/*.yaml")):
        schema = WURZEL / "regeln" / "schema" / f"{datei.stem}.schema.json"
        if not schema.is_file():
            schema = WURZEL / "regeln" / "schema" / "parameters.schema.json"
            daten = yaml.safe_load(datei.read_text(encoding="utf-8"))
            if isinstance(daten, dict) and (
                daten.get("topic") != datei.stem or daten.get("year") != int(datei.parent.name)
            ):
                regel_meldungen.append(f"{datei.relative_to(WURZEL)}: topic/year do not match the file path")
        regeln += 1
        regel_meldungen += [m for _, m in pruefe(datei, schema)]
    for datei in sorted((WURZEL / "tipps").glob("*.yaml")):
        tipps += 1
        tipp_verstoesse += pruefe(datei, WURZEL / "tipps" / "schema.json")
    schluessel = sorted({k for k, _ in tipp_verstoesse})
    if schreiben:
        ABWEICHUNGEN.write_text("".join(f"{k}\n" for k in schluessel), encoding="utf-8")
        print(f"{len(schluessel)} Abweichungen nach {ABWEICHUNGEN.relative_to(WURZEL)} geschrieben")
        return 0
    bekannt = set(ABWEICHUNGEN.read_text(encoding="utf-8").splitlines()) if ABWEICHUNGEN.is_file() else set()
    neu = [m for k, m in tipp_verstoesse if k not in bekannt]
    veraltet = sorted(bekannt - set(schluessel))
    meldungen = regel_meldungen + neu + [f"veralteter Eintrag in der Abweichungsliste: {k}" for k in veraltet]
    if meldungen:
        print("\n".join(meldungen[:60]))
        print(f"Schemaprüfung: {len(meldungen)} Verstöße")
        return 1
    if regeln == 0 or tipps == 0:
        print(f"Schemaprüfung: zu wenig Dateien geprüft (Regeln {regeln}, Tipps {tipps})")
        return 1
    print(
        f"Schemaprüfung: {regeln} Regeldateien und {tipps} Tippdateien geprüft, "
        f"{len(bekannt)} bekannte Tipp-Abweichungen (tipps/schema-abweichungen.txt)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
