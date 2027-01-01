"""Official form lines: the register, and cases with the lines worked out by hand. All cases are invented."""

from __future__ import annotations

import copy
import random
import re
from decimal import Decimal
from itertools import product
from typing import Any

import pytest
from conftest import new_assessment, put_all
from fastapi.testclient import TestClient
from opensteuer_app import forms
from opensteuer_app.catalogue import load_catalogue
from opensteuer_app.forms import FormRegister, build_forms, check_register, load_forms
from opensteuer_app.rule_data import current
from steuerkern.model import Assessment, Child, ChildLink, Fact, IncomeSource, Taxpayer
from steuerkern.yaml_loader import load_file

YEARS = (2023, 2024, 2025)
RAW = load_file(current().catalogue.joinpath("forms", "2025.yaml"))
Rows = dict[tuple[str, str | None, str | None, str | None], dict[str, Any]]


def register(raw: dict[str, Any]) -> FormRegister:
    result = FormRegister(**forms._expanded(raw))
    check_register(result, load_catalogue(2025))
    return result


def evaluate(assessment: Assessment, labels: dict[str, str] | None = None) -> dict[str, Any]:
    return build_forms(assessment, load_catalogue(assessment.year), labels or {})


def lines(result: dict[str, Any], form: str) -> dict[tuple[str | None, str | None], str | None]:
    """Line and Kennzahl to the value that is copied, for one annex."""
    annex = next(item for item in result["forms"] if item["id"] == form)
    return {(row["line"], row["kz"]): row["copy"] for row in annex["lines"]}


def facts(values: dict[str, Any]) -> tuple[Fact, ...]:
    return tuple(Fact(key=key, value=value, origin="user") for key, value in values.items())


# -- the register --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("year", YEARS)
def test_the_register_covers_every_question_of_the_year(year: int) -> None:
    loaded = load_forms(year)
    assert loaded is not None
    assert loaded.checked and loaded.complete


@pytest.mark.parametrize("year", YEARS)
def test_the_lines_that_name_a_year_fit_the_forms(year: int) -> None:
    """Building work of this year and the two before it (Anlage 35c), balances of the year before."""
    raw = load_file(current().catalogue.joinpath("forms", f"{year}.yaml"))
    rows = {form["id"]: form["lines"] for form in raw["forms"]}
    key = "hh.energy_{n}_completion_year"
    work = [row["when"][key] for row in rows["energy"] if key in row.get("when", {})]
    assert work == [[str(year)], [str(year)], [str(year - 1)], [str(year - 2)]]
    dated = [row["label"] for row in rows["other"] if "31.12." in row["label"]]
    assert dated
    assert all(f"31.12.{year - 1}" in label for label in dated)


def test_an_unknown_key_is_an_error() -> None:
    raw = copy.deepcopy(RAW)
    raw["forms"][0]["lines"][0]["keys"] = ["tp.shoe_size"]
    with pytest.raises(ValueError, match="unknown keys"):
        register(raw)


def test_an_unknown_node_is_an_error() -> None:
    raw = copy.deepcopy(RAW)
    raw["forms"][0]["lines"][1]["node"] = "form_shoes"
    with pytest.raises(ValueError, match="unknown node form_shoes"):
        register(raw)


def test_a_line_that_stands_twice_is_an_error() -> None:
    raw = copy.deepcopy(RAW)
    raw["forms"][0]["lines"].append(dict(raw["forms"][0]["lines"][0]))
    with pytest.raises(ValueError, match="lines stand twice"):
        register(raw)


def test_a_question_without_a_place_is_an_error() -> None:
    raw = copy.deepcopy(RAW)
    raw["not_entered"] = raw["not_entered"][1:]
    with pytest.raises(ValueError, match="neither mapped nor listed"):
        register(raw)


def test_a_question_cannot_be_mapped_and_left_out() -> None:
    raw = copy.deepcopy(RAW)
    raw["not_entered"][0]["keys"].append("tp.birth_date")
    with pytest.raises(ValueError, match="mapped and listed"):
        register(raw)


def test_an_amount_needs_a_rounding() -> None:
    raw = copy.deepcopy(RAW)
    line = next(
        item for form in raw["forms"] for item in form["lines"] if item.get("round") and "node" not in item
    )
    del line["round"]
    with pytest.raises(ValueError, match="no rounding"):
        register(raw)


# -- case 1: employee with a way to work and a child ---------------------------------------------------------

EMPLOYEE = Assessment(
    year=2025,
    filing="single",
    taxpayers=(Taxpayer(id="p1"),),
    children=(Child(id="k1"),),
    child_links=(ChildLink(child_id="k1", taxpayer_id="p1", relation="own"),),
    sources=(IncomeSource(id="job", taxpayer_id="p1", kind="employment"),),
    facts=facts(
        {
            "tp.p1.birth_date": "1985-04-12",
            "tp.p1.church_member": True,
            "tp.p1.church_denomination": "rk",
            "tp.p1.health_cost_support": True,
            "src.job.tax_class": "2",
            "src.job.gross_wage": "48250.60",
            "src.job.wage_tax": "6812.33",
            "src.job.solidarity_withheld": "0",
            "src.job.church_tax_withheld": "545.10",
            "src.job.pension_employee": "4487.31",
            "src.job.pension_employer": "4487.31",
            "src.job.health_employee": "4125.42",
            "src.job.health_sick_pay": True,
            "src.job.care_employee": "900.10",
            "src.job.unemployment_employee": "627.26",
            "src.job.commuting_km": "28",
            "src.job.commuting_days": "210",
            "src.job.commuting_own_car": True,
            "src.job.home_office_days": "15",
            "src.job.union_fees": "120.50",
            "src.job.equipment_items": "1",
            "src.job.equipment_1_price": "476",
            "src.job.equipment_1_month": "3",
            "src.job.equipment_1_year": "2025",
            "src.job.equipment_1_computer": True,
            "src.job.equipment_1_vat": "standard",
            "src.job.equipment_1_private_share": "25",
            "src.job.application_costs": "80",
            "src.job.account_fee_flat": True,
            "child.k1.birth_date": "2019-06-01",
            "child.k1.child_benefit_months": "12",
            "child.k1.childcare_costs": "3000.40",
            "child.k1.disability_degree": "50",
            "link.k1.p1.other_parent_full_share": False,
            "link.k1.p1.costs_borne_by_both": True,
            "link.k1.p1.disability_allowance_transfer": True,
            "hh.church_tax_refunded": "35.80",
            "hh.donations": "99.01",
        }
    ),
)


