"""States by name: lookup of the BMF country group list and travel allowance table. Not a node module."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from decimal import Decimal

from steuerkern.engine import Calc
from steuerkern.geld import prozent
from steuerkern.nodes._common import table

# The BMF lists name some states differently; one typed name finds the entry in both lists.
_SAME_STATE = (
    ("brunei", "brunei_darussalam"),
    ("bolivien", "bolivien_plurinationaler_staat"),
    ("iran", "iran_islamische_republik"),
    ("kap_verde", "cabo_verde"),
    ("kongo_republik", "kongo"),
    ("laos", "laos_demokratische_volksrepublik"),
    ("marokko", "marokko_und_westsahara", "marokko_einschl_westsahara", "marokko_mit_westsahara"),
    ("marshall_inseln", "marshallinseln"),
    ("naoero", "nauru"),
    ("niederlande", "niederlande_koenigreich_der"),
    ("sao_tome_principe", "sao_tome_und_principe"),
    ("slowakei", "slowakische_republik"),
    ("syrien", "syrien_arabische_republik"),
    ("tansania", "tansania_vereinigte_republik"),
    ("tschechien", "tschechische_republik"),
    ("vatikanstaat", "vatikanstadt"),
    ("venezuela", "venezuela_bolivarische_republik"),
    ("usa", "vereinigte_staaten", "vereinigte_staaten_von_amerika_usa"),
    (
        "grossbritannien",
        "vereinigtes_koenigreich",
        "vereinigtes_koenigreich_von_grossbritannien_und_nordirland",
    ),
    ("weissrussland", "belarus"),
    ("russland", "russische_foederation"),
    ("suedkorea", "korea_republik"),
    ("nordkorea", "korea_demokratische_volksrepublik"),
    ("moldau", "moldau_republik"),
    ("elfenbeinkueste", "cote_divoire"),
    ("osttimor", "timor_leste"),
    ("mikronesien", "mikronesien_foederierte_staaten_von"),
    ("st_vincent_und_die_grenadinen", "st_vincent_und_grenadinen"),
)
# Answer for a country without a row: the travel cost letters give it the rates of Luxemburg.
NOT_LISTED = "not_listed"
_TRANSLITERATION = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def state_slug(name: str) -> str:
    """Key form of a state or place name as used in the rule files."""
    lowered = name.strip().lower().translate(_TRANSLITERATION)
    plain = unicodedata.normalize("NFKD", lowered).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", plain).strip("_")


def _names(slug: str) -> tuple[str, ...]:
    return next((group for group in _SAME_STATE if slug in group), (slug,))


def find_state(groups: Iterable[str], state: str) -> str | None:
    """Key of a state in the country group list, by its key or one of its names."""
    return next((slug for slug in _names(state_slug(state)) if slug in groups), None)


def find_place(rates: Iterable[str], place: str) -> str | None:
    """Key of a place in the travel allowance table, by its key, "State" or "State, City"."""
    if place in rates or place == NOT_LISTED:
        return place
    state, _, city = place.partition(",")
    for slug in _names(state_slug(state)):
        keys = [f"{slug}__{state_slug(city)}"] if city.strip() else [slug, f"{slug}__im_uebrigen"]
        found = next((key for key in keys if key in rates), None)
        if found:
            return found
    return None


def listed_state(c: Calc, state: str, fact: str) -> str:
    """Key of `state` in the BMF country group list; an unlisted or misspelt state is refused."""
    found = find_state(table(c, "country-groups.group_of_state"), state)
    if found is None:
        raise c.unsupported(
            "country_not_in_list",
            "The state is not in the BMF country group list: write its German name as in the list",
            fact,
        )
    return found


def country_group_share(c: Calc, state: str, fact: str) -> Decimal:
    """Share (factor) of a German amount for the country group of `state`."""
    group = table(c, "country-groups.group_of_state")[listed_state(c, state, fact)]
    return prozent(table(c, "foreign.country_group_shares")[str(int(group))])


def meal_rates(c: Calc, place: str, fact: str) -> tuple[Decimal, Decimal]:
    """Full-day and partial-day meal allowance abroad for a place of the BMF table (§ 9 Abs. 4a Satz 5)."""
    rates = table(c, "travel-abroad.meal_allowances")
    found = find_place(rates, place)
    if found is None:
        raise c.unsupported(
            "travel_place_not_in_list",
            "No travel allowance for this place: choose it from the BMF list; for a city without its own "
            "rate the rest of the state, for an overseas territory without its own rate the mother country, "
            "for any other state not in the list the answer that it is missing (rates of Luxemburg)",
            fact,
        )
    full, partial = rates["luxemburg" if found == NOT_LISTED else found]
    return full, partial


def child_amount_share(c: Calc, cid: str, *, eu_full: bool) -> Decimal:
    """Factor on the German amounts of a child abroad (§ 32 Abs. 6 Satz 4, § 10 Abs. 1 Nr. 5 Satz 3).

    `eu_full`: for the child and training allowances a child in an EU or EEA state gets the full amount
    (§ 32 Abs. 6 Satz 4, § 33a Abs. 2 Satz 2 as amended by BGBl. 2026 I Nr. 408, for all open cases).
    """
    if c.flag(f"child.{cid}.moved_abroad", False):
        raise c.unsupported(
            "child_moved_abroad",
            f"Child {cid} lived abroad only for a part of the year (or in several states): the monthly "
            "country group is not supported yet",
            f"child.{cid}.moved_abroad",
        )
    if not c.flag(f"child.{cid}.abroad", False):
        return Decimal(1)
    if eu_full and c.flag(f"child.{cid}.residence_eu_eea"):
        return Decimal(1)
    key = f"child.{cid}.residence_state"
    return country_group_share(c, c.text(key), key)
