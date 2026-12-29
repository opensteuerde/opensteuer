"""Reading the tax certificate of a bank: invented banks, people and amounts, all files made here.

The wording in scripts/sample-bank-certificate.py was typed off the official pattern, not the reader.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest
from opensteuer_app import document_worker
from opensteuer_app.bank_book import fields_of, problem_of, split, tax_is_unusual
from opensteuer_app.bank_certificate import Found, load_bank_lines, load_tables, read_bank_certificate
from opensteuer_app.catalogue import available_years, load_catalogue
from opensteuer_app.wage_certificate import Word
from steuerkern.geld import Euro


def _load_sample_script() -> ModuleType:
    path = Path(__file__).resolve().parents[3].joinpath("scripts", "sample-bank-certificate.py")
    spec = importlib.util.spec_from_file_location("sample_bank_certificate", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sample = _load_sample_script()
# Every line with an amount of its own: name in the sample, name in the reader, printed, read.
ALL = [
    ("income", "capital_income", "12.345,67", "12345.67"),
    ("share_gain", "share_gain", "1.100,01", "1100.01"),
    ("derivative_gain", "derivative_gain", "22,02", "22.02"),
    ("old_fund", "old_fund_gain", "33,03", "33.03"),
    ("substitute", "substitute_base", "44,04", "44.04"),
    ("other_loss", "other_loss", "55,05", "55.05"),
    ("share_loss", "share_loss", "66,06", "66.06"),
    ("derivative_loss", "derivative_loss", "77,07", "77.07"),
    ("worthless_loss", "worthless_loss", "88,08", "88.08"),
    ("allowance", "allowance_used", "1.000,00", "1000.00"),
    ("insurance", "insurance_income", "-110,10", "-110.10"),
    ("insurance_tax", "insurance_tax", "121,11", "121.11"),
    ("insurance_soli", "insurance_soli", "132,12", "132.12"),
    ("insurance_church", "insurance_church", "143,13", "143.13"),
    ("tax", "tax", "2.836,41", "2836.41"),
    ("soli", "soli", "156,00", "156.00"),
    ("church", "church", "165,15", "165.15"),
    ("church_2", "church", "176,16", "176.16"),
    ("foreign_credited", "foreign_credited", "187,17", "187.17"),
    ("foreign_open", "foreign_open", "-198,18", "-198.18"),
    ("accumulated", "old_accumulated", "209,19", "209.19"),
    ("share_gain_before", "share_gain_before", "1.210,20", "1210.20"),
    ("compensation", "compensation", "231,21", "231.21"),
]
GONE_IN_2026 = {"derivative_gain", "derivative_loss", "worthless_loss"}


def _words(data: bytes) -> list[Word]:
    words, _ = document_worker.read_pdf(data, document_worker.LONG_PAGES, document_worker.LONG_WORDS)
    return [Word(*word) for word in words]


def _read(amounts: dict[str, str], year: int = 2025, layout: str = "pattern", **options: object) -> Found:
    found = read_bank_certificate([_words(sample.bank_certificate(amounts, year, layout, **options))], year)
    assert found is not None
    return found


# -- layouts and years ------------------------------------------------------------------------------------


@pytest.mark.parametrize("layout", sample.LAYOUTS)
@pytest.mark.parametrize("year", [2023, 2024, 2025, 2026])
def test_every_line_of_the_pattern_is_read_exactly(year: int, layout: str) -> None:
    lines = [each for each in ALL if year < 2026 or each[0] not in GONE_IN_2026]
    found = _read({name: printed for name, _, printed, _ in lines}, year, layout)
    assert found.lines == [(name, amount) for _, name, _, amount in lines]
    assert (found.unread, found.unknown, found.tables, found.refused) == ([], [], [], [])
    assert (found.years, found.issuer, found.holders) == ({year}, "Musterbank AG", ["Erika Musterfrau"])


def test_every_line_can_be_printed_by_the_sample() -> None:
    known = {name for year in available_years() for name in load_bank_lines(year)}
    assert known - {name for _, name, _, _ in ALL} == {"derivative_gain_before"}


@pytest.mark.parametrize("layout", ["pattern", "table"])
def test_a_number_of_another_year_makes_the_line_unread(layout: str) -> None:
    """Line 12 is the loss without shares until 2025 and the loss with shares from 2026."""
    found = _read({"income": "0,00", "other_loss": "500,00"}, 2026, layout, numbers={"other_loss": "12"})
    assert found.unread == ["other_loss"]
    assert "other_loss" not in dict(found.lines)


@pytest.mark.parametrize("layout", sample.LAYOUTS)
def test_the_loss_lines_of_2025_and_2026_land_on_their_questions(layout: str) -> None:
    for year in (2025, 2026):
        found = _read({"other_loss": "500,00", "share_loss": "70,00"}, year, layout)
        assert fields_of(found.lines, year) == {"cap_other": Euro("-500.00"), "cap_shares": Euro("-70.00")}


def test_taxes_without_numbers_belong_to_what_stands_above_them() -> None:
    printed = {
        "insurance": "900,00",
        "insurance_tax": "225,00",
        "insurance_soli": "12,37",
        "income": "100,00",
    }
    assert dict(_read(printed, layout="short").lines)["insurance_soli"] == "12.37"
    lines = dict(_read({"income": "100,00", "tax": "25,00", "soli": "1,37"}, layout="short").lines)
    assert lines == {"capital_income": "100.00", "tax": "25.00", "soli": "1.37"}


# -- nothing is dropped silently ---------------------------------------------------------------------------


@pytest.mark.parametrize("layout", sample.LAYOUTS)
def test_an_unknown_line_with_an_amount_is_named(layout: str) -> None:
    found = _read({"income": "10,00"}, layout=layout, extra=[("Kapitalerträge der Filiale Mond", "17,00")])
    assert found.lines == [("capital_income", "10.00")]
    assert [text.replace("€", "EUR") for text in found.unknown] == [
        "Kapitalerträge der Filiale Mond 17,00 EUR"
    ]


def test_a_changed_wording_is_not_guessed() -> None:
    found = _read({"income": "100,00", "tax": "25,00"}, wordings={"tax": ["Kapitalertragsteuer Ausland"]})
    assert found.lines == [("capital_income", "100.00")]
    assert found.unknown == ["Kapitalertragsteuer Ausland 25,00 EUR"]


@pytest.mark.parametrize("printed", ["1,234.56", "1.234", "12.50", "250"])
@pytest.mark.parametrize("layout", ["pattern", "table"])
def test_an_amount_in_another_notation_is_unread(printed: str, layout: str) -> None:
    found = _read({"income": "9.000,00", "tax": printed}, layout=layout)
    assert found.unread == ["tax"]


@pytest.mark.parametrize("printed", ["1 234,56", "1.234,56", "1234,56"])
def test_thousands_may_be_set_apart(printed: str) -> None:
    assert _read({"income": printed}).lines == [("capital_income", "1234.56")]


def test_a_minus_where_none_can_be_is_unread() -> None:
    assert _read({"income": "-100,00", "tax": "0,00"}).unread == ["capital_income"]


def test_a_line_printed_twice_is_unread() -> None:
    found = _read({"income": "100,00"}, extra=[("Höhe der Kapitalerträge", "200,00")])
    assert (found.unread, found.lines) == (["capital_income"], [])


def test_a_table_for_information_is_named_once() -> None:
    heading = "Es wurden Anteile an Investmentvermögen in der Rechtsform einer Personengesellschaft"
    rows = [
        (f"{heading} verwahrt", ""),
        ("Musterfonds DE0001234560 10", "50,00"),
        ("Zwei DE0001234578 1", "7,00"),
    ]
    found = _read({"income": "100,00"}, extra=rows)
    assert (found.tables, found.unknown) == (["partnership_funds"], [])


def test_two_readings_of_a_picture_have_to_agree() -> None:
    first = _words(sample.bank_certificate({"income": "100,00", "tax": "25,00"}))
    second = _words(sample.bank_certificate({"income": "100,00", "tax": "26,00"}))
    found = read_bank_certificate([first, second], 2025)
    assert found and (found.unread, found.lines) == (["tax"], [("capital_income", "100.00")])


# -- whose certificate, which year ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("holders", "names"),
    [
        (("Herrn Max Mustermann", "Frau Marie Mustermann"), ["Max Mustermann", "Marie Mustermann"]),
        (("Max und Marie Mustermann",), ["Max", "Marie Mustermann"]),
        (("Mustermann, Max",), ["Max Mustermann"]),
        (("Frau Dr. Erika Musterfrau",), ["Erika Musterfrau"]),
    ],
)
def test_the_names_on_the_certificate(holders: tuple[str, ...], names: list[str]) -> None:
    assert _read({"income": "10,00"}, holders=holders).holders == names


@pytest.mark.parametrize(
    ("options", "reason"),
    [
        ({"when": "für den Zahlungstag 15.03.2025"}, "single_payment"),
        ({"when": "für das Kalenderjahr"}, "year_unclear"),
        ({"when": "für den Zeitraum 01.07.2024 bis 30.06.2025"}, "several_years"),
        ({"mark": "Steuerbescheinigung für ein Treuhandkonto"}, "held_for_others"),
        ({"mark": "Treuhandkonto"}, "held_for_others"),
        ({"holders": ("Erbengemeinschaft Muster",)}, "held_for_others"),
        ({"mark": "einer leistenden Körperschaft, Personenvereinigung"}, "other_pattern"),
    ],
)
def test_certificates_of_another_kind_are_refused(options: dict[str, object], reason: str) -> None:
    assert _read({"income": "10,00"}, **options).refused == [reason]


def test_the_list_of_all_kinds_of_accounts_is_only_a_note() -> None:
    kinds = "Steuerbescheinigung für ein Treuhandkonto/Nießbrauchkonto/Anderkonto/Tafelgeschäfte"
    found = _read({"income": "10,00"}, mark=kinds)
    assert (found.refused, found.notes) == ([], ["trust_box"])


def test_a_missing_page_is_noticed() -> None:
    amounts = {name: printed for name, _, printed, _ in ALL}
    assert _read(amounts, lost_pages=1).refused == ["pages_missing"]


def test_one_of_two_certificates_and_a_corrected_one() -> None:
    found = _read(
        {"income": "10,00"},
        title="Steuerbescheinigung 1 von 2",
        when="für den Zeitraum 01.01.2025 bis 30.06.2025",
    )
    assert (found.part, found.period, found.years) == ((1, 2), "01.01.2025 - 30.06.2025", {2025})
    note = [("Nach § 45a Absatz 5 EStG wurde die Steuerbescheinigung berichtigt.", "")]
    assert _read({"income": "10,00"}, extra=note).notes == ["corrected"]


def test_other_papers_are_no_certificate() -> None:
    texts = [(50, 60 + 14 * n, 10, "Erträgnisaufstellung 2025 der Musterbank AG 12,00") for n in range(8)]
    assert read_bank_certificate([_words(sample.writer.write_pdf(texts))], 2025) is None


# -- arithmetic --------------------------------------------------------------------------------------------


def test_shares_are_taken_out_of_the_other_income() -> None:
    lines = [("capital_income", "1834.56"), ("share_gain", "412.30"), ("tax", "208.64"), ("soli", "11.47")]
    assert fields_of(lines, 2025) == {
        "cap_other": Euro("1422.26"),
        "cap_shares": Euro("412.30"),
        "capital_tax_withheld": Euro("208.64"),
        "capital_soli_withheld": Euro("11.47"),
    }


def test_a_printed_zero_opens_no_rare_topic() -> None:
    lines = [("capital_income", "0.00"), ("old_fund_gain", "0.00"), ("foreign_open", "0.00")]
    assert fields_of(lines, 2025) == {"cap_other": Euro(0)}


@pytest.mark.parametrize(
    ("lines", "problem"),
    [
        ({"capital_income": "1000.00", "tax": "250.00", "soli": "13.75"}, None),
        ({"capital_income": "1000.00", "share_loss": "300.00"}, None),
        ({"other_loss": "500.00"}, None),
        ({"tax": "250.00", "soli": "13.75"}, "incomplete"),
        ({"allowance_used": "250.00"}, "incomplete"),
        ({"other_loss": "500.00", "share_gain": "10.00"}, "incomplete"),
        ({"capital_income": "1000.00", "share_gain": "1000.01"}, "sums"),
        ({"capital_income": "1000.00", "share_gain": "10.00", "share_loss": "5.00"}, "sums"),
        ({"capital_income": "1000.00", "tax": "350.00", "soli": "19.25"}, "sums"),
        ({"capital_income": "1000.00", "tax": "250.00"}, "sums"),
        ({"capital_income": "1000.00", "tax": "250.00", "soli": "137.50"}, "sums"),
        ({"capital_income": "1000.00", "church": "90.00"}, "sums"),
    ],
)
def test_the_certificate_has_to_add_up(lines: dict[str, str], problem: str | None) -> None:
    assert problem_of(list(lines.items()), 2025) == problem


@pytest.mark.parametrize(
    ("lines", "unusual"),
    [
        # 25 % of (3,000 - 1,000); with 9 % church tax (e - 4q) / 4.09, § 32d Abs. 1 Satz 4 EStG.
        ({"capital_income": "3000.00", "allowance_used": "1000.00", "tax": "500.00"}, False),
        (
            {"capital_income": "3000.00", "allowance_used": "1000.00", "tax": "488.99", "church": "44.00"},
            False,
        ),
        ({"capital_income": "3000.00", "foreign_credited": "150.00", "tax": "600.00"}, False),
        ({"capital_income": "3000.00", "allowance_used": "1000.00", "tax": "0.00"}, True),
        ({"capital_income": "3000.00", "allowance_used": "1000.00", "tax": "750.00"}, True),
    ],
)
def test_an_unusual_tax_is_noticed(lines: dict[str, str], unusual: bool) -> None:
    assert tax_is_unusual(list(lines.items()), 2025) is unusual


def test_a_joint_certificate_is_split_without_losing_a_cent() -> None:
    fields = {
        "cap_other": Euro("100.01"),
        "cap_shares": Euro("-0.01"),
        "capital_church_tax_withheld": Euro("5.01"),
    }
    assert split(fields, ["a", "b"], []) == {
        "tp.a.cap_other": Euro("50.01"),
        "tp.b.cap_other": Euro("50.00"),
        "tp.a.cap_shares": Euro("-0.01"),
        "tp.b.cap_shares": Euro("0.00"),
        "tp.a.capital_church_tax_withheld": Euro("2.51"),
        "tp.b.capital_church_tax_withheld": Euro("2.50"),
    }
    only_b = split(fields, ["a", "b"], ["b"])
    assert only_b["tp.b.capital_church_tax_withheld"] == Euro("5.01")
    assert "tp.a.capital_church_tax_withheld" not in only_b


# -- texts -------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("year", available_years())
def test_every_line_says_what_becomes_of_it(year: int) -> None:
    questions = {entry.key for entry in load_catalogue(year).entries}
    for name, line in load_bank_lines(year).items():
        assert line.keys() & {"to", "aside", "attention"}, name
        for suffix in line.get("to", {}):
            assert f"tp.{{taxpayer}}.{suffix}" in questions
    assert all(table.keys() & {"aside", "attention"} for table in load_tables().values())