def test_employee_with_a_way_to_work_and_a_child() -> None:
    result = evaluate(EMPLOYEE)
    assert [form["id"] for form in result["forms"]] == [
        "est1a:",
        "provisions:",
        "special_expenses:",
        "employment:p1",
        "child:k1",
    ]
    assert lines(result, "est1a:") == {("8", None): "12.04.1985", ("11", None): "RK"}
    # Contributions are rounded up, refunds down.
    assert lines(result, "provisions:") == {
        ("4", "300"): "4488",
        ("9", "304"): "4488",
        ("11", "320"): "4126",
        ("13", "323"): "901",
        ("43", "370"): "628",
    }
    assert lines(result, "special_expenses:") == {("4", "104"): "35", ("5", "123"): "100"}
    assert lines(result, "employment:p1") == {
        ("4", "168"): "2",
        ("5", "110"): "48250",
        ("6", "140"): "6812,33",
        ("8", "142"): "545,10",
        ("29", "110"): "210",
        ("30", "111"): "28",
        ("31", "112"): "28",
        ("53", "310"): "121",
        ("56", "320"): "357",  # 476 x 75 %
        ("58", "335"): "15",
        ("64", "380"): "96",  # 80 + account fee 16
    }
    child = lines(result, "child:k1")
    assert child == {
        ("6", "16"): "01.06.2019",
        ("6", "15"): "1530",  # 12 x 255 / 2
        ("10", "02"): "1",
        ("59", "25"): "50",
        ("67", "51"): None,  # the part of the other parent is not asked for
        ("72", None): "3001",
    }


def test_values_the_employer_sends_are_marked() -> None:
    annex = next(form for form in evaluate(EMPLOYEE)["forms"] if form["id"] == "employment:p1")
    marked = {row["line"] for row in annex["lines"] if row["edata"]}
    assert marked == {"4", "5", "6", "8"}


# -- case 2: couple with pensions and capital income ---------------------------------------------------------

COUPLE = Assessment(
    year=2025,
    filing="joint",
    taxpayers=(Taxpayer(id="p1"), Taxpayer(id="p2")),
    sources=(
        IncomeSource(id="r1", taxpayer_id="p1", kind="pension"),
        IncomeSource(id="r2", taxpayer_id="p1", kind="pension"),
        IncomeSource(id="r3", taxpayer_id="p2", kind="pension"),
    ),
    facts=facts(
        {
            "tp.p1.birth_date": "1953-02-03",
            "tp.p2.birth_date": "1955-09-30",
            "tp.p1.church_member": False,
            "tp.p2.church_member": True,
            "tp.p2.church_denomination": "ev",
            "src.r1.pension_kind": "statutory",
            "src.r1.pension_annual": "18000.50",
            "src.r1.pension_start_year": "2019",
            "src.r2.pension_kind": "statutory",
            "src.r2.pension_annual": "4200",
            "src.r2.pension_start_year": "2020",
            "src.r3.pension_kind": "annuity",
            "src.r3.pension_annual": "3600",
            "src.r3.pension_start_year": "2021",
            "src.r3.pension_start_age": "65",
            "tp.p1.private_basic_health": "2400.10",
            "tp.p1.health_refunds": "150.90",
            "tp.p1.cap_other": "2000.90",
            "tp.p1.cap_shares": "-300",
            "tp.p1.capital_tax_withheld": "500.22",
            "tp.p1.capital_soli_withheld": "27.51",
            "tp.p2.cap_other": "-100",
            "tp.p2.cap_shares": "250",
            "tp.p2.cap_fund_equity": "1000",
            "tp.p2.maintenance_paid": "0",
            "tp.p1.other_insurance": "100.20",
            "tp.p2.other_insurance": "200.20",
            "tp.p2.disability_degree": "80",
            "tp.p2.disability_mark_g": True,
            "tp.p1.care_grade": "5",
            "tp.p1.care_persons_sharing": "1",
            "hh.illness_costs": "1234.01",
        }
    ),
)
NAMES = {"p1": "Alex", "p2": "Kim"}


def test_couple_with_pensions_and_capital_income() -> None:
    result = evaluate(COUPLE, NAMES)
    main = next(form for form in result["forms"] if form["id"] == "est1a:")
    assert [(row["line"], row["person"], row["copy"]) for row in main["lines"]] == [
        ("8", "Alex", "03.02.1953"),
        ("11", "Alex", "VD"),
        ("20", "Kim", "30.09.1955"),
        ("23", "Kim", "EV"),
    ]
    assert lines(result, "provisions:") == {
        ("23", "350"): "2401",
        ("25", "352"): "150",
        ("46", "502"): "301",  # 100.20 + 200.20 = 300.40, one field for both
    }
    # The marks of the card: person B is in lines 7 to 9; grade 5 is entered as 4; no other carers is a 0.
    assert lines(result, "burdens:") == {
        ("7", "155"): "80",
        ("8", "154"): "1",
        ("15", "203"): "4",
        ("17", "200"): "1",
        ("18", "201"): "0",
        ("21", "251"): "1",
        ("24", "302"): "1235",
    }
    # Two pensions of one person stand side by side on one annex; dates and the adjustment are not asked.
    assert lines(result, "pension:p1") == {
        ("4", "101"): "18000",
        ("4", "151"): "4200",
        ("6", "103"): None,
        ("6", "153"): None,
    }
    assert lines(result, "pension:p2") == {("13", "131"): "3600", ("14", "132"): None}
    # A loss from shares does not reduce interest: 2,000.90 stays, the loss has its own line.
    first = lines(result, "capital:p1")
    assert first == {
        ("7", "210"): "2000",
        ("13", "216"): "300",
        ("16, 17", "217, 218"): None,
        ("37", "280"): "500,22",
        ("38", "281"): "27,51",
    }
    # Person B: -100 + 1,000 x 70 % = 600 and 250 from shares.
    assert lines(result, "capital:p2") == {("7", "410"): "850", ("8", "412"): "250"}


# -- case 3: self-employed with cash accounting --------------------------------------------------------------

