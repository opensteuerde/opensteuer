"""Zonengrenzen und negative zvE; Erwartung unabhängig aus der Roh-YAML mit Brüchen nachgerechnet."""

from __future__ import annotations

import math
from decimal import Decimal
from fractions import Fraction

import pytest
import yaml
from hilfen import JAHRE, regeln_fuer
from steuerkern.geld import Euro
from steuerkern.regeln import RegelJahr, Zone, regelverzeichnis
from steuerkern.tarif import einkommensteuer_tarif


def _roh_zonen(jahr: int) -> list[dict]:
    datei = regelverzeichnis().joinpath(str(jahr), "tarif-est.yaml")
    return yaml.safe_load(datei.read_text(encoding="utf-8"))["einkommensteuer"]["zonen"]


def _erwartet(zonen: list[dict], x: int) -> int:
    """§ 32a Abs. 1 EStG mit exakten Brüchen, ohne Steuerkern-Code."""
    zone = next(z for z in zonen if "bis" not in z or x <= int(z["bis"]))
    match zone.get("formel"):
        case None:
            wert = Fraction(0)
        case "quadratisch":
            y = Fraction(x - int(zone["basis"]), 10000)
            wert = (Fraction(zone["a"]) * y + Fraction(zone["b"])) * y + Fraction(zone["c"])
        case _:
            wert = Fraction(zone["satz"]) * x - Fraction(zone["abzug"])
    return math.floor(wert)


def _grenzfaelle() -> list:
    faelle = []
    for jahr in JAHRE:
        for zone in _roh_zonen(jahr):
            if "bis" in zone:
                for x in (int(zone["bis"]), int(zone["bis"]) + 1):
                    faelle.append(pytest.param(jahr, x, id=f"{jahr}-{x}"))
    return faelle


@pytest.mark.parametrize(("jahr", "zve"), _grenzfaelle())
def test_zonengrenzen_je_jahr(jahr: int, zve: int) -> None:
    erwartet = _erwartet(_roh_zonen(jahr), zve)
    assert einkommensteuer_tarif(Euro(zve), regeln_fuer(jahr)) == Euro(erwartet)


def test_grundfreibetrag_2026() -> None:
    regeln = regeln_fuer(2026)
    assert einkommensteuer_tarif(Euro(12348), regeln) == Euro(0)
    assert einkommensteuer_tarif(Euro(12349), regeln) == Euro(0)
    assert einkommensteuer_tarif(Euro(12350), regeln) == Euro(0)
    assert einkommensteuer_tarif(Euro(13000), regeln) == Euro(95)


def test_zve_mit_cent_wird_vor_der_zone_abgerundet() -> None:
    regeln = regeln_fuer(2026)
    assert einkommensteuer_tarif(Euro("12348.99"), regeln) == einkommensteuer_tarif(Euro(12348), regeln)


@pytest.mark.parametrize("jahr", JAHRE)
@pytest.mark.parametrize("zve", ["-1", "-0.01", "-1000000"])
def test_negatives_zve_ergibt_steuer_null(jahr: int, zve: str) -> None:
    assert einkommensteuer_tarif(Euro(zve), regeln_fuer(jahr)) == Euro(0)


def test_steuer_wird_bei_negativem_formelwert_auf_null_begrenzt() -> None:
    """Schutz vor Regeln, deren Formel unter 0 fällt: die Steuer ist nie negativ."""
    regeln = regeln_fuer(2026)
    erste = Zone(bis=Decimal(10), formel="linear", satz=Decimal(0), abzug=Decimal(100))
    zonen = (erste, *regeln.einkommensteuer.zonen[1:])
    geaendert = regeln.model_copy(
        update={"einkommensteuer": regeln.einkommensteuer.model_copy(update={"zonen": zonen})}
    )
    assert isinstance(geaendert, RegelJahr)
    assert einkommensteuer_tarif(Euro(5), geaendert) == Euro(0)


def test_zonengrenze_gehoert_zur_unteren_zone() -> None:
    """Der echte Tarif ist an den Grenzen stetig; erst eine Regel mit Sprüngen trennt `<=` von `<`."""
    regeln = regeln_fuer(2026)
    zonen = (
        Zone(bis=Decimal(10)),
        Zone(bis=Decimal(20), formel="linear", satz=Decimal(0), abzug=Decimal(-50)),
        Zone(formel="linear", satz=Decimal(0), abzug=Decimal(-100)),
    )
    sprung = regeln.model_copy(
        update={"einkommensteuer": regeln.einkommensteuer.model_copy(update={"zonen": zonen})}
    )
    ergebnis = {x: einkommensteuer_tarif(Euro(x), sprung) for x in (10, 11, 20, 21)}
    assert ergebnis == {10: Euro(0), 11: Euro(50), 20: Euro(50), 21: Euro(100)}
