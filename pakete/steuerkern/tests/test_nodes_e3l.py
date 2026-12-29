"""E3l: agriculture and forestry (§§ 4a, 13, 13a, 14, 32c, 34b EStG), monuments (§§ 7h, 7i, 10f, 10g) and
§ 35b.

Expected values are computed by hand in the comments. Tariff of § 32a Abs. 1 EStG for 2026, 17,800 to 69,878:
z = (zvE - 17,799) / 10,000; tax = (173.10 z + 2,397) z + 1,034.87. All persons have the lump sum of 36 EUR.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from builders import build, euro, person, salaried, status, value
from steuerkern.engine import Status
from steuerkern.geld import Euro
from steuerkern.nodes.inheritance_relief import relief

D = Decimal
FARM = (("f1", "a", "agriculture"),)


def _farm(profits: tuple[str | int, ...], kind: str = "calendar", **fields: Any) -> dict[str, Any]:
    facts: dict[str, Any] = {
        "farm_average_rate": False,
        "farm_financial_year": kind,
        "farm_years": len(profits),
    }
    facts |= {f"farm_year_{n}_profit": str(p) for n, p in enumerate(profits, start=1)}
    return {f"src.f1.{key}": val for key, val in (facts | fields).items()}


def _average(kind: str = "calendar", years: int = 1, **fields: Any) -> dict[str, Any]:
    facts: dict[str, Any] = {
        "farm_average_rate": True,
        "farm_average_rate_allowed": True,
        "farm_financial_year": kind,
        "farm_years": years,
    }
    return {f"src.f1.{key}": val for key, val in (facts | fields).items()}


def _case(facts: dict[str, Any], **kwargs: Any) -> Any:
    return person(other_sources=FARM, facts=facts, **kwargs)


def _reason(assessment: Any, node: str, entity: str | None = None) -> str:
    result = value(assessment, node, entity)
    assert result.status == Status.UNSUPPORTED, (result.status, result.missing)
    return str(result.reason)


# --- profit and financial year ---------------------------------------------------------------------


@pytest.mark.parametrize("year", [2025, 2026])
@pytest.mark.parametrize(
    ("kind", "profits", "expected"),
    [
        ("july", ("20001", "30000"), "25000.50"),  # 6/12 + 6/12
        ("may", ("12000", "24000"), "20000"),  # 4/12 + 8/12 = 4,000 + 16,000
        ("october", ("12000", "24000"), "15000"),  # 9/12 + 3/12 = 9,000 + 6,000
        ("september", ("12000", "24000"), "16000"),  # 8/12 + 4/12 = 8,000 + 8,000
        ("july", ("-6000", "2000"), "-2000"),  # -3,000 + 1,000
        ("calendar", ("12000",), "12000"),
    ],
)
def test_split_of_the_financial_year(year: int, kind: str, profits: tuple[str, ...], expected: str) -> None:
    assert euro(_case(_farm(profits, kind), year=year), "agriculture_income", "a") == D(expected)


def test_farm_that_began_in_the_year() -> None:
    # Began on 1 October: nine months to 30 June, three of them in the year: 9,000 x 3/9 = 3,000.
    facts = _farm(
        ("9000",), "other", farm_whole_months=True, farm_year_1_months=9, farm_year_1_months_in_year=3
    )
    assert euro(_case(facts), "farm_current_profit", "f1") == 3000
    facts["src.f1.farm_whole_months"] = False
    assert "first of a month" in _reason(_case(facts), "farm_current_profit", "f1")


def test_number_of_financial_years_must_fit() -> None:
    assert "needs 2 entries" in _reason(_case(_farm(("9000",), "july")), "farm_current_profit", "f1")
    assert "needs 1 entries" in _reason(_case(_farm(("1", "2"))), "farm_current_profit", "f1")
    missing = value(_case(_farm((), "july", farm_years=2)), "farm_current_profit", "f1")
    assert missing.missing == ("src.f1.farm_year_1_profit",)


def test_cash_accounting_only_for_the_calendar_year() -> None:
    facts = {
        "src.f1.cash_accounting": True, "src.f1.farm_average_rate": False,
        "src.f1.farm_financial_year": "calendar", "src.f1.eur_small_business": True,
        "src.f1.eur_special_items": False, "src.f1.eur_vehicle_private_use": False,
        "src.f1.eur_revenue": "30000", "src.f1.eur_goods": "5000",
    }  # fmt: skip
    assert euro(_case(facts), "agriculture_income", "a") == 25000  # 30,000 - 5,000
    other = facts | {"src.f1.farm_financial_year": "july"}
    assert "calendar year" in _reason(_case(other), "agriculture_income", "a")
    both = facts | {"src.f1.farm_year_1_profit": "1"}
    assert "does not belong" in _reason(_case(both), "agriculture_income", "a")


def test_partial_income_and_the_church_tax_adjustment() -> None:
    case = _case(_farm(("10000",), partial_income_exempt="400", partial_income_nondeductible="100"))
    assert euro(case, "agriculture_income", "a") == 9700
    assert euro(case, "partial_income_adjustment") == 300


# --- average rates ---------------------------------------------------------------------------------

_PARTS = {
    "farm_year_1_area": "18.5", "farm_year_1_animal_units": "35", "farm_year_1_use_fruit": "0.5",
    "farm_year_1_use_bees": "30", "farm_year_1_wood_felled": "10000", "farm_year_1_wood_standing": "1000",
    "farm_year_1_wood_costs": "300", "farm_year_1_forest_other": "200", "farm_year_1_special_gains": "-500",
    "farm_year_1_commercial_receipts": "2000", "farm_year_1_rent_receipts": "1200",
    "farm_year_1_capital_receipts": "100",
}  # fmt: skip


@pytest.mark.parametrize("year", [2025, 2026])
def test_average_rate_profit(year: int) -> None:
    # 18.5 ha x 350 = 6,475; (35 - 25) x 300 = 3,000; fruit above 0.34 ha 1,000; 30 colonies: 0.
    # Wood 10,000 x 45 % + 1,000 x 80 % - 300 = 5,000; other forest 200; special -500; commercial 2,000 x 40 %
    # = 800; rent 1,200; interest 100. Together 17,275.
    assert euro(_case(_average(**_PARTS), year=year), "farm_current_profit", "f1") == 17275


def test_average_rate_in_a_short_financial_year() -> None:
    # Fixed amounts 10,475 x 6/12 = 5,237.50, the rest 6,800 in full.
    facts = _average(
        "other", farm_whole_months=True, farm_year_1_months=6, farm_year_1_months_in_year=6, **_PARTS
    )
    assert euro(_case(facts), "farm_current_profit", "f1") == D("12037.50")


def test_average_rates_over_two_financial_years() -> None:
    # 10 ha x 350 x 6/12 + 12 ha x 350 x 6/12 = 1,750 + 2,100.
    facts = _average("july", 2, farm_year_1_area=10, farm_year_1_animal_units=0)
    facts |= {"src.f1.farm_year_2_area": 12, "src.f1.farm_year_2_animal_units": 25}
    assert euro(_case(facts), "farm_current_profit", "f1") == 3850


@pytest.mark.parametrize(
    ("fields", "text"),
    [
        ({"farm_year_1_area": "20.01"}, "above the limits"),
        ({"farm_year_1_animal_units": "50.1"}, "above the limits"),
        ({"farm_year_1_forest_area": 51}, "above the limits"),
        ({"farm_year_1_use_vineyard": "0.67"}, "above the limit"),
        ({"farm_year_1_area": 0, "farm_year_1_forest_area": 10}, "only has forest"),
        ({"farm_average_rate_allowed": False}, "duty to keep books"),
        ({"farm_year_1_profit": "5000"}, "does not belong"),
    ],
)
def test_average_rates_refused(fields: dict[str, Any], text: str) -> None:
    facts = _average(**({"farm_year_1_area": 10, "farm_year_1_animal_units": 0} | fields))
    assert text in _reason(_case(facts), "farm_current_profit", "f1")


# --- allowance and existing sums -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("profit", "allowance"),
    [("10000", 900), ("500", 500), ("30700", 900), ("30701", 0), ("-2000", 0)],
)
def test_allowance_single(profit: str, allowance: int) -> None:
    case = _case(_farm((profit,)))
    assert euro(case, "farm_allowance") == allowance
    assert euro(case, "total_income") == D(profit) - allowance


@pytest.mark.parametrize(
    ("own", "partner", "allowance"),
    [("3000", "0", 1800), ("1000", "-400", 600), ("61400", "0", 1800), ("61401", "0", 0)],
)
def test_allowance_joint_adds_the_farms_first(own: str, partner: str, allowance: int) -> None:
    facts = _farm((own,))
    facts |= {key.replace("src.f1", "src.f2"): val for key, val in _farm((partner,)).items()}
    case = build(
        filing="joint",
        taxpayers=("a", "b"),
        other_sources=(*FARM, ("f2", "b", "agriculture")),
        facts=facts | {"tp.a.birth_date": "1990-01-01", "tp.b.birth_date": "1990-01-01"},
    )
    assert euro(case, "farm_allowance") == allowance


def test_old_age_relief_uses_the_income_before_the_allowance() -> None:
    # Born 1940: 40 %, at most 1,900. 4,000 x 40 % = 1,600; total 4,000 - 1,600 - 900 = 1,500.
    case = _case(_farm(("4000",)), birth="1940-05-05")
    assert euro(case, "old_age_relief", "a") == 1600
    assert euro(case, "total_income") == 1500


def test_side_income_after_the_allowance() -> None:
    # Wages 20,000 - 1,230 + farm 1,300 = 20,070, so the allowance applies: 1,300 - 900 = 400, not above 410.
    facts = _farm(("1300",)) | {"src.s1.wage_tax": "0", "src.s1.tax_class": "1"}
    case = salaried(20000, other_sources=FARM, facts=facts)
    assert euro(case, "side_income", "a") == 400
    assert euro(case, "hardship_relief") == 400
    assert value(case, "assessment_reason").value.kind == "application"
    more = salaried(20000, other_sources=FARM, facts=facts | {"src.f1.farm_year_1_profit": "1311"})
    assert value(more, "assessment_reason").value.numbers == ("1",)


def test_farm_income_in_the_trade_tax_denominator() -> None:
    # Taxable 60,000 - 36 = 59,964: z = 4.2165, tax 14,219. Half of the positive income is commercial:
    # 7,109.50, below 4 x 3,000 and the 10,000 payable.
    facts = _farm(("30000",)) | {
        "src.b1.cash_accounting": False, "src.b1.profit": "30000",
        "src.b1.trade_tax_base_amount": "3000", "src.b1.trade_tax_payable": "10000",
    }  # fmt: skip
    case = person(other_sources=(*FARM, ("b1", "a", "business")), facts=facts)
    assert euro(case, "tariff_tax") == 14219
    assert euro(case, "trade_tax_reduction") == D("7109.50")
    wrong = _case(_farm(("30000",), trade_tax_payable="1"))
    assert "a farm" in _reason(wrong, "trade_tax_reduction")


def test_farm_income_in_the_church_tax_split_of_one_member() -> None:
    # Taxable 80,000 - 72 = 79,928: 2 x tax(39,964), z = 2.2165, 7,198 = 14,396. Bavaria splits by income,
    # here 40,000 to 40,000: 7,198 x 8 % = 575.84.
    facts = _farm(("40000",)) | {
        "src.b1.cash_accounting": False, "src.b1.profit": "40000",
        "src.b1.trade_tax_base_amount": "0", "src.b1.trade_tax_payable": "0",
        "tp.a.birth_date": "1990-01-01", "tp.b.birth_date": "1990-01-01", "tp.a.church_member": True,
        "tp.b.church_member": False, "tp.a.state": "BY", "tp.a.church_denomination": "rk",
        "tp.a.health_cost_support": False, "tp.b.health_cost_support": False,
    }  # fmt: skip
    case = build(
        filing="joint", taxpayers=("a", "b"), other_sources=(*FARM, ("b1", "b", "business")), facts=facts
    )
    assert euro(case, "church_tax") == D("575.84")


def test_farm_loss_is_a_loss_of_the_year() -> None:
    assert euro(_case(_farm(("-5000",))), "loss_arising", "a") == 5000


def test_sale_of_the_farm_counts_in_its_year_with_the_five_year_rule() -> None:
    # Gain 250,000 - 150,000 = 100,000, not split; the current profit is (10,000 + 30,000) / 2.
    sale = {
        "disposal": True, "disposal_special": False, "disposal_date": "2026-09-30",
        "disposal_price": "250000", "disposal_assets_value": "150000", "disposal_transition_result": "0",
    }  # fmt: skip
    case = _case(_farm(("10000", "30000"), "july", **sale))
    assert euro(case, "farm_disposal_income", "a") == 100000
    assert euro(case, "agriculture_income", "a") == 120000
    assert euro(case, "business_profit", "a") == 0
    assert euro(case, "extraordinary_income") == 100000
    wrong = _case(_farm(("10000", "30000"), "july", **sale | {"disposal_transition_result": "5"}))
    assert "financial year" in _reason(wrong, "farm_current_profit", "f1")
    # Allowance of § 16 Abs. 4 from 55 years on: 45,000 (gain below 136,000).
    old = _case(
        _farm(("0",), **sale, disposal_allowance_request=True, disposal_allowance_used_before=False),
        birth="1960-01-01",
    )
    assert euro(old, "agriculture_income", "a") == 55000


def test_foreign_farm_income_in_the_eu_has_no_progression() -> None:
    facts: dict[str, Any] = {"tp.a.abroad_items": 1, "tp.a.abroad_rare_cases": "none"}
    item = {
        "state": "Frankreich", "type": "agriculture", "method": "exempt", "income": "8000", "proof": True,
        "untaxed_reasons": "none", "german_rules": True, "eu_eea": True,
    }  # fmt: skip
    facts |= {f"tp.a.abroad_1_{key}": val for key, val in item.items()}
    assert euro(_case(_farm(("30000",)) | facts), "foreign_progression_income") == 0
    facts["tp.a.abroad_1_eu_eea"] = False
    assert euro(_case(_farm(("30000",)) | facts), "foreign_progression_income") == 8000


# --- damaged wood ----------------------------------------------------------------------------------


def _wood(**fields: Any) -> dict[str, Any]:
    facts = {"wood_reduced_rate": True, "wood_special_order": False, "wood_conditions_met": True} | fields
    return {f"src.f1.{key}": val for key, val in facts.items()}


def _split(facts: dict[str, Any]) -> tuple[Decimal, Decimal]:
    case = _case(facts)
    return euro(case, "wood_income_within_yield"), euro(case, "wood_income_above_yield")


def test_wood_income_by_volume_official_examples() -> None:
    # EStH H 34b.4: 180,000 EUR, 6,000 cubic metres, 800 of them regular.
    year = {
        "farm_year_1_wood_income": "180000", "farm_year_1_wood_volume": 6000,
        "farm_year_1_wood_volume_damage": 5200,
    }  # fmt: skip
    farm = _farm(("200000",))
    # Yield rate 1,000: 180,000 x 1,000 / 6,000 = 30,000 and x 4,200 / 6,000 = 126,000.
    assert _split(farm | _wood(**year, wood_yield_rate=1000)) == (30000, 126000)
    # Above 50 hectares without a yield rate all of it gets half the rate: 180,000 x 5,200 / 6,000.
    assert _split(farm | _wood(**year, wood_forest_area=60)) == (156000, 0)
    assert _split(farm | _wood(**year, wood_yield_rate=1000) | _wood(wood_conditions_met=False)) == (0, 0)


def test_wood_income_with_average_rates_official_example() -> None:
    # EStH H 34b.6: receipts 24,000 - 55 % = 10,800; 600 cubic metres, 100 regular; 40 ha x 5 = 200.
    # 10,800 x 200 / 600 = 3,600 and x 300 / 600 = 5,400.
    facts = _average(farm_year_1_area=10, farm_year_1_animal_units=0, farm_year_1_wood_felled="24000")
    wood = _wood(farm_year_1_wood_volume=600, farm_year_1_wood_volume_damage=500, wood_forest_area=40)
    assert _split(facts | wood) == (3600, 5400)


def test_wood_income_over_two_financial_years_official_example() -> None:
    # EStH H 34b.5, year 03: 21,000 x 400/600 = 14,000 and -6,000 x 100/300 = -2,000, half of each: 6,000. The
    # partnership adds 2,000 and 6,000 from its finding: 8,000 and 6,000.
    wood = _wood(
        wood_yield_rate=500,
        farm_year_1_wood_income="21000", farm_year_1_wood_volume=600, farm_year_1_wood_volume_damage=400,
        farm_year_2_wood_income="-6000", farm_year_2_wood_volume=300, farm_year_2_wood_volume_damage=100,
    )  # fmt: skip
    share = _farm(("9000",)) | _wood(
        wood_from_notice=True, wood_notice_within="2000", wood_notice_above="6000"
    )
    facts = _farm(("21000", "-6000"), "july") | wood
    facts |= {key.replace("src.f1", "src.f2"): val for key, val in share.items()}
    case = person(other_sources=(*FARM, ("f2", "a", "agriculture")), facts=facts)
    assert euro(case, "wood_income_within_yield") == 8000
    assert euro(case, "wood_income_above_yield") == 6000


def _notice(profit: str, within: str, above: str, **facts: Any) -> Any:
    wood = _wood(wood_from_notice=True, wood_notice_within=within, wood_notice_above=above)
    return _case(_farm((profit,)) | wood | facts)


def test_tax_with_damaged_wood() -> None:
    # Taxable 60,000: tax 14,233, average 23.7216 %. 20,000 x 11.8608 % + 10,000 x 5.9304 % = 2,372.16 +
    # 593.04 = 2,965.20, cut to 2,965. Rest 30,000: z = 1.2201, tax 4,217. Together 7,182.
    assert euro(_notice("60036", "20000", "10000"), "tariff_tax") == 7182
    # Wood income above the taxable income: 40,000 at half of 18.0225 % (tax 7,209) = 3,604.50, cut to 3,604.
    assert euro(_notice("40036", "50000", "0"), "tariff_tax") == 3604
    assert "deductions lower" in _reason(_notice("40036", "30000", "20000"), "tariff_tax")


def test_tax_with_damaged_wood_and_progression() -> None:
    # Benefits 11,230 - 1,230 = 10,000. Average rate of 50,000 + 10,000: 23.7216 %; 20,000 x 11.8608 % =
    # 2,372. Rest 30,000 at the rate of 40,000 (7,209 / 40,000): 5,406.75, cut to 5,406.
    case = _notice("50036", "20000", "0", **{"tp.a.benefit_unemployment": "11230"})
    assert euro(case, "tariff_tax") == 7778


def test_damaged_wood_refused_cases() -> None:
    compensation = {"src.f1.profit_extraordinary": "5000", "src.f1.profit_extraordinary_concentrated": True}
    assert "34b" in _reason(_notice("60036", "20000", "0", **compensation), "tariff_tax")
    assert "set off" in _reason(_notice("60036", "20000", "-1000"), "wood_income_within_yield")
    ordered = _notice("60036", "1", "0", **{"src.f1.wood_special_order": True})
    assert "by order" in _reason(ordered, "tariff_tax")
    # A loss from all damaged wood together: no reduced rate (R 34b.5 Abs. 1 Satz 4).
    assert euro(_notice("60036", "-2000", "500"), "wood_income_above_yield") == 0


def test_tariff_smoothing_only_in_2025() -> None:
    facts = _farm(("60036",)) | {"hh.tariff_smoothing": True}
    assert euro(_case(facts), "assessed_income_tax") == 14233
    assert "32c" in _reason(_case(facts, year=2025), "assessed_income_tax")


# --- monuments and cultural assets -----------------------------------------------------------------


def _rental(facts: dict[str, Any], year: int = 2026) -> Any:
    base = {
        "rental_property_type": "building",
        "rental_monument_works": 1,
        "rental_monument_conditions_met": True,
    }
    return person(
        other_sources=(("r1", "a", "rental"),),
        facts={f"src.r1.{key}": val for key, val in (base | facts).items()},
        year=year,
    )


@pytest.mark.parametrize(
    ("completed", "expected"), [(2026, 9000), (2019, 9000), (2018, 7000), (2015, 7000), (2014, 0)]
)
def test_increased_depreciation_of_a_rented_monument(completed: int, expected: int) -> None:
    facts = {"rental_monument_1_cost": "100000", "rental_monument_1_completion_year": completed}
    assert euro(_rental(facts), "rental_monument_depreciation", "r1") == expected


def test_rented_monument_income_and_sale() -> None:
    # Building 200,000 x 2 % = 4,000 a year, half in 2026 (let to June) = 2,000. Works 100,000 from 2024:
    # 9,000 in 2026, book value 100,000 - 27,000 = 73,000. Income 20,000 - 2,000 - 9,000 = 9,000.
    # Gain 400,000 - (300,000 - 8,000 - 2,000) - 73,000 = 37,000.
    facts = {
        "rental_monument_1_cost": "100000", "rental_monument_1_completion_year": 2024, "rental_rent": "20000",
        "rental_cost_total": "300000", "rental_land_cost": "100000", "rental_acquired_date": "2024-01-01",
        "rental_completion_date": "1990-01-01", "rental_end_date": "2026-07-01", "rental_sold": True,
        "rental_sale_contract_date": "2026-06-01", "rental_purchase_contract_date": "2023-12-01",
        "rental_depreciation_before": "8000", "rental_sale_price": "400000",
    }  # fmt: skip
    case = _rental(facts)
    assert euro(case, "rental_property_income", "r1") == 9000
    assert euro(case, "rental_sale_gain", "r1") == 37000


def test_monument_works_refused_cases() -> None:
    facts = {"rental_monument_1_cost": "1", "rental_monument_1_completion_year": 2024}
    node = "rental_monument_depreciation"
    assert "without certificate" in _reason(
        _rental(facts | {"rental_monument_conditions_met": False}), node, "r1"
    )
    assert "§ 7b" in _reason(_rental(facts | {"rental_special": True}), node, "r1")


def test_certified_maintenance_is_spread_without_residential_use() -> None:
    facts = {
        "rental_monument_works": 0, "rental_spread_count": 1, "rental_spread_1_amount": "10000",
        "rental_spread_1_years": 5, "rental_spread_1_year": 2025, "rental_spread_certified": True,
    }  # fmt: skip
    assert euro(_rental(facts), "rental_spread_maintenance", "r1") == 2000  # 10,000 / 5


def _own_home(year: int = 2026, **fields: Any) -> Any:
    item = {
        "kind": "home_building", "cost": "50000", "completion_year": 2017, "income_use": False,
        "obstacles": "none",
    }  # fmt: skip
    facts = {f"hh.monument_1_{key}": val for key, val in (item | fields).items()}
    return _case(_farm(("60036",)) | facts | {"hh.monuments": 1}, year=year)


def test_own_monument_is_deducted_for_ten_years() -> None:
    # 50,000 x 9 % = 4,500; 2017 is the first of ten years up to 2026. Income 60,036 - 36 - 4,500 = 55,500.
    assert euro(_own_home(), "monument_deduction") == 4500
    assert euro(_own_home(), "income") == 55500
    assert (
        euro(_own_home(kind="cultural_asset", completion_year=2025, year=2025), "monument_deduction") == 4500
    )
    assert euro(_own_home(completion_year=2016), "monument_deduction") == 0
    assert euro(_own_home(obstacles="no_certificate"), "monument_deduction") == 0
    assert "for the first time" in _reason(_own_home(income_use=True), "monument_deduction")


# --- inheritance tax -------------------------------------------------------------------------------


def test_relief_as_computed_by_the_federal_fiscal_court() -> None:
    # BFH 13.03.2018, IX R 23/17: favoured 269,530 x 105,570 / 269,530 = 105,570; tax on it
    # 382,826 x 105,570 / 963,292 = 41,955.02; 11,615 / 269,530 = 4.31 %; 41,955.02 x 4.31 % = 1,808.26 (the
    # court: 1,808).
    amounts = (Euro(n) for n in ("382826", "269530", "963292", "11615", "105570", "163960"))
    assert relief(*amounts).betrag == D("1808.26")


def _heir(**fields: Any) -> Any:
    facts = {
        "relief": True, "death_date": "2022-03-01", "prior_gifts": False, "tax": "11000", "taxable": "100000",
        "allowances": "100000", "income": "30018",
    } | fields  # fmt: skip
    extra = fields.pop("extra", {})
    facts.pop("extra", None)
    return _case(_farm(("60036",)) | {f"hh.inheritance_{key}": val for key, val in facts.items()} | extra)


def test_inheritance_relief() -> None:
    # Tax 14,233 on 60,000. Favoured 30,018 / 2 = 15,009, a quarter of 60,036: 3,558.25. 11,000 / 200,000
    # = 5.5 %: 195.70 (195.70375). Assessed 14,233 - 195.70 = 14,037.30.
    assert euro(_heir(), "inheritance_tax_relief") == D("195.70")
    assert euro(_heir(), "assessed_income_tax") == D("14037.30")
    assert euro(_heir(death_date="2021-12-31"), "inheritance_tax_relief") == 0
    assert "earlier gifts" in _reason(_heir(prior_gifts=True), "inheritance_tax_relief")
    severance = {"src.f1.profit_extraordinary": "5000", "src.f1.profit_extraordinary_concentrated": True}
    assert "§§ 34 and 34b" in _reason(_heir(extra=severance), "inheritance_tax_relief")
    assert status(_heir(tax="200000"), "inheritance_tax_relief") == "unsupported"