FREELANCER = Assessment(
    year=2025,
    filing="single",
    taxpayers=(Taxpayer(id="p1"),),
    sources=(IncomeSource(id="own", taxpayer_id="p1", kind="self_employed"),),
    facts=facts(
        {
            "src.own.cash_accounting": True,
            "src.own.eur_small_business": False,
            "src.own.eur_special_items": False,
            "src.own.eur_revenue": "60000",
            "src.own.eur_vat_collected": "11400",
            "src.own.eur_goods": "5000",
            "src.own.eur_input_vat": "1000",
            "src.own.eur_vat_paid": "8000",
            "src.own.eur_meals": "200",
            "src.own.eur_gift_items": "2",
            "src.own.eur_gift_1_amount": "40",
            "src.own.eur_gift_2_amount": "60",
            "src.own.eur_phone_costs": "600",
            "src.own.eur_phone_business_percent": "60",
            "src.own.eur_vehicle": "private",
            "src.own.eur_vehicle_km": "2000",
            "src.own.home_office_days": "100",
            "src.own.business_travel": True,
            "src.own.travel_days_full": "2",
            "src.own.travel_days_partial": "1",
            "src.own.travel_three_month_limit_ok": True,
            "src.own.travel_other_costs": "120",
            "src.own.travel_accommodation": "200",
            "src.own.eur_assets": "2",
            "src.own.eur_asset_1_kind": "movable",
            "src.own.eur_asset_1_method": "digital",
            "src.own.eur_asset_1_net_price": "1500",
            "src.own.eur_asset_1_vat": "285",
            "src.own.eur_asset_1_year": "2025",
            "src.own.eur_asset_1_month": "2",
            "src.own.eur_asset_2_kind": "movable",
            "src.own.eur_asset_2_method": "immediate",
            "src.own.eur_asset_2_net_price": "500",
            "src.own.eur_asset_2_vat": "95",
            "src.own.eur_asset_2_year": "2025",
            "src.own.eur_asset_2_month": "5",
        }
    ),
)


def test_self_employed_with_cash_accounting() -> None:
    result = evaluate(FREELANCER)
    # Receipts 60,000 + 11,400 = 71,400. Expenses: 5,000 + 1,500 + 500 + 360 + 200 + (1,000 + 285 + 95)
    # + 8,000 + 40 + 140 + 70 + 600 + 120 + 600 = 18,510. Profit 52,890.
    assert lines(result, "cash:own") == {
        ("8", "103"): "3",
        ("9", "104"): "1",
        ("15", "112"): "60000,00",
        ("17", "140"): "11400,00",
        ("23", "159"): "71400,00",
        ("27", "100"): "5000,00",
        ("33", "130"): "1500,00",
        ("36", "132"): "500,00",
        ("43", "280"): "360,00",  # 600 x 60 %
        ("44", "221"): "200,00",
        ("57", "185"): "1380,00",
        ("58", "186"): "8000,00",
        ("62", "164"): "60,00",  # above the limit of 50 per person
        ("62", "174"): "40,00",
        ("63", "165"): "60,00",  # 30 % of 200
        ("63", "175"): "140,00",
        ("64", "171"): "70,00",  # 2 x 28 + 14
        ("66", "163"): "600,00",  # 100 x 6
        ("70", "146"): "120,00",
        ("71", "147"): "600,00",  # 2,000 x 0.30
        ("75", "199"): "18510,00",
        ("97", "219"): "52890,00",
    }
    # The low value asset has no line in the register of assets.
    assert lines(result, "assets:own") == {
        ("55", "420"): "1500,00",
        ("57", "422"): "1500,00",
        ("59", "424"): "1500,00",
        ("63", "490"): "1500,00",
    }
    assert lines(result, "self_employed:p1") == {("4\u20136", "100"): "52890"}
    assert not any(form["id"].startswith("withdrawals") for form in result["forms"])


def test_the_lines_of_the_cash_accounting_2026() -> None:
    # Form of 2026 (BMF 01.09.2026): new line 27 for farms, goods in line 29, later lines one further down.
    bought = {f"src.own.eur_asset_{n}_year": "2026" for n in (1, 2)}
    result = evaluate(with_facts(FREELANCER, bought, year=2026))
    assert result["available"] is False  # the other forms of 2026 are not published
    assert [form["name"] for form in result["forms"]] == ["Anlage EÜR", "Anlage AVEÜR"]
    assert lines(result, "cash:own") == {
        ("8", "103"): "3",
        ("9", "104"): "1",
        ("15", "112"): "60000,00",
        ("17", "140"): "11400,00",
        ("23", "159"): "71400,00",
        ("29", "100"): "5000,00",
        ("34", "130"): "1500,00",
        ("37", "132"): "500,00",
        ("44", "280"): "360,00",
        ("45", "221"): "200,00",
        ("58", "185"): "1380,00",
        ("59", "186"): "8000,00",
        ("63", "164"): "60,00",
        ("63", "174"): "40,00",
        ("64", "165"): "60,00",
        ("64", "175"): "140,00",
        ("65", "171"): "70,00",
        ("67", "163"): "600,00",
        ("71", "146"): "120,00",
        ("72", "147"): "600,00",
        ("76", "199"): "18510,00",
        ("98", "219"): "52890,00",
    }
    assert lines(result, "assets:own") == {
        ("55", "420"): "1500,00",
        ("57", "422"): "1500,00",
        ("59", "424"): "1500,00",
        ("63", "490"): "1500,00",
    }


# -- further rules -------------------------------------------------------------------------------------------


def with_facts(assessment: Assessment, values: dict[str, Any], **changes: Any) -> Assessment:
    kept = tuple(fact for fact in assessment.facts if fact.key not in values)
    added = facts({key: value for key, value in values.items() if value is not None})
    return assessment.model_copy(update={"facts": kept + added, **changes})


def test_certain_lines_stay_when_an_answer_is_missing() -> None:
    result = evaluate(
        with_facts(
            EMPLOYEE,
            {
                "src.job.equipment_1_month": None,
                "src.job.equipment_1_computer": False,
                "src.job.equipment_1_price": "2000",
            },
        )
    )
    annex = next(form for form in result["forms"] if form["id"] == "employment:p1")
    by_line = {row["line"]: row for row in annex["lines"]}
    assert by_line["5"]["copy"] == "48250"
    assert by_line["56"]["copy"] is None
    assert by_line["56"]["problem"]["kind"] == "missing"
    assert "Arbeitsmittel 1" in by_line["56"]["problem"]["text"]


def test_a_refused_line_names_the_reason() -> None:
    result = evaluate(with_facts(FREELANCER, {"src.own.eur_special_items": True}))
    annex = next(form for form in result["forms"] if form["id"] == "cash:own")
    by_line = {row["line"]: row for row in annex["lines"]}
    assert by_line["27"]["copy"] == "5000,00"
    assert by_line["97"]["value"] is None
    assert by_line["97"]["problem"]["kind"] == "refused"


