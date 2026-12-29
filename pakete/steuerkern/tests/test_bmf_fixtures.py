"""Alle Datensätze des BMF-Einkommensteuerrechners (2021 bis 2026) müssen exakt stimmen."""

from __future__ import annotations

import pytest
from hilfen import JAHRE, bmf_datensaetze, regeln_fuer
from steuerkern.geld import Euro
from steuerkern.tarif import (
    einkommensteuer_splitting,
    einkommensteuer_tarif,
    solidaritaetszuschlag,
)


def _faelle() -> list:
    faelle = []
    for jahr in JAHRE:
        for satz in bmf_datensaetze(jahr):
            faelle.append(pytest.param(jahr, satz, id=satz["input"]["id"]))
    return faelle


@pytest.mark.parametrize(("jahr", "satz"), _faelle())
def test_bmf_datensatz(jahr: int, satz: dict) -> None:
    regeln = regeln_fuer(jahr)
    zve = Euro(satz["input"]["taxable"])
    zusammen = satz["input"]["split"]
    steuer = einkommensteuer_splitting(zve, regeln) if zusammen else einkommensteuer_tarif(zve, regeln)
    soli = solidaritaetszuschlag(steuer, regeln, splittingtarif=zusammen)
    assert steuer == Euro(satz["expected"]["income"])
    assert soli == Euro(satz["expected"]["solidarity"])


@pytest.mark.parametrize("jahr", JAHRE)
def test_bmf_fixture_nicht_leer(jahr: int) -> None:
    saetze = bmf_datensaetze(jahr)
    assert len(saetze) > 100
    assert {s["input"]["year"] for s in saetze} == {jahr}
    assert any(s["input"]["split"] for s in saetze)
