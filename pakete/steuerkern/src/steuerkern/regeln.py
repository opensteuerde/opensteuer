"""Regeldateien laden: Schema prüfen, Jahressperre, Werte als Decimal.

Ein Jahr ohne Verzeichnis `regeln/<jahr>/` wird nicht gerechnet (`RegelJahrFehlt`); es gilt nie still
das Vorjahr. Alle Zahlen stehen in den Dateien als Zeichenketten und werden zu `Decimal`.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal

from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict, model_validator

from steuerkern.yaml_loader import load_file

__all__ = [
    "CHECKED_MARKER",
    "EinkommensteuerRegel",
    "RegelFehler",
    "RegelJahr",
    "RegelJahrFehlt",
    "SchemaFehler",
    "SoliRegel",
    "Zone",
    "file_state",
    "lade_regeljahr",
    "regelverzeichnis",
    "schema_pruefen",
    "use_rules",
]

UMGEBUNGSVARIABLE = "STEUERKERN_REGELN"


class RegelFehler(Exception):
    """Basis aller Fehler beim Laden von Regeln."""


class RegelJahrFehlt(RegelFehler):
    """Für das Jahr gibt es keine Regeln (Jahressperre)."""

    def __init__(self, jahr: int, verzeichnis: Path) -> None:
        super().__init__(f"Keine Regeln für {jahr} in {verzeichnis}; es wird nicht gerechnet.")
        self.jahr = jahr


class SchemaFehler(RegelFehler):
    """Eine Regeldatei verletzt das JSON-Schema."""


class _Modell(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Zone(_Modell):
    """Tarifzone: bis (einschließlich, volle Euro; None = nach oben offen) und Formel."""

    bis: Decimal | None = None
    formel: Literal["quadratisch", "linear"] | None = None
    basis: Decimal | None = None
    a: Decimal | None = None
    b: Decimal | None = None
    c: Decimal | None = None
    satz: Decimal | None = None
    abzug: Decimal | None = None


class EinkommensteuerRegel(_Modell):
    fundstelle: str
    geprueft: bool
    zonen: tuple[Zone, ...]
    rundung: str
    splitting_fundstelle: str

    @model_validator(mode="after")
    def _zonen_pruefen(self) -> EinkommensteuerRegel:
        grenzen = [z.bis for z in self.zonen[:-1]]
        if any(g is None for g in grenzen) or self.zonen[-1].bis is not None:
            raise ValueError("Alle Zonen außer der letzten brauchen `bis`, die letzte keines.")
        if grenzen != sorted(grenzen):
            raise ValueError("Zonengrenzen müssen aufsteigen.")
        return self


class SoliRegel(_Modell):
    satz_prozent: Decimal
    freigrenze: Decimal
    freigrenze_zusammen: Decimal
    milderung_prozent: Decimal
    rundung: str
    fundstelle: str
    geprueft: bool


class RegelJahr(_Modell):
    jahr: int
    einkommensteuer: EinkommensteuerRegel
    solidaritaetszuschlag: SoliRegel


# Name of the file that says: every rule file in this folder has passed its schema.
CHECKED_MARKER = "CHECKED"

_chosen: ContextVar[Path | None] = ContextVar("steuerkern_rules", default=None)


@contextmanager
def use_rules(directory: Path | None) -> Iterator[None]:
    """Everything calculated inside reads the rule files below `directory`; None means the usual ones."""
    token = _chosen.set(directory)
    try:
        yield
    finally:
        _chosen.reset(token)


def regelverzeichnis() -> Path:
    """Root of the rule files: `use_rules`, `STEUERKERN_REGELN`, `regeln/` of the repository or the wheel."""
    chosen = _chosen.get()
    if chosen is not None:
        return chosen
    wert = os.environ.get(UMGEBUNGSVARIABLE)
    if wert:
        return Path(wert)
    here = Path(__file__).resolve()
    for candidate in (here.parents[4].joinpath("regeln"), here.parent.joinpath("_regeln")):
        if candidate.is_dir():
            return candidate
    raise RegelFehler(f"Kein Regelverzeichnis gefunden; {UMGEBUNGSVARIABLE} setzen.")


FileState = tuple[tuple[Path, int, int], ...]


def file_state(*paths: Path) -> FileState:
    """Paths with time and size, the key under which a read file is kept: a changed file counts at once."""
    return tuple((path, stat.st_mtime_ns, stat.st_size) for path in paths for stat in (path.stat(),))


def schema_pruefen(daten: object, schema_datei: Path, quelle: str) -> None:
    """Prüft geladene Daten gegen ein JSON-Schema; wirft `SchemaFehler` mit allen Verstößen.

    A rule folder with the marker file `CHECKED` was checked completely before (when the wheel was built or a
    rule package was installed); checking it again would take most of the time of a first calculation.
    """
    if schema_datei.parent.parent.joinpath(CHECKED_MARKER).is_file():
        return
    schema = json.loads(schema_datei.read_text(encoding="utf-8"), parse_float=Decimal)
    fehler = sorted(Draft202012Validator(schema).iter_errors(daten), key=lambda f: list(map(str, f.path)))
    if fehler:
        zeilen = [f"  {'/'.join(map(str, f.absolute_path)) or '(Wurzel)'}: {f.message}" for f in fehler]
        raise SchemaFehler(f"{quelle} verletzt {schema_datei.name}:\n" + "\n".join(zeilen))


def lade_regeljahr(jahr: int, verzeichnis: Path | None = None) -> RegelJahr:
    """Lädt `tarif-est.yaml` eines Jahres. Fehlt das Jahr, kommt `RegelJahrFehlt`."""
    wurzel = verzeichnis if verzeichnis is not None else regelverzeichnis()
    jahresordner = wurzel.joinpath(str(jahr))
    datei = jahresordner.joinpath("tarif-est.yaml")
    if not jahresordner.is_dir() or not datei.is_file():
        raise RegelJahrFehlt(jahr, wurzel)
    schema = wurzel.joinpath("schema", "tarif-est.schema.json")
    return _read_tariff(jahr, file_state(schema, datei))


@lru_cache(maxsize=32)
def _read_tariff(jahr: int, state: FileState) -> RegelJahr:
    schema, datei = (path for path, _, _ in state)
    daten = load_file(datei)
    schema_pruefen(daten, schema, str(datei))
    if daten["jahr"] != jahr:
        raise SchemaFehler(f"{datei} enthält jahr {daten['jahr']}, erwartet {jahr}.")
    return RegelJahr.model_validate(daten)