def test_a_flat_rate_replaces_the_single_expenses() -> None:
    # Writer: 30 % of 6,000 = 1,800, below the limit of 3,600. The real expense of 500 has no line.
    source = IncomeSource(id="own", taxpayer_id="p1", kind="self_employed")
    case = Assessment(
        year=2025,
        filing="single",
        taxpayers=(Taxpayer(id="p1"),),
        sources=(source,),
        facts=facts(
            {
                "src.own.cash_accounting": True,
                "src.own.eur_small_business": True,
                "src.own.eur_special_items": False,
                "src.own.eur_revenue": "6000",
                "src.own.eur_office": "500",
                "src.own.eur_flat_activity": "writer",
                "src.own.eur_flat_conditions_met": True,
                "src.own.eur_flat_use": True,
            }
        ),
    )
    rows = lines(evaluate(case), "cash:own")
    assert rows == {
        ("8", "103"): "3",
        ("9", "104"): "1",
        ("12", "111"): "6000,00",
        ("23", "159"): "6000,00",
        ("24", "195"): "1800,00",
        ("75", "199"): "1800,00",
        ("97", "219"): "4200,00",
    }


def test_more_than_two_pensions_need_a_second_annex() -> None:
    more = IncomeSource(id="r4", taxpayer_id="p1", kind="pension")
    case = with_facts(
        COUPLE,
        {"src.r4.pension_kind": "statutory", "src.r4.pension_annual": "600"},
        sources=(*COUPLE.sources, more),
    )
    assert lines(evaluate(case, NAMES), "pension:p1.2")[("4", "101")] == "600"


def test_rent_in_part_of_the_house() -> None:
    # 80 of 200 square metres are let: 40 % of the interest of 5,000 and of the tax of 300.
    source = IncomeSource(id="haus", taxpayer_id="p1", kind="rental")
    case = Assessment(
        year=2025,
        filing="single",
        taxpayers=(Taxpayer(id="p1"),),
        sources=(source,),
        facts=facts(
            {
                "src.haus.rental_property_type": "building",
                "src.haus.rental_abroad": False,
                "src.haus.rental_ownership_percent": "100",
                "src.haus.rental_rent": "9600",
                "src.haus.rental_service_charges": "1200",
                "src.haus.rental_loan_interest": "5000",
                "src.haus.rental_property_tax": "300",
                "src.haus.rental_area_total": "200",
                "src.haus.rental_area_rented": "80",
                "src.haus.rental_completion_date": "1990-01-01",
                "src.haus.rental_acquired_date": "2010-01-01",
                "src.haus.rental_cost_total": "250000",
                "src.haus.rental_land_cost": "50000",
                "src.haus.rental_depreciation_before": "60000",
            }
        ),
    )
    rows = lines(evaluate(case), "rental:haus")
    # Depreciation 2 % of 200,000 = 4,000, let part 1,600. Costs 1,600 + 2,000 + 120 = 3,720.
    # The three dates of the house share line 7.
    assert {place: rows[place] for place in rows if place != ("7", None)} == {
        ("11", "54"): "200",
        ("12", "55"): "120",
        ("15", "01"): "9600",
        ("20", "04"): "1200",
        ("32", None): "10800",
        ("34", None): "40",
        ("35", "30"): "1600",
        ("47", None): "40",
        ("48", "33"): "2000",
        ("75", "52"): "120",
        ("83", None): "3720",
        ("85", None): "7080",
        ("86", "20"): "7080",
    }


def _one_person(values: dict[str, Any], *sources: IncomeSource, year: int = 2025) -> Assessment:
    person = Taxpayer(id="p1")
    base = {"tp.p1.birth_date": "1985-04-12", "tp.p1.church_member": False}
    return Assessment(
        year=year, filing="single", taxpayers=(person,), sources=sources, facts=facts(base | values)
    )


_LET = {
    "rental_property_type": "building",
    "rental_rent": "12000",
    "rental_loan_interest": "2000",
    "rental_cost_total": "0",
    "rental_land_cost": "0",
    "rental_depreciation_before": "0",
    "rental_completion_date": "2000-01-01",
    "rental_acquired_date": "2000-01-01",
}


def _let(**values: Any) -> dict[str, Any]:
    return {f"src.haus.{key}": value for key, value in (_LET | values).items()}


@pytest.mark.parametrize("year", [2023, 2024, 2025])
def test_limited_liability_uses_its_own_main_form(year: int) -> None:
    abroad = {
        "lives_abroad": True,
        "limited_liability": True,
        "limited_extended": False,
        "treaty_limited_income": False,
        "residence_state": "polen",
        "residence_eu_eea": True,
        "eu_eea_national": True,
        "health_cost_support": False,
    }
    case = _one_person(
        {f"tp.p1.{key}": value for key, value in abroad.items()} | _let(rental_abroad=False),
        IncomeSource(id="haus", taxpayer_id="p1", kind="rental"),
        year=year,
    )
    result = evaluate(case)
    ids = {form["id"] for form in result["forms"]}
    assert "est1c:" in ids and not ids & {"est1a:", "residence:", "special_expenses:"}
    assert lines(result, "est1c:")[("15", None)] == "Polen"
    # 12,000 rent - 2,000 interest.
    assert next(v for (_, kz), v in lines(result, "rental:haus").items() if kz == "20") == "10000"


@pytest.mark.parametrize("year", [2023, 2024, 2025])
def test_rent_abroad_also_stands_in_the_foreign_annex(year: int) -> None:
    values = {
        "rental_abroad": True,
        "rental_abroad_state": "spanien",
        "rental_abroad_method": "unknown",
        "rental_abroad_eu_eea": True,
        "rental_abroad_tax": "1000.20",
    }
    source = IncomeSource(id="haus", taxpayer_id="p1", kind="rental")
    result = evaluate(_one_person(_let(**values), source, year=year))
    rows = lines(result, "foreign_rent:p1")
    assert (rows[("4", None)], rows[("7", "107")], rows[("12", "109")]) == ("Spanien", "10000", "1001")


