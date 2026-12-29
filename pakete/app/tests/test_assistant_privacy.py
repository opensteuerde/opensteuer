"""What identifies a person is replaced before it goes to a cloud model (ADR-0007). Invented data."""

from __future__ import annotations

import pytest
from opensteuer_app.assist.privacy import Mask, sensitive_nodes, sensitive_patterns
from opensteuer_app.catalogue import available_years, load_catalogue

MASK = Mask(
    {"Person_1": "Anna Beispiel", "Person_2": "Bernd Beispiel-Muster", "Kind_1": "Mia"},
    {"Arbeitgeber_1": "Muster Werke GmbH"},
    ["Musterweg 12, 12345 Musterstadt"],
)


@pytest.mark.parametrize(
    "text, wanted",
    [
        # Names: whole, single, other case, genitive.
        ("Anna Beispiel und Bernd", "Person_1 und Person_2"),
        ("anna arbeitet, Annas Lohn", "Person_1 arbeitet, Person_1 Lohn"),
        ("Mia ist bei Muster Werke", "Kind_1 ist bei Arbeitgeber_1"),
        ("Die Muster Werke GmbH zahlt", "Die Arbeitgeber_1 zahlt"),
        # Addresses: the stored one and any other.
        ("Ich wohne Musterweg 12, 12345 Musterstadt", "Ich wohne [Anschrift]"),
        ("Ich wohne in der Lindenstraße 4a", "Ich wohne in der [Anschrift]"),
        ("Büro: Am Alter Markt Platz 7, 54321 Beispielort", "Büro: Am Alter [Anschrift]"),
        ("Es ist in 54321 Beispielort", "Es ist in [Ort]"),
        # Bank, tax and insurance numbers.
        ("DE89 3704 0044 0532 0130 00 ist mein Konto", "[IBAN] ist mein Konto"),
        ("de89370400440532013000", "[IBAN]"),
        ("Steuer-ID 12 345 678 901", "Steuer-ID [SteuerID]"),
        ("ID 12345678901.", "ID [SteuerID]."),
        ("Steuernummer 123/456/78901", "Steuernummer [Steuernummer]"),
        ("Nummer 65 070180 M 001", "Nummer [Versicherungsnummer]"),
        ("Karte A123456789", "Karte [Versicherungsnummer]"),
        # Contact.
        ("mail anna.b@example.org bitte", "mail [E-Mail] bitte"),
        ("Ruf 0171 2345678 an", "Ruf [Telefon] an"),
        ("Ruf +49 30 1234567 an", "Ruf [Telefon] an"),
        # The day of birth identifies, the year is needed.
        ("Ich bin am 03.04.1980 geboren", "Ich bin am 1980 geboren"),
        ("geboren am 3. April 1980", "geboren am 1980"),
    ],
)
def test_every_kind_of_personal_data_is_replaced(text: str, wanted: str) -> None:
    assert MASK.hide(text) == wanted


@pytest.mark.parametrize(
    "text",
    [
        "Mein Bruttolohn ist 51266 Euro und die Steuer 10.548,00 €.",
        "Der Arbeitsweg 25 km an 220 Tagen",
        "Am 01.03.2026 neuer Job, 12345 Kilometer gefahren",
        "Zeile 31 in Anlage N, § 9 Abs. 1 EStG",
        "Ich fahre 38 Kilometer für 0,38 €",
    ],
)
def test_amounts_and_rules_stay(text: str) -> None:
    assert MASK.hide(text) == text


def test_names_come_back_in_the_answer() -> None:
    assert MASK.show("Person_1 und Kind_1, Person_9") == "Anna Beispiel und Mia, Person_9"


def test_without_a_case_numbers_are_still_replaced() -> None:
    assert Mask().hide("IBAN DE89370400440532013000") == "IBAN [IBAN]"


@pytest.mark.parametrize("year", available_years())
def test_special_categories_are_recognised(year: int) -> None:
    patterns, nodes = sensitive_patterns(year), sensitive_nodes(year)
    for key in (
        "tp.{taxpayer}.church_member",
        "hh.illness_costs",
        "tp.{taxpayer}.disability_degree",
        "src.{source}.union_fees",
        "hh.party_donations",
    ):
        assert key in patterns
    assert {"church_tax", "extraordinary_burdens", "disability_lump_sum", "party_donation_reduction"} <= nodes
    for key in ("src.{source}.gross_wage", "child.{child}.childcare_costs", "src.{source}.commuting_km"):
        assert key not in patterns
    assert not {"balance", "taxable_income", "work_expenses"} & nodes
    # Nothing of the health section slips through under a new name.
    health = {entry.key for entry in load_catalogue(year).entries if entry.section == "health"}
    assert health <= patterns
