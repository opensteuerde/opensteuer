"""What a cloud model may see (ADR-0007): people, employers and numbers that identify somebody are replaced
by placeholders, and answers about religion, health, trade union or party stay out without a consent of their
own.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

from opensteuer_app.catalogue import Catalogue, load_catalogue
from opensteuer_app.rule_data import per_data_set

__all__ = ["Mask", "is_sensitive", "sensitive_nodes", "sensitive_patterns"]

_MONTHS = "Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember"
_NOT_A_STREET = r"(?!(?:Arbeits|Schul|Heim|Hin|Rück|Fahrt|Dienst|Um)weg)"
_NO_UNIT = r"(?!\d|[.,]\d| ?(?:km|Kilometer|€|Euro|EUR|%|Prozent|Tage|Stunden))"

# Order matters: longer and more specific numbers first.
_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (name, re.compile(pattern, flags))
    for name, pattern, flags in (
        ("E-Mail", r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", 0),
        ("IBAN", r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,4})?\b", re.IGNORECASE),
        ("Versicherungsnummer", r"\b\d{2} ?\d{6} ?[A-Z] ?\d{3}\b|\b[A-Z]\d{9}\b", re.IGNORECASE),
        ("Steuernummer", r"\b\d{2,3} ?/ ?\d{3,4} ?/ ?\d{4,5}\b|\b\d{13}\b|\bDE ?\d{9}\b", re.IGNORECASE),
        ("Telefon", r"(?<![\d,.])(?:\+\d{2}|00\d{2}|0\d{2,5}[ /-])[\d /()-]{5,}\d", 0),
        ("SteuerID", r"\b\d{2} ?\d{3} ?\d{3} ?\d{3}\b", 0),
        (
            "Anschrift",
            rf"\b{_NOT_A_STREET}(?:[A-ZÄÖÜ][\wäöüß.-]*[ -])?{_NOT_A_STREET}"
            r"(?:[A-ZÄÖÜ][\wäöüß-]*(?:straße|strasse|str\.|weg|platz|allee|gasse|ring|damm|ufer)|"
            r"Straße|Str\.|Weg|Platz|Allee|Ring|Damm|Ufer) "
            rf"\d{{1,4}} ?[a-z]?\b{_NO_UNIT}(?:, ?\d{{5}} [A-ZÄÖÜ][\wäöüß-]+)?",
            0,
        ),
        ("Ort", r"\b\d{5} (?!Euro\b|EUR\b|Kilometer\b|Tage\b|Stunden\b)[A-ZÄÖÜ][a-zäöüß-]{2,}\b", 0),
    )
)
_BIRTH = re.compile(
    r"(?i:(geb(?:oren|urtstag|urtsdatum)?\b\.?\D{0,25}?))"
    rf"\d{{1,2}}\. ?(?:\d{{1,2}}\. ?|(?:{_MONTHS}) )(\d{{4}})"
)
# Dates in front of the word: "am 03.04.1980 geboren".
_BORN = re.compile(rf"\d{{1,2}}\. ?(?:\d{{1,2}}\. ?|(?:{_MONTHS}) )(\d{{4}})(?= geboren)")
_COMPANY = re.compile(r"[ ,]+(?:GmbH(?: & Co\.? KG)?|gGmbH|AG|KG|OHG|GbR|UG|SE|e\. ?V\.|e\. ?K\.|mbH)$")


class Mask:
    """Replaces identifying text on the way out and puts the names back into the answer."""

    def __init__(
        self,
        people: Mapping[str, str] | None = None,
        others: Mapping[str, str] | None = None,
        addresses: Iterable[str] = (),
    ) -> None:
        """`people` and `others` (employers, houses): placeholder to the name the user gave."""
        self._shown = {**(people or {}), **(others or {})}
        words: dict[str, str] = {}
        for placeholder, name in (others or {}).items():
            words[name] = placeholder
            words.setdefault(_COMPANY.sub("", name), placeholder)
        for placeholder, name in (people or {}).items():
            words[name] = placeholder
            for word in re.findall(r"[^\W\d_]{2,}", name):
                words.setdefault(word, placeholder)
        self._words = {word.lower(): placeholder for word, placeholder in words.items() if word.strip()}
        # Longest first, so that a full name is one placeholder; an "s" at the end is the genitive.
        longest = sorted(self._words, key=len, reverse=True)
        names = "|".join(re.escape(word) for word in longest)
        self._names = re.compile(rf"(?<!\w)(?:{names})(?=s?(?!\w))s?", re.IGNORECASE) if names else None
        self._addresses = [
            re.compile(re.escape(line), re.IGNORECASE)
            for address in addresses
            for line in (address, *address.split(","))
            if len(line.strip()) > 3
        ]

    def hide(self, text: str) -> str:
        for address in self._addresses:
            text = address.sub("[Anschrift]", text)
        text = _BORN.sub(r"\1", _BIRTH.sub(r"\1\2", text))
        for name, pattern in _PATTERNS:
            text = pattern.sub(f"[{name}]", text)
        return self._names.sub(self._placeholder, text) if self._names else text

    def _placeholder(self, found: re.Match[str]) -> str:
        word = found[0].lower()
        return self._words.get(word) or self._words[word.removesuffix("s")]

    def show(self, text: str) -> str:
        return re.sub(r"\b[A-ZÄÖÜ][a-zäöüß]+_\d+\b", lambda found: self._shown.get(found[0], found[0]), text)


# Religion, health, trade union, party: by the key and by what the question says, rather too much than too
# little. Kita costs and day care as a job are no health data.
_KEY = re.compile(
    r"church|religio|health|sick|disab|(?<!child)care_|care$|medic|illness|union_|party|voter|helpless|"
    r"blind|surviv|burial|funeral|cure|matern|accident|burden"
)
_NOT_KEY = re.compile(r"eur_care_|care_transfer")
_GERMAN = re.compile(
    r"kirch|konfession|religi|krank|gesundheit|behinder|pflege|gewerkschaft|partei|wähler|\barzt|ärzt|medikament|"
    r"therapie|brille|hilflos|merkzeichen|beerdig|heilbehandl|unfall|schwanger|mutterschutz|mutterschaft",
    re.IGNORECASE,
)


def is_sensitive(name: str, *texts: str) -> bool:
    if _KEY.search(name) and not _NOT_KEY.search(name):
        return True
    return any(_GERMAN.search(text.replace("\u00ad", "")) for text in texts)


@per_data_set
def sensitive_patterns(year: int) -> frozenset[str]:
    """Catalogue keys whose answers need the second consent."""
    catalogue: Catalogue = load_catalogue(year)
    return frozenset(
        entry.key
        for entry in catalogue.entries
        if entry.section == "health"
        or is_sensitive(entry.key, catalogue.texts[entry.key].label, catalogue.texts[entry.key].question)
    )


@per_data_set
def sensitive_nodes(year: int) -> frozenset[str]:
    """Amounts of the calculation that say something about it."""
    nodes = load_catalogue(year).nodes
    return frozenset(name for name, text in nodes.items() if is_sensitive(name, text.label))