@pytest.mark.parametrize(
    ("year", "wages", "tax", "credited"),
    [(2023, "22", "24", "1800,00"), (2024, "22", "24", "1800,00"), (2025, "23", "25", "1800")],
)
def test_border_commuter_to_switzerland(year: int, wages: str, tax: str, credited: str) -> None:
    item = {
        "state": "schweiz",
        "type": "wages",
        "method": "unknown",
        "income": "40000",
        "tax_paid": "2500",
        "wage_tax_withheld": False,
        "border_commuter": True,
        "border_days_away": "10",
        "border_full_time": True,
    }
    values = {f"tp.p1.abroad_1_{key}": value for key, value in item.items()}
    values |= {"tp.p1.abroad_items": "1", "tp.p1.abroad_rare_cases": "none", "src.job.gross_wage": "40000"}
    source = IncomeSource(id="job", taxpayer_id="p1", kind="employment")
    result = evaluate(_one_person(values, source, year=year))
    rows = lines(result, "border_commuters:p1")
    # At most 4.5 % of 40,000 = 1,800 of the 2,500 is credited; until 2024 the form has a field for the cents.
    assert (rows[("4", "117")], rows[(wages, "116")], rows[(tax, "135")]) == ("0", "40000", credited)
    assert "foreign:p1" not in {form["id"] for form in result["forms"]}


def test_endpoint(client: TestClient) -> None:
    assessment = new_assessment(client, year=2025)
    client.post(f"/assessments/{assessment}/entities", json={"id": "p1", "kind": "taxpayer", "label": "Alex"})
    empty = client.get(f"/assessments/{assessment}/forms").json()
    assert empty["available"] is True
    put_all(client, assessment, {"tp.p1.birth_date": "1985-04-12"})
    result = client.get(f"/assessments/{assessment}/forms").json()
    assert [row["copy"] for row in result["forms"][0]["lines"]] == ["12.04.1985"]


def test_a_year_without_all_its_forms_says_so(client: TestClient) -> None:
    register = load_forms(2026)
    assert register is not None and not register.complete
    assert [form.name for form in register.forms] == ["Anlage EÜR", "Anlage AVEÜR", "Anlage SZ"]
    assessment = new_assessment(client, year=2026)
    empty = client.get(f"/assessments/{assessment}/forms").json()
    assert (empty["available"], empty["forms"]) == (False, [])
    client.post(f"/assessments/{assessment}/entities", json={"id": "p1", "kind": "taxpayer", "label": "Alex"})
    put_all(client, assessment, {"tp.p1.birth_date": "1985-04-12"})
    assert client.get(f"/assessments/{assessment}/forms").json()["available"] is False


def one_source(kind: str, values: dict[str, Any], **personal: Any) -> dict[str, Any]:
    case = Assessment(
        year=2025,
        filing="single",
        taxpayers=(Taxpayer(id="p1"),),
        sources=(IncomeSource.model_validate({"id": "x", "taxpayer_id": "p1", "kind": kind}),),
        facts=facts({f"src.x.{key}": value for key, value in values.items()} | personal),
    )
    return evaluate(case)


def test_interest_that_is_not_deductible() -> None:
    # BMF 02.11.2018, example 5: loss 100,000, withdrawals 80,000, contributions 5,000.
    result = one_source(
        "business",
        {
            "cash_accounting": True,
            "eur_small_business": True,
            "eur_special_items": False,
            "eur_revenue": "0",
            "eur_other_costs": "85000",
            "eur_interest_other": "15000",
            "eur_withdrawals": "80000",
            "eur_contributions": "5000",
            "eur_over_withdrawals_prior": "-10000",
            "eur_withdrawals_prior": "0",
            "eur_contributions_prior": "0",
        },
    )
    rows = lines(result, "withdrawals:x")
    assert {place: rows[place] for place in rows if int(str(place[0])) >= 11} == {
        ("11", None): "-100000,00",
        ("12", "100"): "80000,00",
        ("14", "210"): "5000,00",
        ("15", None): "175000,00",  # 80,000 + 100,000 - 5,000
        ("16", "315"): "-10000,00",
        ("17", None): "165000,00",
        ("20", None): "80000,00",
        ("23", None): "5000,00",
        ("24", None): "75000,00",
        ("25", None): "4500,00",  # 6 % of the lower 75,000
        ("26", None): "15000,00",
        ("29", None): "12950,00",  # 15,000 - 2,050
        ("30", None): "4500,00",
    }


def test_double_household() -> None:
    # Ten months of 1,100, at most 1,000 each; two trips of 300 km by car at the beginning and the end.
    result = one_source(
        "employment",
        {
            "double_household": True,
            "dhh_abroad": False,
            "dhh_own_household": True,
            "dhh_months": "10",
            "dhh_rent_monthly": "1100",
            "dhh_trip_km": "300",
            "dhh_family_trips": "30",
            "dhh_company_car": False,
            "dhh_first_last_trips": "2",
            "dhh_meal_days_14": "10",
            "dhh_meal_days_28": "20",
            "dhh_employer_meals": False,
        },
    )
    rows = lines(result, "double_household:x")
    assert {place: rows[place] for place in rows if place[0] != "8"} == {
        ("9", "503"): "1",
        ("13", "510"): "2",
        ("14", "511"): "600",
        ("17", "514"): "300",
        ("17", "515"): "30",
        ("23", "530"): "10000",
        ("25", "541"): "10",
        ("26", "542"): "20",
    }


def test_double_household_with_other_vehicles() -> None:
    # 10 of 30 trips without the company car, by train for 90; first trip 300 km by motorcycle.
    values: dict[str, Any] = {
        "double_household": True,
        "dhh_own_household": True,
        "dhh_months": "10",
        "dhh_trip_km": "300",
        "dhh_family_trips": "30",
        "dhh_company_car": True,
        "second_home_own_trips": "10",
        "second_home_trip_details": True,
        "second_home_tickets": "90",
        "second_home_motorcycle_km": "300",
        "second_home_prior_trip": True,
        "second_home_prior_trip_days": "30",
        "dhh_meal_days_14": "5",
    }
    rows = lines(one_source("employment", values), "double_household:x")
    assert rows == {
        ("9", "503"): "1",
        ("11", "505"): "1",
        ("13", "510"): "3",
        ("15", "522"): "300",
        ("17", "514"): "300",
        ("17", "515"): "10",
        ("18", "516"): "90",
        ("25", "541"): "5",
    }
    values["second_home_commute_instead"] = True
    rows = lines(one_source("employment", values), "double_household:x")
    assert rows == {("9", "503"): "1", ("11", "505"): "1", ("12", "506"): "1"}


