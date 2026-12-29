"""Geld und Rundung."""

from __future__ import annotations

from decimal import Decimal

import pytest
from steuerkern.geld import Euro, ab_cent, ab_euro, dezimal, geteilt_durch, kaufmaennisch_cent, prozent


def test_euro_lehnt_float_ab() -> None:
    with pytest.raises(TypeError):
        Euro(1.5)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        dezimal(0.1)  # type: ignore[arg-type]


def test_euro_lehnt_mehr_als_zwei_nachkommastellen_ab() -> None:
    with pytest.raises(ValueError, match="Nachkommastellen"):
        Euro("1.005")
    assert Euro("1.50").betrag == Decimal("1.50")


def test_euro_rechnen_und_vergleichen() -> None:
    assert Euro("10.10") + Euro("0.05") == Euro("10.15")
    assert Euro(5) - Euro(7) == Euro(-2)
    assert Euro(1) < Euro("1.01")


def test_ab_euro_rundet_nach_unten_auch_negativ() -> None:
    runde = ab_euro("§ 32a Abs. 1 EStG")
    assert runde.anwenden(Decimal("1.99")) == Decimal(1)
    assert runde.anwenden(Decimal("-0.01")) == Decimal(-1)


def test_ab_cent_und_kaufmaennisch_cent() -> None:
    assert ab_cent("§ 4 SolzG").anwenden(Decimal("0.019")) == Decimal("0.01")
    assert kaufmaennisch_cent("Test").anwenden(Decimal("0.015")) == Decimal("0.02")
    assert kaufmaennisch_cent("Test").anwenden(Decimal("0.014")) == Decimal("0.01")


def test_mal_verlangt_rundung() -> None:
    assert Euro(100).mal(prozent("5.5"), ab_cent("Test")) == Euro("5.50")


def test_rundung_traegt_fundstelle() -> None:
    assert ab_euro("§ 32a Abs. 1 Satz 6 EStG").fundstelle == "§ 32a Abs. 1 Satz 6 EStG"


@pytest.mark.parametrize("wert", ["Infinity", "-Infinity", "NaN", "sNaN", "inf", "nan"])
def test_nicht_endliche_werte_sind_value_error(wert: str) -> None:
    with pytest.raises(ValueError, match="endlich"):
        dezimal(wert)
    with pytest.raises(ValueError, match="endlich"):
        Euro(wert)
    with pytest.raises(ValueError, match="endlich"):
        Euro(Decimal(wert))


def test_nicht_endliche_decimal_in_rundung_sind_value_error() -> None:
    with pytest.raises(ValueError, match="endlich"):
        ab_euro("Test").anwenden(Decimal("NaN"))


def test_ungueltige_zeichenkette_ist_value_error() -> None:
    with pytest.raises(ValueError, match="Dezimalzahl"):
        dezimal("zwölf")


@pytest.mark.parametrize("wert", ["1e1000", "1E+999999"])
def test_zu_grosse_werte_sind_value_error(wert: str) -> None:
    with pytest.raises(ValueError, match="zu groß"):
        Euro(wert)
    with pytest.raises(ValueError, match="zu groß"):
        ab_euro("Test").anwenden(Decimal(wert))


def test_geteilt_durch() -> None:
    assert geteilt_durch(Decimal(1), 4) == Decimal("0.25")
    with pytest.raises(ValueError, match="Division durch 0"):
        geteilt_durch(Decimal(1), 0)
