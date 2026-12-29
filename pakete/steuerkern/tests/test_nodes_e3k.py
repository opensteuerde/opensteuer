"""E3k: business cars, flat expense rates and business leftovers (docs/engine/e3k-business-leftovers.md).

Expected values are computed by hand in the comments or taken from the examples of the BMF letters. Tariff of
§ 32a Abs. 1 EStG for 2026:
    17,800 to 69,878: z = (zvE - 17,799) / 10,000; tax = (173.10 z + 2,397) z + 1,034.87
    69,879 to 277,825: tax = 0.42 zvE - 11,135.63; above: 0.45 zvE - 19,470.38
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from builders import build, euro, value
from steuerkern.engine import Status
from steuerkern.geld import Euro
from steuerkern.nodes._reduced_rate import both_rates_tax

D = Decimal


def _case(facts: dict[str, Any], *, year: int = 2026, small: bool = True, kind: str = "business") -> Any:
    base = {
        "tp.a.birth_date": "1965-01-01",
        "tp.a.church_member": False,
        "tp.a.health_cost_support": False,
        "src.b1.cash_accounting": True,
        "src.b1.eur_small_business": small,
        "src.b1.eur_special_items": False,
        "src.b1.eur_vehicle_private_use": False,
        "src.b1.eur_revenue": "50000",
    }
    own = {f"src.b1.{key}": val for key, val in facts.items()}
    return build(year=year, other_sources=(("b1", "a", kind),), facts=base | own)


def _get(facts: dict[str, Any], node: str = "cash_profit", **kwargs: Any) -> Decimal:
    return euro(_case(facts, **kwargs), node, "b1")


def _refused(facts: dict[str, Any], node: str = "cash_profit", **kwargs: Any) -> str:
    result = value(_case(facts, **kwargs), node, "b1")
    assert result.status == Status.UNSUPPORTED, (result.status, result.missing)
    return str(result.reason)


def _car(costs: str = "10000", **fields: Any) -> dict[str, Any]:
    """One leased car with private use in all months; `costs` are its running costs."""
    values = {
        "fuel": "combustion", "list_price": "30000", "method": "flat", "mostly_business": True, "asset": 0,
        "private_months": 12, "running_costs": costs,
    } | fields  # fmt: skip
    return {
        "eur_vehicle": "business", "eur_vehicle_private_use": True, "eur_vehicle_costs": costs, "eur_cars": 1,
    } | {f"eur_car_1_{key}": val for key, val in values.items()}  # fmt: skip


def _asset(**fields: Any) -> dict[str, Any]:
    values = {"kind": "movable", "month": 1, "year": 2026, "method": "straight"} | fields
    return {"eur_assets": 1} | {f"eur_asset_1_{key}": val for key, val in values.items()}


# --- 1 percent rule -------------------------------------------------------------------------------


def test_flat_rule_with_cost_cap_and_commuting() -> None:
    # BMF 18.11.2009, example 4: 35,600 x 0.03 % x 27 x 12 = 3,460.32 and 1 % x 12 = 4,272 are capped at
    # 7,400, so 3,939.68 are left for the private use. Allowance of 2026: 200 x 27 x 0.38 = 2,052.
    # 50,000 + 3,939.68 - 7,400 + 3,460.32 - 2,052 = 47,948.
    facts = _car("7400", list_price="35600", commute_months=12) | {
        "eur_commute_km": 27, "eur_commute_days": 200, "eur_commute_business_car": True,
    }  # fmt: skip
    assert _get(facts, "business_car_private_use") == D("3939.68")
    assert _get(facts, "business_car_commuting_cut") == D("3460.32")
    assert _get(facts) == 47948
    # 2025: 200 x (20 x 0.30 + 7 x 0.38) = 1,732.
    assert _get(facts, year=2025) == 48268


@pytest.mark.parametrize(
    ("car", "expected"),
    [
        # 36,099 is cut to 36,000; ten months.
        ({"list_price": "36099", "private_months": 10}, "3600"),
        # BMF 05.11.2021, example 1: 45,000 - 25.4 x 250 = 38,650, 386 a month.
        ({"fuel": "electric", "list_price": "45000", "acquired": "2018-05-01", "battery_kwh": "25.4",
          "registration_year": 2018}, "4632"),
        # Example 2: 109,150 - 7,500 (cap) = 101,650, 1,016 a month.
        ({"fuel": "electric", "list_price": "109150", "acquired": "2018-05-01", "battery_kwh": "45",
          "registration_year": 2018}, "12192"),
        # Used car of 2012 bought in 2015: 500 per kWh; 30,000 - 5,000.
        ({"fuel": "electric", "list_price": "30000", "acquired": "2015-05-01", "battery_kwh": "10",
          "registration_year": 2012}, "3000"),
        # One quarter of 35,326 is 8,831.50, cut to 8,800.
        ({"fuel": "electric", "list_price": "35326", "acquired": "2020-03-01"}, "1056"),
        # Limits of the quarter: 60,000 until 2023, 70,000 until 06/2025, 100,000 from 07/2025; above: half.
        ({"fuel": "electric", "list_price": "60000", "acquired": "2023-12-31"}, "1800"),
        ({"fuel": "electric", "list_price": "60100", "acquired": "2023-12-31"}, "3600"),
        ({"fuel": "electric", "list_price": "70000", "acquired": "2024-01-01"}, "2100"),
        ({"fuel": "electric", "list_price": "70001", "acquired": "2025-06-30"}, "4200"),
        ({"fuel": "electric", "list_price": "100000", "acquired": "2025-07-01"}, "3000"),
        ({"fuel": "electric", "list_price": "100001", "acquired": "2025-07-01"}, "6000"),
        # Plug-in hybrids: at most 50 g or a range of 40 (2019), 60 (2022) or 80 km (2025).
        ({"fuel": "plugin", "list_price": "50000", "acquired": "2021-12-31", "co2": "60",
          "electric_range": "40"}, "3000"),
        ({"fuel": "plugin", "list_price": "50000", "acquired": "2024-12-31", "co2": "60",
          "electric_range": "60"}, "3000"),
        ({"fuel": "plugin", "list_price": "50000", "acquired": "2025-01-01", "co2": "51",
          "electric_range": "79"}, "6000"),
        ({"fuel": "plugin", "list_price": "50000", "acquired": "2025-01-01", "co2": "50",
          "electric_range": "10"}, "3000"),
        # Range missed in 2022: the battery reduction is left, 50,000 - 10 x 50 = 49,500.
        ({"fuel": "plugin", "list_price": "50000", "acquired": "2022-01-01", "co2": "51",
          "electric_range": "59", "battery_kwh": "10", "registration_year": 2022}, "5940"),
    ],
)  # fmt: skip
@pytest.mark.parametrize("year", [2025, 2026])
def test_list_price_that_counts(year: int, car: dict[str, Any], expected: str) -> None:
    assert _get(_car("20000", **car), "business_car_private_use", year=year) == D(expected)


def test_flat_rule_needs_more_than_half_business_use() -> None:
    assert "50 percent" in _refused(_car(mostly_business=False))
    assert "logbook" in _refused(_car(method="estimate"))
    # 5,000 of 10,000 km private is exactly half, not more.
    assert "contradict" in _refused(_car(total_km=10000, private_km=5000))


# --- logbook and estimated share ------------------------------------------------------------------


def _logbook(costs: str, **fields: Any) -> dict[str, Any]:
    return _car(costs, **({"method": "logbook", "total_km": 10000, "private_km": 1700} | fields))


def test_logbook_with_leased_electric_cars() -> None:
    # BMF 05.11.2021: 5,736 / 4 + 1,890 = 3,324, 17 % of it.
    quarter = _logbook("1890", fuel="electric", list_price="33000", acquired="2020-01-01", lease_costs="5736")
    assert _get(quarter, "business_car_private_use") == D("565.08")
    # Battery reduction 16 x 250 = 4,000 of 43,000: 4,788 x 39 / 43 = 4,342.60 + 1,890 = 6,232.60 x 17 %.
    # (The letter rounds the reduction to 9.3 % and gets 1,059.56.)
    battery = _logbook(
        "1890", fuel="electric", list_price="43000", acquired="2018-01-01", lease_costs="4788",
        battery_kwh="16", registration_year=2018,
    )  # fmt: skip
    assert _get(battery, "business_car_private_use") == D("1059.54")


def test_logbook_with_an_own_electric_car() -> None:
    # BMF 05.11.2021: depreciation 36,000 / 6 = 6,000, a quarter is 1,500; + 1,890 = 3,390 x 17 % = 576.30.
    # Profit 50,000 + 576.30 - 1,890 - 6,000.
    facts = _logbook("1890", fuel="electric", list_price="40000", acquired="2024-01-01", asset=1) | _asset(
        kind="vehicle", year=2024, net_price="36000", life_years=6, book_value="24000"
    )
    assert _get(facts, "business_car_private_use") == D("576.30")
    assert _get(facts) == D("42686.30")


def test_estimated_share_with_little_business_use() -> None:
    # 6,000 x 6,000 / 10,000 private and x 1,000 / 10,000 for commuting; 10 km x 0.38 x 50 days = 190.
    # 50,000 + 3,600 - 6,000 + 600 - 190.
    facts = _car(
        "6000", method="estimate", mostly_business=False, total_km=10000, private_km=6000,
        commute_months=12, commute_driven_km=1000,
    ) | {"eur_commute_km": 10, "eur_commute_days": 50, "eur_commute_business_car": True}  # fmt: skip
    assert _get(facts) == 48010


def test_comparison_of_both_methods() -> None:
    # 1 percent rule: 40,000 x 12 % = 4,800; logbook: 6,000 x 3,000 / 20,000 = 900.
    both = _car("6000", list_price="40000", total_km=20000, private_km=3000)
    assert _get(both, "business_car_other_method") == 3900
    assert _get(both | {"eur_car_1_method": "logbook"}, "business_car_other_method") == -3900
    assert _get(_car(), "business_car_other_method") == 0


def test_family_trips_with_a_business_car() -> None:
    # 30,000 x 0.002 % x 100 km x 10 trips = 600; allowance 2026: 100 x 0.38 x 10 = 380,
    # 2025: (20 x 0.30 + 80 x 0.38) x 10 = 364. 50,000 + 3,600 - 10,000 + 600 - allowance.
    facts = _car(family_trips=10) | {
        "double_household": True, "dhh_own_household": True, "dhh_months": 12, "dhh_trip_km": 100,
        "dhh_family_trips": 10, "eur_family_business_car": True,
    }  # fmt: skip
    assert _get(facts) == 43820
    assert _get(facts, year=2025) == 43836
    assert "family trips" in _refused(facts | {"eur_car_1_family_trips": 11})
    assert "first" in _refused(facts | {"dhh_first_last_trips": 1})


def test_business_car_questions_are_asked_for() -> None:
    def missing(facts: dict[str, Any]) -> tuple[str, ...]:
        return value(_case(facts), "cash_profit", "b1").missing

    assert missing({"eur_vehicle": "business", "eur_vehicle_private_use": True}) == ("src.b1.eur_cars",)
    commute = {"eur_vehicle": "business", "eur_commute_km": 10, "eur_commute_days": 100}
    assert missing(commute) == ("src.b1.eur_commute_business_car",)
    without = _car()
    del without["eur_car_1_running_costs"]
    assert missing(without) == ("src.b1.eur_car_1_running_costs",)


@pytest.mark.parametrize(
    "change",
    [
        {"eur_vehicle_costs": "9999"},
        {"eur_vehicle_private_use": False},
        {"eur_car_1_asset": 1},
        {"eur_car_1_interest": "1"},
        {"eur_cars": 0},
        {"eur_car_1_private_months": 0},
        {"eur_vehicle": "none"},
    ],
)
def test_contradicting_car_entries_are_refused(change: dict[str, Any]) -> None:
    facts = _car() | change
    if facts["eur_vehicle"] == "none":
        facts["eur_vehicle_costs"] = "0"
    _refused(facts)


def test_7g_needs_a_logbook_with_at_most_ten_percent_private_use() -> None:
    asset = _asset(
        kind="vehicle", net_price="30000", life_years=6, special="3000", prior_profit="50000"
    )  # fmt: skip
    _refused(_car(asset=1) | asset, "business_depreciation")
    _refused(_logbook("1000", private_km=1001, asset=1) | asset, "business_depreciation")
    # 30,000 / 6 + 3,000.
    assert _get(_logbook("1000", private_km=1000, asset=1) | asset, "business_depreciation") == 8000


# --- VAT on the private use -----------------------------------------------------------------------


def test_vat_after_the_flat_rule_ignores_the_electric_reduction() -> None:
    # 50,000 x 1 % x 12 x 80 % = 4,800 x 19 % = 912; private value 12,500 x 12 % = 1,500.
    # 50,000 + 1,500 + 912 - 10,000.
    facts = _car(fuel="electric", list_price="50000", acquired="2025-07-01")
    assert _get(facts, "business_car_vat", small=False) == 912
    assert _get(facts, small=False) == 42412
    assert _get(facts, "business_car_vat") == 0


def test_vat_after_the_logbook() -> None:
    # Purchase 30,000 over 60 months, 6 months of 2026: 3,000 + 3,000 costs with VAT = 6,000 x 25 % x 19 % =
    # 285. Private value: (30,000 / 6 x 6/12 + 4,000) x 25 % = 1,625.
    facts = _logbook("4000", private_km=2500, asset=1, costs_with_vat="3000") | _asset(
        kind="vehicle", month=7, net_price="30000", vat="5700", life_years=6
    )
    assert _get(facts, "business_car_vat", small=False) == 285
    assert _get(facts, "business_car_private_use", small=False) == 1625


def test_vat_without_deduction_from_the_purchase_or_with_the_cost_cap() -> None:
    # Bought from a private person: only 3,000 x 20 % x 19 % = 114, also after the 1 percent rule.
    used = _car(asset=1, costs_with_vat="3000", total_km=10000, private_km=2000) | _asset(
        kind="vehicle", net_price="12000", life_years=4
    )
    assert _get(used, "business_car_vat", small=False) == 114
    capped = _car("2000", costs_with_vat="1000", total_km=10000, private_km=2000)
    assert _get(capped, "business_car_private_use", small=False) == 2000
    assert _get(capped, "business_car_vat", small=False) == 38


# --- sale of an electric car -----------------------------------------------------------------------


def test_sale_of_a_car_written_off_with_75_percent() -> None:
    # Book value 40,000 - 30,000 = 10,000; 50,000 + 8,000 - 10,000.
    asset = _asset(
        kind="vehicle", method="electric", year=2025, month=9, net_price="40000", disposal_month=5,
        sale_price="8000",
    )  # fmt: skip
    assert _get(asset) == 48000


# --- flat expense rates ----------------------------------------------------------------------------


def _flat_rate(activity: str, revenue: str, **fields: Any) -> dict[str, Any]:
    return {
        "eur_revenue": revenue, "eur_flat_activity": activity, "eur_flat_use": True,
        "eur_flat_conditions_met": True,
    } | fields  # fmt: skip


def test_flat_rate_for_writers() -> None:
    # 30 % of 10,000 = 3,000; of 20,000 = 6,000, at most 3,600. The actual costs of 5,000 are higher.
    assert _get(_flat_rate("writer", "10000")) == 7000
    facts = _flat_rate("writer", "20000", eur_other_costs="5000", home_office_days=50)
    assert _get(facts) == 16400
    assert _get(facts, "flat_expense_advantage") == -1400
    # Actual costs chosen: 5,000 + 50 x 6.
    actual = facts | {"eur_flat_use": False}
    assert _get(actual) == 14700
    assert _get(actual, "flat_expense_advantage") == -1700


def test_cap_of_side_jobs_counts_once_per_person() -> None:
    # 25 % of 2,000 = 500; 25 % of 4,000 = 1,000, but only 400 of the 900 are left.
    facts: dict[str, Any] = {
        "tp.a.birth_date": "1990-01-01", "tp.a.church_member": False, "tp.a.health_cost_support": False,
    }  # fmt: skip
    for sid, revenue in (("b1", "2000"), ("b2", "4000")):
        own = _flat_rate("side_job", revenue) | {
            "cash_accounting": True, "eur_small_business": True, "eur_special_items": False,
        }  # fmt: skip
        facts |= {f"src.{sid}.{key}": val for key, val in own.items()}
    case = build(other_sources=(("b1", "a", "self_employed"), ("b2", "a", "self_employed")), facts=facts)
    assert euro(case, "cash_profit", "b1") == 1500
    assert euro(case, "cash_profit", "b2") == 3600


def test_flat_rate_for_childminders() -> None:
    # BMF 06.04.2023, example: 4,800 + 2,000 + 2,000 + 2,160 + 180 + 80 + free place 500 + 20 + 40 = 11,780.
    children = [(40, 12, 0), (20, 10, 0), (45, 5, 0), (18, 12, 0), (30, 0, 12), (40, 0, 4)]
    care: dict[str, Any] = {
        "eur_care_children": 6, "eur_care_free_months": 12, "eur_care_free_occupied_days": 16,
    }  # fmt: skip
    for n, (hours, months, days) in enumerate(children, start=1):
        care |= {
            f"eur_care_child_{n}_hours": hours,
            f"eur_care_child_{n}_months": months,
            f"eur_care_child_{n}_days": days,
        }
    assert _get(_flat_rate("childminder", "30000", **care)) == 18220
    assert _get(_flat_rate("childminder", "5000", **care)) == 0


def test_flat_rates_that_are_refused() -> None:
    facts = _flat_rate("writer", "10000")
    assert "VAT" in _refused(facts, small=False)
    assert "conditions" in _refused(facts | {"eur_flat_conditions_met": False})
    sold = _asset(net_price="1000", life_years=5, disposal_month=5, sale_price="100")
    assert "sale of an asset" in _refused(facts | sold)


# --- withdrawal rule ------------------------------------------------------------------------------


def _interest(revenue: str, costs: str, interest: str, **fields: Any) -> dict[str, Any]:
    return {
        "eur_revenue": revenue, "eur_other_costs": costs, "eur_interest_other": interest,
        "eur_withdrawals": "0", "eur_contributions": "0", "eur_over_withdrawals_prior": "0",
        "eur_withdrawals_prior": "0", "eur_contributions_prior": "0",
    } | fields  # fmt: skip


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        # BMF 02.11.2018, example 6: loss 50,000, withdrawals 70,000, contributions 50,000: 6 % of 20,000.
        (_interest("0", "35000", "15000", eur_withdrawals="70000", eur_contributions="50000"), "1200"),
        # Example 5: loss 100,000, earlier under-withdrawal 10,000, surplus 75,000: 6 % of 75,000.
        (_interest("0", "85000", "15000", eur_withdrawals="80000", eur_contributions="5000",
                   eur_over_withdrawals_prior="-10000"), "4500"),
        # At most the interest above 2,050.
        (_interest("0", "97500", "2500", eur_withdrawals="75000"), "450"),
        (_interest("0", "97950", "2050", eur_withdrawals="75000"), "0"),
        # Profit 80,000 covers the withdrawals of 60,000.
        (_interest("85000", "0", "5000", eur_withdrawals="60000"), "0"),
        # Meals 1,000: 700 deducted, but 1,000 count: 50,000 - 5,000 - 1,000 = 44,000. 6 % of 16,000.
        (_interest("50000", "0", "5000", eur_withdrawals="60000", eur_withdrawals_prior="100000",
                   eur_meals="1000"), "960"),
    ],
)  # fmt: skip
def test_interest_that_is_not_deductible(facts: dict[str, Any], expected: str) -> None:
    assert _get(facts, "interest_add_back") == D(expected)


def test_private_use_counts_as_a_withdrawal() -> None:
    # Car: 3,600 private. Profit 50,000 + 3,600 - 10,000 - 5,000 = 38,600; withdrawals 60,000 + 3,600:
    # over 25,000, 6 % = 1,500, added to the profit.
    facts = _interest("50000", "0", "5000", eur_withdrawals="60000") | _car()
    assert _get(facts, "interest_add_back") == 1500
    assert _get(facts) == 40100


def test_withdrawals_are_asked_for_above_2050() -> None:
    result = value(_case({"eur_interest_other": "2050.01"}), "cash_profit", "b1")
    assert result.missing == ("src.b1.eur_withdrawals",)


# --- buildings and assets from private property ----------------------------------------------------


@pytest.mark.parametrize(
    ("asset", "expected"),
    [
        # 300,000 x 3 % x 10/12.
        ({"building_class": "business_new", "net_price": "300000", "month": 3}, "7500"),
        ({"building_class": "other_2023", "net_price": "300000", "year": 2024, "book_value": "290000"},
        "9000"), ({"building_class": "other", "net_price": "300000", "year": 2020, "book_value": "264000"},
        "6000"), ({"building_class": "other_before_1925", "net_price": "300000", "year": 2020, "book_value":
        "255000"}, "7500"),
        ({"building_class": "other", "net_price": "300000", "year": 1977, "book_value": "1000"}, "1000"),
    ],
)  # fmt: skip
def test_depreciation_of_buildings(asset: dict[str, Any], expected: str) -> None:
    assert _get(_asset(kind="building", **asset), "business_depreciation") == D(expected)


def test_buildings_that_are_refused() -> None:
    old = _asset(kind="building", building_class="business_old", net_price="300000")
    assert "2001" in _refused(old, "business_depreciation")
    short = _asset(kind="building", building_class="shorter_life", net_price="300000")
    assert "shorter" in _refused(short, "business_depreciation")


def _contributed(
    value_now: str, original: str, prior: str, *, used: bool, recent: bool, **fields: Any
) -> dict[str, Any]:
    return _asset(
        net_price=value_now, from_private=True, original_cost=original, prior_depreciation=prior,
        used_for_income=used, within_three_years=recent, **fields,
    )  # fmt: skip


@pytest.mark.parametrize(("value_now", "expected"), [("1000000", 19500), ("400000", 10500), ("100000", 3000)])
def test_contributed_building_that_was_rented_before(value_now: str, expected: int) -> None:
    # BMF 27.10.2010, examples 1 to 3: 3 % of 1,000,000 - 350,000, of 350,000 and of 100,000.
    facts = _contributed(
        value_now, "700000", "350000", used=True, recent=False, kind="building", building_class="business_new"
    )
    assert _get(facts, "business_depreciation") == expected


def test_contributed_movables() -> None:
    # Bought within three years: at most 10,000 - 2,000, over 4 years. Older and never used for income: 9,000
    # / 3.
    recent = _contributed("9000", "10000", "2000", used=False, recent=True, life_years=4)
    assert _get(recent, "business_depreciation") == 2000
    older = _contributed("9000", "10000", "2000", used=False, recent=False, life_years=3)
    assert _get(older, "business_depreciation") == 3000
    _refused(older | {"eur_asset_1_method": "declining"}, "business_depreciation")


def test_fixed_rest_of_a_contributed_asset_counts_at_the_sale() -> None:
    # Value 1,000,000 minus 19,500 of 2025: all of 980,500 is deducted, also the fixed rest of 350,000.
    facts = _contributed(
        "1000000", "700000", "350000", used=True, recent=False, kind="building",
        building_class="business_new", year=2025, book_value="980500", disposal_month=6, sale_price="1100000",
    )  # fmt: skip
    assert _get(facts, "business_depreciation") == 980500


# --- § 34 -----------------------------------------------------------------------------------------


class _Rates:
    """Stands in for `Calc`: only the values that the computation reads."""

    def get(self, name: str) -> Euro:
        assert name == "progression_amount"
        return Euro(0)

    def param_number(self, key: str) -> Decimal:
        return {
            "business.reduced_rate_percent_of_average": D(56),
            "business.reduced_rate_minimum_percent": D(14),
            "extraordinary.spread_years": D(5),
        }[key]


def test_official_example_with_both_rates() -> None:
    # EStH 2025, H 34.2, example 5, with the tariff amounts printed there.
    tariff = {165300: 47602, 90300: 18024, 185300: 56002, 110300: 25128}
    tax = both_rates_tax(
        _Rates(),  # type: ignore[arg-type]
        Euro(265300),
        Euro(100000),
        Euro(75000),
        lambda amount: Euro(tariff[int(amount.betrag)]),
    )
    assert tax == Euro(70172)


def _sale(price: str, profit: str, allowance: bool) -> dict[str, Any]:
    return {
        "tp.a.birth_date": "1965-01-01", "tp.a.church_member": False, "tp.a.health_cost_support": False,
        "src.b1.profit": profit, "src.b1.disposal": True, "src.b1.disposal_date": "2026-06-30",
        "src.b1.disposal_price": price, "src.b1.disposal_assets_value": "50000",
        "src.b1.disposal_special": False, "src.b1.disposal_transition_result": "0",
        "src.b1.disposal_allowance_request": allowance, "src.b1.disposal_allowance_used_before": False,
        "src.b1.disposal_reduced_rate": True, "src.b1.disposal_reduced_rate_used_before": False,
    }  # fmt: skip


def test_five_year_rule_and_reduced_rate_in_one_year() -> None:
    # zvE 60,000 + 119,000 - 36 = 178,964; 10,000 of it five-year income, 119,000 at the reduced rate.
    # Without the 10,000: 168,964, tax 59,829, 35.4093 %, reduced 19.8292 %: 23,596, plus T(49,964) = 10,535.
    # With a fifth: 170,964, tax 60,669, 35.4864 %, reduced 19.8723 %: 23,648, plus T(51,964) = 11,244.
    # Difference 34,892 - 34,131 = 761, times five 3,805. Rate: 63,634 / 178,964 = 35.5568 %, 19.9118 %:
    # 23,695. 10,535 + 3,805 + 23,695 = 38,035.
    extra = {"src.b1.profit_extraordinary": "10000", "src.b1.profit_extraordinary_concentrated": True}
    facts = _sale("200000", "60000", True) | {"src.b1.disposal_costs": "0"} | extra
    case = build(other_sources=(("b1", "a", "business"),), facts=facts)
    assert euro(case, "taxable_income") == 178964
    assert euro(case, "tariff_tax") == 38035


def test_gain_above_five_million() -> None:
    # Gain 6,000,000: 5,000,000 at the reduced rate, 1,000,000 with the five-year rule. zvE 6,099,964.
    # 5,099,964: tax 2,275,513, 44.6182 %, 24.9861 %: 1,249,305; 99,964: 30,849.
    # 5,299,964: tax 2,365,513, 44.6326 %, 24.9942 %: 1,249,710; 299,964: 115,513.
    # (1,365,223 - 1,280,154) x 5 = 425,345. Rate 2,700,858 / 6,099,964 = 44.2766 %, 24.7948 %: 1,239,740.
    # 30,849 + 425,345 + 1,239,740 = 1,695,934.
    case = build(other_sources=(("b1", "a", "business"),), facts=_sale("6050000", "100000", False))
    assert euro(case, "tariff_tax") == 1695934


def test_both_rates_with_a_current_loss_are_refused() -> None:
    case = build(other_sources=(("b1", "a", "business"),), facts=_sale("6050000", "-100000", False))
    result = value(case, "tariff_tax")
    assert result.status == Status.UNSUPPORTED and "negative rest" in str(result.reason)


def test_mobility_premium_with_a_business_car() -> None:
    # The allowance stays deductible for trips by business car (§ 4 Abs. 5 Satz 1 Nr. 6 Satz 2 EStG), so its
    # part from kilometre 21 counts: 7 km x 200 days x 0.38 = 532.
    commute = {"eur_commute_km": 27, "eur_commute_days": 200}
    car = _car("7400", list_price="35600", commute_months=12) | commute | {"eur_commute_business_car": True}
    assert euro(_case(car), "mobility_premium_basis", "a") == 532
    # Flat expenses replace the allowance.
    flat = commute | {"eur_flat_activity": "writer", "eur_flat_use": True, "eur_commute_own_car": True}
    assert value(_case(flat), "mobility_premium_basis", "a").status == Status.UNSUPPORTED