def test_the_means_of_the_way_to_work_are_not_claimed_unasked() -> None:
    wage = {"tax_class": "1", "gross_wage": "40000", "commuting_km": "22", "commuting_days": "180"}
    shown = {}
    for car in (None, True, False):
        given = wage if car is None else {**wage, "commuting_own_car": car}
        [form] = [f for f in one_source("employment", given)["forms"] if f["id"] == "employment:p1"]
        found = [line for line in form["lines"] if line["line"] == "33"]
        shown[car] = [(line["value"], line["problem"] and line["problem"]["text"]) for line in found]
    assert shown[None] == [(None, "Bist du mit dem eigenen Auto gefahren?")]
    assert shown[False] == [("22", None)]
    assert shown[True] == []


def test_employment_lines_of_e3o() -> None:
    # Ferry 200 and parking 100 stand in line 64 beside the way with actual costs (2 x 30 km x 200 x 0.30 =
    # 3,600; the allowance would be 20 x 200 x 0.30 + 10 x 200 x 0.38 = 1,960).
    values = {
        "tax_class": "1",
        "gross_wage": "40000",
        "benefit_employer": "1500.90",
        "commuting_km": "30",
        "commuting_days": "200",
        "commuting_own_car": True,
        "commuting_flat_taxed_reimbursement": "240.50",
        "commuting_special": True,
        "commuting_ferry_costs": "200",
        "commuting_agency_subsidy": "50",
        "commuting_disability_costs": True,
        "commuting_disability_all_year": True,
        "commuting_other_costs": "100",
        "business_travel": True,
        "travel_three_month_limit_ok": True,
        "travel_days_full": "20",
        "travel_driver": True,
        "travel_driver_days": "20",
        "service_pension_gross": "4000",
        "service_pension_start_year": "2020",
        "service_pension_base": "0",
        "service_pension_one_off": True,
        "service_pension_special": "4000",
        "service_pension_costs": "150",
    }
    person = {"tp.p1.disability_degree": "80", "tp.p1.benefit_foreign": "300.70"}
    result = one_source("employment", values, **person)
    rows = lines(result, "employment:p1")
    expected = {
        ("15", "204"): "4000",
        ("20", "119"): "1500",
        ("28", "115"): "1",
        ("29", "110"): "200",
        ("30", "111"): "30",
        ("31", "112"): "30",
        ("51", "295"): "240",
        ("52", "291"): "50",
        ("61", None): "200",
        ("64", "380"): "300",
        ("70", "411"): "20",
        ("74", "472"): "20",
        ("78", "682"): "150",
    }
    assert {place: rows.get(place) for place in expected} == expected
    assert lines(result, "est1a:")[("36", "136")] == "300"


def test_farm_with_two_financial_years() -> None:
    # July to June: half of 20,001 is 10,000.50, half of 30,000 is 15,000. Income is rounded down.
    result = one_source(
        "agriculture",
        {
            "farm_average_rate": False,
            "farm_financial_year": "july",
            "farm_years": "2",
            "farm_year_1_profit": "20001",
            "farm_year_2_profit": "30000",
        },
    )
    rows = {(row["line"], row["kz"]): row["copy"] for row in result["forms"][0]["lines"] if row["copy"]}
    assert rows == {
        ("7", None): "20001",
        ("7", "10"): "10000",
        ("8", None): "30000",
        ("8", "12"): "15000",
    }


def test_sale_of_a_practice() -> None:
    # 190,000 - 10,000 costs - 40,000 assets = 140,000; the tax office deducts the allowance itself.
    values = {
        "profit": "25000.90",
        "disposal": True,
        "disposal_date": "2025-06-30",
        "disposal_price": "190000",
        "disposal_costs": "10000",
        "disposal_assets_value": "40000",
        "disposal_special": False,
        "disposal_transition_result": "0",
        "disposal_allowance_request": True,
        "disposal_allowance_used_before": False,
        "disposal_reduced_rate": False,
        "disposal_reduced_rate_used_before": False,
    }
    born = {"tp.p1.birth_date": "1960-01-01"}
    result = one_source("self_employed", values, **born)
    assert lines(result, "self_employed:p1") == {("4\u20136", "100"): "25000", ("35", "200"): "140000"}
    values["disposal_allowance_request"] = False
    result = one_source("self_employed", values, **born)
    assert lines(result, "self_employed:p1") == {("4\u20136", "100"): "25000", ("43", "230"): "140000"}


# -- any answers ---------------------------------------------------------------------------------------------

_KINDS = {
    "job": "employment",
    "shop": "business",
    "own": "self_employed",
    "rent": "pension",
    "haus": "rental",
    "hof": "agriculture",
}


def _any_answers(seed: int, year: int) -> Assessment:
    """Every question answered with some valid value, whether the answers fit together or not."""
    pick = random.Random(seed)
    people = ("p1", "p2")
    owners = {"taxpayer": people, "child": ("k1",), "source": tuple(_KINDS)}
    answers: dict[str, Any] = {}
    for entry in load_catalogue(year).entries:
        if pick.random() < 0.15:
            continue
        for ids in product(*(owners[name] for name in re.findall(r"\{(taxpayer|child|source)\}", entry.key))):
            key = entry.key.replace("{n}", "1")
            for owner in ids:
                key = re.sub(r"\{(taxpayer|child|source)\}", owner, key, count=1)
            low = Decimal(entry.min or "0")
            answers[key] = {
                "amount": "1234.56",
                "number": str(max(low, Decimal(pick.choice(("1", "2"))))),
                "yes_no": pick.random() < 0.5,
                "text": "FR",
                "date": pick.choice(("2010-03-01", f"{year}-05-01")),
                "days": pick.choice(("none", f"{year}-01-15,{year}-02-15")),
                "choice": pick.choice(entry.options or ("",)),
                "checks": pick.choice(entry.options or ("",)),
            }[entry.type]
    return Assessment(
        year=year,
        filing="joint",
        taxpayers=tuple(Taxpayer(id=person) for person in people),
        children=(Child(id="k1"),),
        child_links=tuple(ChildLink(child_id="k1", taxpayer_id=person, relation="own") for person in people),
        sources=tuple(IncomeSource(id=name, taxpayer_id="p1", kind=kind) for name, kind in _KINDS.items()),
        facts=facts(answers),
    )


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("year", YEARS)
def test_any_answers_give_a_page_with_unique_lines(seed: int, year: int) -> None:
    rows = [row for form in evaluate(_any_answers(seed, year))["forms"] for row in form["lines"]]
    assert len(rows) > 50
    # The ticks are stored under the id.
    assert len({row["id"] for row in rows}) == len(rows)
    for row in rows:
        assert (row["value"] is None) == (row["problem"] is not None), row


