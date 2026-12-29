"""Geld und Rundung.

Alle steuerlichen Beträge sind `Decimal`. Kein `float`, kein `round()`. Eine Rundung ist eine
Angabe mit Gesetzesverweis (`ab_euro("§ 32a Abs. 1 Satz 1 EStG")`), die an der Rechenstelle
steht und nicht im Code verstreut wird.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Literal

__all__ = [
    "Euro",
    "Faktor",
    "Rundung",
    "ab_cent",
    "ab_euro",
    "auf_euro",
    "dezimal",
    "geteilt_durch",
    "kaufmaennisch_cent",
    "kaufmaennisch_euro",
    "prozent",
]

_CENT = Decimal("0.01")
_EURO = Decimal(1)

# Zwischenwerte (Tarif-y, Faktoren, Sätze) sind einfache Decimal; der Alias macht die Absicht sichtbar.
Faktor = Decimal


def dezimal(wert: str | int | Decimal) -> Decimal:
    """Wandelt Zeichenkette, int oder Decimal in einen endlichen Decimal.

    float wird mit `TypeError` abgelehnt; ungültige Zeichenketten, Infinity, NaN und sNaN mit `ValueError`.
    """
    if isinstance(wert, bool) or not isinstance(wert, str | int | Decimal):
        raise TypeError(f"Kein Decimal aus {type(wert).__name__}: Beträge nur als str, int oder Decimal")
    try:
        ergebnis = Decimal(wert)
    except InvalidOperation as fehler:
        raise ValueError(f"Keine Dezimalzahl: {wert!r}") from fehler
    if not ergebnis.is_finite():
        raise ValueError(f"Nur endliche Zahlen erlaubt: {wert!r}")
    return ergebnis


def _quantisieren(wert: Decimal, einheit: Decimal, modus: str) -> Decimal:
    try:
        return wert.quantize(einheit, rounding=modus)
    except InvalidOperation as fehler:
        raise ValueError(f"Wert zu groß für die Rundung: {wert}") from fehler


def geteilt_durch(wert: Decimal, divisor: int | Decimal) -> Decimal:
    """Division als Zwischenwert (kein Betrag); Division durch 0 und unendliche Werte sind `ValueError`."""
    zaehler, nenner = dezimal(wert), dezimal(divisor)
    if nenner == 0:
        raise ValueError("Division durch 0")
    try:
        return zaehler / nenner
    except InvalidOperation as fehler:
        raise ValueError(f"Division nicht darstellbar: {zaehler} / {nenner}") from fehler


def prozent(wert: str | int | Decimal) -> Faktor:
    """Prozentangabe (z. B. "5.5") als Faktor (0.055)."""
    return geteilt_durch(dezimal(wert), 100)


@dataclass(frozen=True, slots=True)
class Rundung:
    """Rundungsangabe: Art, Stelle und Fundstelle im Gesetz."""

    art: Literal["ab", "auf", "kaufmaennisch"]
    stellen: int
    fundstelle: str

    def anwenden(self, wert: Decimal) -> Decimal:
        einheit = _EURO if self.stellen == 0 else _CENT
        modus = {"ab": ROUND_FLOOR, "auf": ROUND_CEILING, "kaufmaennisch": ROUND_HALF_UP}[self.art]
        return _quantisieren(dezimal(wert), einheit, modus)


def ab_euro(fundstelle: str) -> Rundung:
    """Abrunden auf volle Euro."""
    return Rundung("ab", 0, fundstelle)


def auf_euro(fundstelle: str) -> Rundung:
    """Aufrunden auf den nächsten vollen Euro-Betrag."""
    return Rundung("auf", 0, fundstelle)


def auf_cent(fundstelle: str) -> Rundung:
    """Aufrunden auf den nächsten vollen Cent."""
    return Rundung("auf", 2, fundstelle)


def ab_cent(fundstelle: str) -> Rundung:
    """Abrunden auf volle Cent (Bruchteile eines Cents bleiben außer Ansatz)."""
    return Rundung("ab", 2, fundstelle)


def kaufmaennisch_euro(fundstelle: str) -> Rundung:
    """Kaufmännisch auf volle Euro."""
    return Rundung("kaufmaennisch", 0, fundstelle)


def kaufmaennisch_cent(fundstelle: str) -> Rundung:
    """Kaufmännisch auf volle Cent."""
    return Rundung("kaufmaennisch", 2, fundstelle)


@dataclass(frozen=True, slots=True, order=True, init=False)
class Euro:
    """Geldbetrag in Euro mit höchstens zwei Nachkommastellen."""

    betrag: Decimal

    def __init__(self, betrag: str | int | Decimal | Euro) -> None:
        wert = betrag.betrag if isinstance(betrag, Euro) else dezimal(betrag)
        if wert != _quantisieren(wert, _CENT, ROUND_FLOOR):
            raise ValueError(f"Euro hat höchstens zwei Nachkommastellen: {wert}")
        object.__setattr__(self, "betrag", _quantisieren(wert, _CENT, ROUND_FLOOR))

    @classmethod
    def gerundet(cls, wert: Decimal, rundung: Rundung) -> Euro:
        """Euro aus einem Zwischenwert; Rundung (auf Euro oder Cent) ist ausdrücklich."""
        return cls(rundung.anwenden(wert))

    def __add__(self, anderer: Euro) -> Euro:
        return Euro(self.betrag + anderer.betrag)

    def __sub__(self, anderer: Euro) -> Euro:
        return Euro(self.betrag - anderer.betrag)

    def __neg__(self) -> Euro:
        return Euro(-self.betrag)

    def mal(self, faktor: Faktor, rundung: Rundung) -> Euro:
        """Multiplikation mit einem Faktor; das Ergebnis muss gerundet werden."""
        return Euro.gerundet(self.betrag * faktor, rundung)

    def __str__(self) -> str:
        return f"{self.betrag} EUR"
