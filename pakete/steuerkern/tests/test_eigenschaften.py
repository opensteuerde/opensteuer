"""Eigenschaftstests (Hypothesis) für Tarif, Splitting und Solidaritätszuschlag."""

from __future__ import annotations

from decimal import Decimal

import pytest
from hilfen import JAHRE, regeln_fuer
from hypothesis import given, settings
from hypothesis import strategies as st
from steuerkern.geld import Euro, ab_cent
from steuerkern.tarif import (
    einkommensteuer_splitting,
    einkommensteuer_tarif,
    solidaritaetszuschlag,
)

# How long an example takes depends on the load of the machine and says nothing about the tax.
settings.register_profile("patient", deadline=None)
settings.load_profile("patient")

_zve_cent = st.integers(min_value=0, max_value=500_000_000).map(lambda c: Euro(Decimal(c) / 100))
_jahr = st.sampled_from(JAHRE)


@given(jahr=_jahr, a=_zve_cent, b=_zve_cent)
def test_steuer_monoton_im_zve(jahr: int, a: Euro, b: Euro) -> None:
    regeln = regeln_fuer(jahr)
    klein, gross = sorted((a, b))
    assert einkommensteuer_tarif(klein, regeln) <= einkommensteuer_tarif(gross, regeln)


@given(jahr=_jahr, zve=_zve_cent)
def test_steuer_nicht_negativ_und_ganze_euro(jahr: int, zve: Euro) -> None:
    steuer = einkommensteuer_tarif(zve, regeln_fuer(jahr))
    assert steuer.betrag >= 0
    assert steuer.betrag == steuer.betrag.to_integral_value()


@given(jahr=_jahr, zve=_zve_cent)
def test_splitting_ist_doppelte_steuer_der_haelfte(jahr: int, zve: Euro) -> None:
    regeln = regeln_fuer(jahr)
    # Die Hälfte wird wie beim zvE auf volle Euro abgerundet (§ 32a Abs. 1 Satz 1 EStG).
    haelfte = Euro((zve.betrag / 2).to_integral_value(rounding="ROUND_FLOOR"))
    einzel = einkommensteuer_tarif(haelfte, regeln)
    assert einkommensteuer_splitting(zve, regeln) == einzel + einzel


@given(jahr=_jahr, zve=_zve_cent)
def test_splitting_nie_hoeher_als_grundtarif(jahr: int, zve: Euro) -> None:
    regeln = regeln_fuer(jahr)
    assert einkommensteuer_splitting(zve, regeln) <= einkommensteuer_tarif(zve, regeln)


@pytest.mark.parametrize("zusammen", [False, True])
@given(jahr=_jahr, anteil=st.integers(min_value=0, max_value=10_000))
@settings(max_examples=200)
def test_soli_null_unter_der_freigrenze(zusammen: bool, jahr: int, anteil: int) -> None:
    regeln = regeln_fuer(jahr)
    soli_regel = regeln.solidaritaetszuschlag
    grenze = soli_regel.freigrenze_zusammen if zusammen else soli_regel.freigrenze
    steuer = Euro.gerundet(grenze * anteil / Decimal(10_000), ab_cent("Test"))
    assert solidaritaetszuschlag(steuer, regeln, splittingtarif=zusammen) == Euro(0)


@given(jahr=_jahr, a=_zve_cent, b=_zve_cent)
def test_soli_monoton_und_nie_ueber_satz(jahr: int, a: Euro, b: Euro) -> None:
    regeln = regeln_fuer(jahr)
    klein, gross = sorted((a, b))
    soli_klein = solidaritaetszuschlag(klein, regeln)
    soli_gross = solidaritaetszuschlag(gross, regeln)
    assert soli_klein <= soli_gross
    assert soli_gross.betrag <= gross.betrag * Decimal("0.055")