# -- case: burdens, adult child, shared household (E3n) ------------------------------------------------------

STUDENT = Assessment(
    year=2025,
    filing="single",
    taxpayers=(Taxpayer(id="p1"),),
    children=(Child(id="k1"),),
    child_links=(ChildLink(child_id="k1", taxpayer_id="p1", relation="own"),),
    facts=facts(
        {
            "tp.p1.birth_date": "1970-04-12",
            "tp.p1.church_member": False,
            "tp.p1.single_parent_months": "0",
            "tp.p1.volunteer_as_employee": True,
            "tp.p1.side_job_instructor_pay": "3600",
            "tp.p1.side_job_on_certificate": False,
            "tp.p1.volunteer_conditions_met": True,
            "tp.p1.volunteer_instructor_paid_tax_free": "0",
            "tp.p1.volunteer_honorary_paid_tax_free": "0",
            "tp.p1.care_mark_h": True,
            "hh.funeral_costs": "9000.10",
            "hh.funeral_refunds": "1500",
            "hh.funeral_estate": "3000.90",
            "hh.craftsmen_labour": "8000",
            "hh.shared_household": True,
            "tp.p1.own_household_part_year": False,
            "hh.household_split_agreed": True,
            "hh.household_split_craftsmen": "80",
            "hh.voter_group_donations": "100",
            "child.k1.birth_date": "2003-05-10",
            "child.k1.child_benefit_months": "7",
            "child.k1.training_all_year": False,
            "child.k1.training_from": "2022-09-01",
            "child.k1.training_to": "2025-07-15",
            "child.k1.first_training_done": True,
            "child.k1.first_training_date": "2025-07-15",
            "child.k1.work_over_20": True,
            "child.k1.work_from": "2025-07-20",
            "child.k1.work_to": "2025-12-31",
            "child.k1.education_away_months": "7",
            "link.k1.p1.other_parent_full_share": False,
            "link.k1.p1.education_share_percent": "25",
        }
    ),
)


def test_burdens_adult_child_and_shared_household() -> None:
    result = evaluate(STUDENT)
    burdens = lines(result, "burdens:")
    assert burdens[("16", "205")] == "1"
    assert burdens[("17", "200")] == "1"
    # Costs are rounded up, payments and the estate down.
    assert {place: burdens[place] for place in (("33", "310"), ("34", "311"), ("35", "314"))} == {
        ("33", "310"): "9001",
        ("34", "311"): "1500",
        ("35", "314"): "3000",
    }
    assert lines(result, "household_services:") == {("9", "214"): "8000", ("14", "226"): "80"}
    assert lines(result, "special_expenses:")[("8", "129")] == "100"
    child = lines(result, "child:k1")
    assert child[("16", "80")] == "01.09.2022 bis 15.07.2025"
    assert child[("22", "84")] == "1"
    assert child[("23", None)] == "1"
    assert child[("25", None)] == "20.07.2025 bis 31.12.2025"
    assert child[("55", "88")] == "25"


def test_pay_of_a_side_job_shows_anlage_n_without_an_employer() -> None:
    # 3,600 less the 3,000 of § 3 Nr. 26 for 2025: 600 are wages without wage tax (line 18).
    side_job = lines(evaluate(STUDENT), "employment:p1")
    assert side_job == {("18", "115"): "600", ("19", "118"): "3000"}
    assert "employment:p1" not in [form["id"] for form in evaluate(EMPTY)["forms"]]


EMPTY = STUDENT.model_copy(update={"facts": tuple(f for f in STUDENT.facts if "side_job" not in f.key)})


def test_insurance_outside_the_wage_certificate() -> None:
    values = {
        "tp.p1.birth_date": "1970-01-01",
        "tp.p1.statutory_health_paid": "8000.10",
        "tp.p1.statutory_sick_pay": "all",
        "tp.p1.statutory_care_paid": "1900",
        "tp.p1.statutory_refunds": "100.90",
        "tp.p1.statutory_refunds_with_sick_pay": "50",
        "tp.p1.occupational_scheme": "12000",
        "tp.p1.pension_exempt": "managing",
        "tp.p1.pension_from_job": False,
        "tp.p1.foreign_insurer": "other",
        "tp.p1.foreign_health": "500",
        "tp.p1.maintenance_paid": "9000",
        "tp.p1.maintenance_insurance": "1000",
        "tp.p1.maintenance_insurance_sick_pay": "800",
        "child.k1.birth_date": "2012-01-01",
        "child.k1.child_benefit_months": "12",
        "child.k1.insurance_policy": "own",
        "child.k1.own_insurance_health": "900",
        "child.k1.own_insurance_sick_pay": "300",
        "child.k1.insurance_health": "77",
        "child.k2.birth_date": "1990-01-01",
        "child.k2.child_benefit_months": "0",
        "child.k2.insurance_policy": "mine",
        "child.k2.insurance_health": "1500",
        "hh.others_health": "200",
        "link.k1.p1.other_parent_full_share": False,
        "link.k2.p1.other_parent_full_share": False,
    }
    result = evaluate(
        Assessment(
            year=2025,
            filing="single",
            taxpayers=(Taxpayer(id="p1"),),
            children=(Child(id="k1"), Child(id="k2")),
            child_links=(
                ChildLink(child_id="k1", taxpayer_id="p1", relation="own"),
                ChildLink(child_id="k2", taxpayer_id="p1", relation="own"),
            ),
            facts=facts(values),
        )
    )
    provisions = lines(result, "provisions:")
    # The insurer outside the EU leaves line 28 empty; the grown-up child is another person: 1,500 + 200.
    assert {key[0]: value for key, value in provisions.items()} == {
        "5": "12000",
        "16": "8001",
        "17": "8001",
        "18": "1900",
        "19": "100",
        "20": "50",
        "39": "1700",
        "51": "1",
        "54": "2",
    }
    special = lines(result, "special_expenses:")
    assert {key[0]: value for key, value in special.items()} == {"29": "9000", "31": "1000", "32": "800"}
    first = {key[0]: value for key, value in lines(result, "child:k1").items()}
    assert (first["31"], first["32"]) == ("900", "300")
    assert "27" not in first  # belongs to a policy of the taxpayer, which this child does not have


# -- case: partnerships and a sale of shares (E3q) ----------------------------------------------------------


