"""Einkommensteuertarif, Splitting und Solidaritätszuschlag.

Reine Funktionen mit ausdrücklichen Parametern; die Rundung kommt aus `steuerkern.geld`.
Die Regelwerte stammen aus `regeln/<jahr>/tarif-est.yaml` (`steuerkern.regeln`).
"""

from __future__ import annotations

from decimal import Decimal

from steuerkern.geld import Euro, Faktor, ab_cent, ab_euro, geteilt_durch, prozent
from steuerkern.regeln import RegelJahr, Zone

__all__ = [
    "einkommensteuer_splitting",
    "einkommensteuer_tarif",
    "solidaritaetszuschlag",
]

_RUNDUNG_ZVE = ab_euro("§ 32a Abs. 1 Satz 1 EStG")
_RUNDUNG_STEUER = ab_euro("§ 32a Abs. 1 Satz 6 EStG")
_RUNDUNG_SOLI = ab_cent("§ 4 Satz 3 SolzG 1995")
_ZEHNTAUSEND = Decimal(10000)


def _zone_fuer(zve: Decimal, regeln: RegelJahr) -> Zone:
    for zone in regeln.einkommensteuer.zonen:
        if zone.bis is None or zve <= zone.bis:
            return zone
    raise AssertionError("Die letzte Zone ist nach oben offen.")  # pragma: no cover


def _zone_wert(zone: Zone, zve: Decimal) -> Faktor:
    if zone.formel is None:
        return Decimal(0)
    if zone.formel == "quadratisch":
        y = geteilt_durch(zve - zone.basis, _ZEHNTAUSEND)
        return (zone.a * y + zone.b) * y + zone.c
    return zone.satz * zve - zone.abzug


def einkommensteuer_tarif(zve: Euro, regeln: RegelJahr) -> Euro:
    """Tarifliche Einkommensteuer nach Grundtarif.

    Fundstelle: § 32a Abs. 1 EStG. Das zu versteuernde Einkommen wird auf volle Euro abgerundet
    (Satz 1), der Steuerbetrag ebenso (Satz 6).
    """
    x = _RUNDUNG_ZVE.anwenden(zve.betrag)
    steuer = _zone_wert(_zone_fuer(x, regeln), x)
    return Euro.gerundet(max(steuer, Decimal(0)), _RUNDUNG_STEUER)


def einkommensteuer_splitting(zve: Euro, regeln: RegelJahr) -> Euro:
    """Splittingtarif: das Zweifache der Steuer auf die Hälfte des gemeinsamen zvE.

    Fundstelle: § 32a Abs. 5 und 6 EStG (Splitting-Verfahren; Abs. 6: auch bei Witwen und
    aufgelösten Ehen). Die Funktion rechnet nur die Tarifart; ob Abs. 5 oder 6 vorliegt, prüft die Engine.
    """
    haelfte = Euro.gerundet(geteilt_durch(zve.betrag, 2), ab_cent("§ 32a Abs. 5 und 6 EStG"))
    steuer = einkommensteuer_tarif(haelfte, regeln)
    return steuer + steuer


def solidaritaetszuschlag(
    bemessungsgrundlage: Euro, regeln: RegelJahr, *, splittingtarif: bool = False
) -> Euro:
    """Solidaritätszuschlag auf die Einkommensteuer mit Freigrenze und Milderungszone.

    Fundstelle: § 3 Abs. 3 Nr. 1 SolzG 1995 (Fälle des § 32a Abs. 5 und 6 EStG), Nr. 2 (andere Fälle),
    § 4 SolzG 1995. Erhoben wird nur, wenn die Bemessungsgrundlage die Freigrenze übersteigt
    (`splittingtarif=True`: Freigrenze für die Fälle des § 32a Abs. 5 und 6 EStG). Der Zuschlag beträgt 5,5 %,
    höchstens 11,9 % des die Freigrenze übersteigenden Betrags; Bruchteile eines Cents entfallen.
    """
    soli = regeln.solidaritaetszuschlag
    freigrenze = soli.freigrenze_zusammen if splittingtarif else soli.freigrenze
    betrag = bemessungsgrundlage.betrag
    if betrag <= freigrenze:
        return Euro(0)
    voll = betrag * prozent(soli.satz_prozent)
    milderung = (betrag - freigrenze) * prozent(soli.milderung_prozent)
    return Euro.gerundet(min(voll, milderung), _RUNDUNG_SOLI)
