"""Lader: Jahressperre, Schemafehler, Decimal statt float."""

from __future__ import annotations

import shutil
from decimal import Decimal
from pathlib import Path

import pytest
import yaml
from hilfen import JAHRE
from steuerkern.regeln import (
    RegelJahrFehlt,
    SchemaFehler,
    lade_regeljahr,
    regelverzeichnis,
)

SCHEMA = "tarif-est.schema.json"


@pytest.fixture
def regeln_kopie(tmp_path: Path) -> Path:
    """Kopie des Regelverzeichnisses, die ein Test verändern darf."""
    ziel = tmp_path / "regeln"
    shutil.copytree(regelverzeichnis(), ziel)
    return ziel


def _datei(wurzel: Path, jahr: int) -> Path:
    return wurzel / str(jahr) / "tarif-est.yaml"


@pytest.mark.parametrize("jahr", JAHRE)
def test_alle_jahre_laden(jahr: int) -> None:
    regeln = lade_regeljahr(jahr)
    assert regeln.jahr == jahr
    assert regeln.einkommensteuer.fundstelle
    assert regeln.solidaritaetszuschlag.fundstelle


@pytest.mark.parametrize("jahr", [2019, 2020, 2027, 1999])
def test_jahressperre_fehlendes_jahr(jahr: int) -> None:
    with pytest.raises(RegelJahrFehlt) as fehler:
        lade_regeljahr(jahr)
    assert fehler.value.jahr == jahr


def test_jahressperre_nimmt_nie_das_vorjahr(regeln_kopie: Path) -> None:
    shutil.rmtree(regeln_kopie / "2026")
    with pytest.raises(RegelJahrFehlt):
        lade_regeljahr(2026, regeln_kopie)
    assert lade_regeljahr(2025, regeln_kopie).jahr == 2025


def test_werte_sind_decimal() -> None:
    regeln = lade_regeljahr(2026)
    zonen = regeln.einkommensteuer.zonen
    assert zonen[0].bis == Decimal(12348)
    assert zonen[1].a == Decimal("914.51")
    assert regeln.solidaritaetszuschlag.freigrenze == Decimal(20350)
    for zone in zonen:
        for wert in (zone.bis, zone.basis, zone.a, zone.b, zone.c, zone.satz, zone.abzug):
            assert wert is None or isinstance(wert, Decimal)
    assert isinstance(regeln.solidaritaetszuschlag.satz_prozent, Decimal)


def test_zahl_statt_zeichenkette_wird_abgelehnt(regeln_kopie: Path) -> None:
    datei = _datei(regeln_kopie, 2026)
    daten = yaml.safe_load(datei.read_text(encoding="utf-8"))
    daten["solidaritaetszuschlag"]["satz_prozent"] = 5.5
    datei.write_text(yaml.safe_dump(daten, allow_unicode=True), encoding="utf-8")
    with pytest.raises(SchemaFehler, match="satz_prozent"):
        lade_regeljahr(2026, regeln_kopie)


@pytest.mark.parametrize("feld", ["fundstelle", "geprueft"])
def test_fehlende_fundstelle_oder_pruefstand(regeln_kopie: Path, feld: str) -> None:
    datei = _datei(regeln_kopie, 2025)
    daten = yaml.safe_load(datei.read_text(encoding="utf-8"))
    del daten["einkommensteuer"][feld]
    datei.write_text(yaml.safe_dump(daten, allow_unicode=True), encoding="utf-8")
    with pytest.raises(SchemaFehler, match=feld):
        lade_regeljahr(2025, regeln_kopie)


def test_unbekanntes_feld_wird_abgelehnt(regeln_kopie: Path) -> None:
    datei = _datei(regeln_kopie, 2024)
    daten = yaml.safe_load(datei.read_text(encoding="utf-8"))
    daten["einkommensteuer"]["unbekannt"] = "x"
    datei.write_text(yaml.safe_dump(daten, allow_unicode=True), encoding="utf-8")
    with pytest.raises(SchemaFehler):
        lade_regeljahr(2024, regeln_kopie)


def test_falsches_jahr_in_datei(regeln_kopie: Path) -> None:
    datei = _datei(regeln_kopie, 2023)
    daten = yaml.safe_load(datei.read_text(encoding="utf-8"))
    daten["jahr"] = 2022
    datei.write_text(yaml.safe_dump(daten, allow_unicode=True), encoding="utf-8")
    with pytest.raises(SchemaFehler, match="2022"):
        lade_regeljahr(2023, regeln_kopie)


def test_unsortierte_zonen_werden_abgelehnt(regeln_kopie: Path) -> None:
    datei = _datei(regeln_kopie, 2022)
    daten = yaml.safe_load(datei.read_text(encoding="utf-8"))
    zonen = daten["einkommensteuer"]["zonen"]
    zonen[1]["bis"], zonen[2]["bis"] = zonen[2]["bis"], zonen[1]["bis"]
    datei.write_text(yaml.safe_dump(daten, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ValueError, match="aufsteigen"):
        lade_regeljahr(2022, regeln_kopie)