def test_partnerships_and_sale_of_shares() -> None:
    first = {"type": "partnership", "kind": "business", "share": "12000", "special_result": "-1000.50"}
    first |= {"trade_tax_base": "300", "trade_tax_payable": "1300", "more": True, "rare_cases": "none"}
    first |= {"partial_income": "5000", "partial_income_included": True, "disposal": False}
    second = {"type": "partnership", "kind": "self_employed", "share": "4000", "more": False}
    third = {"type": "partnership", "kind": "business", "share": "-700", "more": False}
    sale = {"event": "liquidation", "holding_percent": "10", "sold_percent": "10", "price": "30000"}
    sale |= {"acquisition_cost": "24000", "costs": "1000"}
    answers: dict[str, object] = {"tp.p1.birth_date": "1970-01-01", "tp.p1.church_member": False}
    answers |= {"tp.p1.participations": "3", "tp.p1.share_sales": "1"}
    for n, entry in enumerate((first, second, third), start=1):
        answers |= {f"tp.p1.participation_{n}_{key}": value for key, value in entry.items()}
    answers |= {f"tp.p1.share_sale_1_{key}": value for key, value in sale.items()}
    case = Assessment(year=2025, filing="single", taxpayers=(Taxpayer(id="p1"),), facts=facts(answers))
    result = evaluate(case)
    # 12,000 - 1,000.50 - 40 % of 5,000 = 8,999.50.
    assert lines(result, "participation_business:p1") == {
        ("16", "14"): "8999",
        ("19", "16"): "-700",
        ("47", "24"): "2000",
        ("51", "64"): "300",
        ("52", "66"): "1300",
    }
    assert lines(result, "participation_self_employed:p1") == {("15", "120"): "4000"}
    # 30,000 - 1,000 - 24,000 = 5,000, 60 % = 3,000; the tax office takes off the allowance.
    assert lines(result, "share_sales:p1") == {
        ("85", None): "3",
        ("86", None): "10",
        ("87", "16"): "10",
        ("88", None): "30000",
        ("89", None): "1000",
        ("90", None): "24000",
        ("93", None): "5000",
        ("94", "18"): "3000",
    }
    # The form of 2023 has one line for each result, and one line for the taxable gains from shares.
    result = evaluate(case.model_copy(update={"year": 2023}))
    assert lines(result, "participation_business:p1") == {
        ("10", "14"): "8999",
        ("12", "16"): "-700",
        ("31", "24"): "2000",
        ("35", "64"): "300",
        ("36", "66"): "1300",
    }
    assert lines(result, "participation_self_employed:p1") == {("9", "120"): "4000"}
    assert lines(result, "share_sales:p1") == {("55", "28"): "3000"}


# -- case: pensions and payments received (E3p) ---


def test_pensions_and_payments_received_of_e3p() -> None:
    # Germany: 18,120 taxed. Poland: 9,600 - 20 % of 8,400 = 7,920, its share of the lump sum 31.02: 7,888.98.
    german = {"kind": "statutory", "annual": "21600.40", "start_year": 2020, "reference_annual": "17400"}
    foreign = {
        "kind": "statutory",
        "annual": "9600",
        "start_year": 2020,
        "reference_annual": "8400",
        "abroad": True,
        "abroad_state": "polen",
        "abroad_method": "credit",
        "abroad_tax_paid": "300.10",
        "abroad_lump_sum": False,
        "foreign_currency": False,
    }
    person = {
        "birth_date": "1955-01-11",
        "church_member": False,
        "maintenance_receives": True,
        "maintenance_received": "6000",
        "maintenance_received_insurance": "1200",
        "maintenance_received_insurance_sick_pay": "0",
        "equalisation_received": "500",
        "recurring_receives": True,
        "recurring_income": "100",
        "services_22_3": "100",
        "crypto_services_income": "200",
        "crypto_services_costs": "10",
        "cap_late_interest": "40",
    }
    case = Assessment(
        year=2025,
        filing="single",
        taxpayers=(Taxpayer(id="p1"),),
        sources=(
            IncomeSource(id="g", taxpayer_id="p1", kind="pension"),
            IncomeSource(id="f", taxpayer_id="p1", kind="pension"),
        ),
        facts=facts(
            {f"src.g.pension_{key}": value for key, value in german.items()}
            | {f"src.f.pension_{key}": value for key, value in foreign.items()}
            | {f"tp.p1.{key}": value for key, value in person.items()}
        ),
    )
    result = evaluate(case)
    assert lines(result, "pension:p1")[("4", "101")] == "21600"
    abroad = lines(result, "pension_abroad:p1")
    assert (abroad[("4", None)], abroad[("5", "351")]) == ("Polen", "9600")
    assert abroad[("6", None)] is None  # asked for by the form, not by opensteuer
    credit = lines(result, "foreign_pension_tax:p1")
    assert (credit[("7", "107")], credit[("12", "109")]) == ("7888", "301")
    other = lines(result, "sales:")
    expected = {
        ("4", "158"): "100",
        ("5", "146"): "6000",
        ("6", "148"): "1200",
        ("10", "142"): "500",
        ("14", "162"): "1",
        ("18", "164"): "300",
        ("19", "176"): "10",
    }
    assert {place: other.get(place) for place in expected} == expected
    assert lines(result, "capital:p1") == {("26a", "237"): "40"}


# -- forms of 2024: pay taxed at the reduced rate has lines of its own ---------------------------------------


def test_severance_on_the_forms_of_2024() -> None:
    case = Assessment(
        year=2024,
        filing="single",
        taxpayers=(Taxpayer(id="p1"),),
        sources=(IncomeSource(id="job", taxpayer_id="p1", kind="employment"),),
        facts=facts(
            {
                "tp.p1.birth_date": "1985-04-12",
                "tp.p1.church_member": False,
                "src.job.tax_class": "1",
                "src.job.gross_wage": "48000",
                "src.job.wage_tax": "7000",
                "src.job.reduced_wages": "20000",
                "src.job.reduced_wage_tax": "4000.50",
                "src.job.severance": "20000",
                "src.job.multi_year_wage": "3000",
                "src.job.extraordinary_concentrated": True,
            }
        ),
    )
    rows = lines(evaluate(case), "employment:p1")
    assert rows[("5", "110")] == "48000"
    assert rows[("17", "166")] == "20000"
    # 20,000 + 3,000 - 20,000 of Nr. 10
    assert rows[("18", "165")] == "3000"
    assert rows[("19", "146")] == "4000,50"
