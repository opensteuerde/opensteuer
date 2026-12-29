"""E3g: cash accounting (§ 4 Abs. 3 EStG), assets, § 7g, disposal (§§ 16, 34) and volunteer allowances.

Expected values are computed by hand in the comments. Tariff of § 32a Abs. 1 EStG for 2026:
    17,800 to 69,878: z = (zvE - 17,799) / 10,000; tax = (173.10 z + 2,397) z + 1,034.87
    69,879 to 277,825: tax = 0.42 zvE - 11,135.63
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from builders import build, euro, salaried, value
from steuerkern.engine import Status

D = Decimal


def _eur(facts: dict[str, Any], small: bool = True) -> dict[str, Any]:
    base = {
        "src.b1.cash_accounting": True,
        "src.b1.eur_small_business": small,
        "src.b1.eur_special_items": False,
        "src.b1.eur_vehicle_private_use": False,
    }
    return base | {f"src.b1.{key}": val for key, val in facts.items()}


def _asset(n: int = 1, **fields: Any) -> dict[str, Any]:
    values = {"kind": "movable", "month": 7, "year": 2026, "method": "straight"} | fields
    return {"eur_assets": max(n, fields.get("count", n))} | {
        f"eur_asset_{n}_{key}": val for key, val in values.items() if key != "count"
    }


def _case(facts: dict[str, Any], *, year: int = 2026, kind: str = "business") -> Any:
    base = {"tp.a.birth_date": "1965-01-01", "tp.a.church_member": False, "tp.a.health_cost_support": False}
    return build(year=year, other_sources=(("b1", "a", kind),), facts=base | facts)


def _profit(facts: dict[str, Any], **kwargs: Any) -> Decimal:
    return euro(_case(facts, **kwargs), "cash_profit", "b1")


def _refused(facts: dict[str, Any], node: str = "cash_profit", **kwargs: Any) -> str:
    result = value(_case(facts, **kwargs), node, "b1")
    assert result.status == Status.UNSUPPORTED, (result.status, result.missing)
    return str(result.reason)


# --- cash accounting ------------------------------------------------------------------------------


def test_small_business_with_groups_and_limits() -> None:
    # 40,000 - goods 5,000 - meals 70 % of 1,000 = 700 - gift 45 (the gift of 60 is above 50)
    # - phone 50 % of 600 = 300 - 2,000 km x 0.30 = 600 - 100 days x 6 = 600 - other 1,000 = 31,755.
    facts = _eur(
        {
            "eur_revenue": "40000",
            "eur_goods": "5000",
            "eur_meals": "1000",
            "eur_gift_items": 2,
            "eur_gift_1_amount": "45",
            "eur_gift_2_amount": "60",
            "eur_phone_costs": "600",
            "eur_phone_business_percent": 50,
            "eur_vehicle": "private",
            "eur_vehicle_km": 2000,
            "home_office_days": 100,
            "eur_other_costs": "1000",
        }
    )
    assert _profit(facts) == D("31755")


def test_regular_vat_with_asset_bought_mid_year() -> None:
    # Receipts 50,000 + VAT 9,500 + refund 200 = 59,700. Expenses: goods 10,000 + input VAT 1,900 + VAT paid
    # 7,000 + input VAT of the asset 1,140 + depreciation 6,000 / 5 x 6/12 = 600, together 20,640.
    facts = _eur(
        {
            "eur_revenue": "50000",
            "eur_vat_collected": "9500",
            "eur_vat_refunded": "200",
            "eur_goods": "10000",
            "eur_input_vat": "1900",
            "eur_vat_paid": "7000",
        }
        | _asset(net_price="6000", vat="1140", life_years=5),
        small=False,
    )
    assert _profit(facts) == D("39060")


def test_commuting_and_business_trips() -> None:
    # 20 km x 0.38 x 220 days = 1,672; trips: 3 x 14 + 100 = 142.
    facts = _eur(
        {
            "eur_revenue": "10000",
            "eur_commute_km": 20,
            "eur_commute_days": 220,
            "eur_commute_own_car": True,
            "business_travel": True,
            "travel_days_partial": 3,
            "travel_three_month_limit_ok": True,
            "travel_accommodation": "100",
        }
    )
    assert _profit(facts) == D("8186")


def test_commuting_without_own_car_is_capped() -> None:
    # 80 km x 0.38 x 220 = 6,688, capped at 4,500.
    facts = _eur(
        {"eur_revenue": "10000", "eur_commute_km": 80, "eur_commute_days": 220, "eur_commute_own_car": False}
    )
    assert _profit(facts) == D("5500")


def test_public_transport_tickets_above_the_allowance() -> None:
    # 10 km x 0.38 x 100 = 380; the tickets of 600 cost more.
    facts = {
        "eur_revenue": "10000", "eur_commute_km": 10, "eur_commute_days": 100, "eur_commute_own_car": False,
        "eur_commute_public_costs": "600",
    }  # fmt: skip
    assert _profit(_eur(facts)) == 9400


def test_commuting_cap_across_job_and_business_is_refused() -> None:
    # Job 40 km x 0.38 x 220 = 3,344 and business 20 km x 0.38 x 200 = 1,520: 4,864 is over 4,500.
    def case(days: int) -> Any:
        own = {"eur_commute_km": 20, "eur_commute_days": days, "eur_commute_own_car": False}
        job = {"src.s1.commuting_km": 40, "src.s1.commuting_days": 220}
        facts = _eur({"eur_revenue": "10000"} | own) | job
        return salaried(40000, other_sources=(("b1", "a", "business"),), facts=facts)

    assert value(case(200), "cash_profit", "b1").status == Status.UNSUPPORTED
    # 100 days: 760, together 4,104.
    assert euro(case(100), "cash_profit", "b1") == 9240


def test_commuting_distance_without_days_is_asked_for() -> None:
    result = value(_case(_eur({"eur_commute_km": 20})), "cash_profit", "b1")
    assert result.missing == ("src.b1.eur_commute_days",)


def test_business_vehicle_and_trips_with_the_private_car() -> None:
    # 10,000 - 3,000 - 1,000 km x 0.30.
    facts = {"eur_vehicle": "business", "eur_vehicle_costs": "3000", "eur_vehicle_km": 1000}
    assert _profit(_eur(facts | {"eur_revenue": "10000"})) == 6700


def test_home_office_room_replaces_the_day_rate_in_its_months() -> None:
    # Room 6 x 105 = 630 (costs 500 are lower); 120 days, 50 of them in the room months: 70 x 6 = 420.
    facts = {
        "eur_revenue": "10000", "home_office_days": 120, "home_office_room": True,
        "home_office_room_months": 6, "home_office_room_costs": "500",
    }  # fmt: skip
    assert _profit(_eur(facts | {"home_office_days_in_room_months": 50})) == 8950
    missing = value(_case(_eur(facts)), "cash_profit", "b1").missing
    assert missing == ("src.b1.home_office_days_in_room_months",)


def test_day_rate_cap_is_shared_with_the_employment() -> None:
    # 100 business days count first (600); the employment keeps 210 - 100 = 110 of its 150 days (660).
    case = salaried(
        40000,
        other_sources=(("b1", "a", "self_employed"),),
        facts=_eur({"eur_revenue": "1000", "home_office_days": 100}) | {"src.s1.home_office_days": 150},
    )
    assert euro(case, "home_office_allowance", "a") == 660
    assert euro(case, "cash_profit", "b1") == 400


@pytest.mark.parametrize(
    "facts",
    [
        {"eur_interest_investment": "3000000"},
        {"eur_input_vat": "1"},
        {"eur_special_items": True},
        _asset(kind="vehicle", net_price="30000", life_years=6, private_share=20),
        {"travel_car_km": 100},
        {"eur_vehicle_costs": "100"},
        {"eur_vehicle_km": 100},
        {"eur_vehicle": "business", "double_household": True, "dhh_company_car": True,
         "eur_family_business_car": False},
        _asset(net_price="1000", life_years=5, sale_price="500"),
    ],
)  # fmt: skip
def test_cash_accounting_cases_that_are_not_supported(facts: dict[str, Any]) -> None:
    _refused(_eur(facts))


def test_typed_profit_and_cash_accounting_cannot_be_mixed() -> None:
    both = _eur({"eur_revenue": "1000", "profit": "500"})
    assert value(_case(both), "business_profit", "a").status == Status.UNSUPPORTED
    stray = {"src.b1.profit": "500", "src.b1.eur_revenue": "1000"}
    assert value(_case(stray), "business_profit", "a").status == Status.UNSUPPORTED
    assert euro(_case({"src.b1.profit": "500"}), "business_profit", "a") == 500


def test_trade_tax_credit_uses_the_determined_profit() -> None:
    # Only commercial income: 4 x 1,000 = 4,000, below the trade tax of 4,500 and below the tariff tax.
    facts = _eur({"eur_revenue": "50000"}) | {
        "src.b1.trade_tax_base_amount": "1000",
        "src.b1.trade_tax_payable": "4500",
    }
    assert euro(_case(facts), "trade_tax_reduction") == 4000


# --- assets ---------------------------------------------------------------------------------------


def _declining(net: str, life: int, **fields: Any) -> dict[str, Any]:
    return {"method": "declining", "net_price": net, "life_years": life} | fields


def _straight(net: str, life: int, **fields: Any) -> dict[str, Any]:
    return {"net_price": net, "life_years": life} | fields


def _electric(**fields: Any) -> dict[str, Any]:
    return {"method": "electric", "kind": "vehicle", "net_price": "40000"} | fields


@pytest.mark.parametrize(
    ("year", "asset", "expected"),
    [
        # 07/2025 to 12/2027: at most 3 x straight line and 30 %. 12,000 x 30 % x 6/12.
        (2026, _declining("12000", 10), "1800"),
        # Life 20: 3 x 5 % = 15 %; 20,000 x 15 % x 10/12.
        (2026, _declining("20000", 20, month=3), "2500"),
        # 2025, bought in August: 10,000 x 30 % x 5/12.
        (2025, _declining("10000", 5, month=8, year=2025), "1250"),
        # 2025, bought in May: only straight line, 10,000 / 5 x 8/12.
        (2025, _straight("10000", 5, month=5, year=2025), "1333.33"),
        # 04-12/2024: 2 x 10 % = 20 % of the book value 10,800.
        (2025, _declining("12000", 10, year=2024, book_value="10800"), "2160"),
        # 2020-2022: 2.5 x 12.5 % = 31.25 %, at most 25 %.
        (2025, _declining("12000", 8, year=2022, book_value="5000"), "1250"),
        # Electric car: 75 % in the year of purchase, 10 % in the next.
        (2026, _electric(month=6), "30000"),
        (2026, _electric(month=9, year=2025), "4000"),
        # Low value asset of 800 EUR net, small business: the VAT is part of the cost.
        (2026, {"method": "immediate", "net_price": "800", "vat": "152"}, "952"),
        (2026, {"method": "digital", "net_price": "2000"}, "2000"),
        # Collective item of 2024: one fifth of 600.
        (2026, {"method": "pool", "net_price": "600", "year": 2024}, "120"),
        # § 7a Abs. 9: bought 07/2020, life 10 years, 66 months used, 54 left: 3,600 x 12/54.
        (2026, _straight("12000", 10, year=2020, book_value="3600", special_prior="2400"), "800"),
    ],
)
def test_depreciation_windows(year: int, asset: dict[str, Any], expected: str) -> None:
    case = _case(_eur(_asset(**asset)), year=year)
    assert euro(case, "business_depreciation", "b1") == D(expected)


@pytest.mark.parametrize(
    "asset",
    [
        _declining("10000", 5, year=2025, month=6, book_value="9000"),
        _declining("10000", 5, year=2024, month=2, book_value="9000"),
        _electric(month=6, year=2025),
        {"method": "immediate", "net_price": "800.01"},
        {"method": "pool", "net_price": "1000.01"},
    ],
)
def test_depreciation_outside_the_windows_is_refused(asset: dict[str, Any]) -> None:
    _refused(_eur(_asset(**asset)), "business_depreciation")


def test_partly_private_asset_with_regular_vat() -> None:
    # Depreciation 1,000 / 5 x 6/12 = 100, business share 80 %: 80. The deductible VAT of 190 counts in full.
    facts = {"eur_revenue": "10000"} | _asset(net_price="1000", vat="190", life_years=5, private_share=20)
    assert _profit(_eur(facts, small=False)) == 9730


@pytest.mark.parametrize(
    "asset",
    [
        # Reduction 1,011.50 of 2,023 gross: 850 net if the VAT shrinks with it, above 800.
        {"method": "immediate", "net_price": "1700", "vat": "323", "iab_addition": "1011.50",
         "iab_reduction": "1011.50"},
        # Left in the year of purchase: never part of the collective item.
        {"method": "pool", "net_price": "600", "disposal_month": 9, "sale_price": "500"},
        # Sold in the year after the purchase: the earlier special depreciation has to be reversed.
        {"net_price": "10000", "life_years": 5, "year": 2025, "book_value": "5000", "special_prior": "4000",
         "disposal_month": 3, "sale_price": "4000"},
        {"net_price": "10000", "life_years": 5, "year": 2025, "book_value": "10001"},
        # More than 10 percent private use in the first two years: no § 7g.
        {"net_price": "10000", "life_years": 5, "private_share": 11, "special": "100", "prior_profit": "0"},
        {"kind": "intangible", "method": "switched", "net_price": "900", "life_years": 5, "year": 2024,
         "book_value": "500"},
    ],
)  # fmt: skip
def test_assets_that_would_give_a_wrong_number_are_refused(asset: dict[str, Any]) -> None:
    _refused(_eur(_asset(**asset)), "business_depreciation")


def test_collective_item_takes_the_whole_price_range() -> None:
    pool = _asset(1, method="pool", net_price="600", count=2)
    # 600 / 5 = 120 plus 250 written off at once (not above the lower limit).
    small = _case(_eur(pool | _asset(2, method="immediate", net_price="250")))
    assert euro(small, "business_depreciation", "b1") == 370
    _refused(_eur(pool | _asset(2, net_price="900", life_years=5)), "business_depreciation")


def test_pool_and_immediate_write_off_in_one_year_are_refused() -> None:
    facts = _asset(1, method="pool", net_price="600", count=2) | _asset(
        2, method="immediate", net_price="500"
    )
    assert "Satz 5" in _refused(_eur(facts), "business_depreciation")


def test_sale_of_an_asset_with_remaining_value() -> None:
    # Sold in July: 6 months of 1,000 a year = 500, the rest of 4,000 is 3,500. Receipts 3,000 + 570.
    # 10,000 + 3,570 - 4,000 = 9,570.
    facts = _eur(
        {"eur_revenue": "10000"}
        | _asset(
            net_price="6000", life_years=6, year=2024, month=1, book_value="4000",
            disposal_month=7, sale_price="3000", sale_vat="570",
        ),
        small=False,
    )  # fmt: skip
    assert _profit(facts) == D("9570")


def test_non_depreciable_asset_counts_when_sold() -> None:
    facts = _asset(kind="non_depreciable", net_price="5000", year=2020, book_value="5000",
                   disposal_month=3, sale_price="8000")  # fmt: skip
    assert _profit(_eur(facts)) == D("3000")


# --- § 7g -----------------------------------------------------------------------------------------


def _deduction(amount: str, revenue: str = "100000", open_prior: str = "0") -> dict[str, Any]:
    return _eur(
        {
            "eur_revenue": revenue,
            "eur_iab_deduction": amount,
            "eur_iab_planned_costs": "20000",
            "eur_iab_conditions_met": True,
            "eur_iab_open_prior": open_prior,
        }
    )


def test_investment_deduction_and_its_limits() -> None:
    assert _profit(_deduction("10000")) == 90000
    assert "50 percent" in _refused(_deduction("10000.01"))
    assert "200,000" in _refused(_deduction("10000", revenue="200000.01"))
    assert _profit(_deduction("10000", revenue="200000")) == 190000
    assert "200,000" in _refused(_deduction("10000", open_prior="195000"))


def test_additions_of_the_year_free_the_total_limit() -> None:
    # Open 195,000 - addition 10,000 + new 10,000 = 195,000. Depreciation 20,000 / 5 x 6/12 = 2,000.
    # 100,000 - 2,000 + 10,000 - 10,000 = 98,000.
    asset = _asset(net_price="20000", life_years=5, iab_addition="10000")
    assert _profit(
        _deduction("10000", open_prior="195000") | {f"src.b1.{k}": v for k, v in asset.items()}
    ) == (98000)


def test_profit_limit_counts_expenses_that_are_not_deductible() -> None:
    facts = _deduction("10000", revenue="199000") | {"src.b1.partial_income_nondeductible": "1000.01"}
    assert "200,000" in _refused(facts)


def test_addition_reduction_and_special_depreciation_in_the_year_of_purchase() -> None:
    # Addition 10,000, cost reduced by 10,000 to 10,000; straight line 10,000 / 5 x 9/12 = 1,500; special 40 %
    # = 4,000. 100,000 + 10,000 - 10,000 - 1,500 - 4,000 = 94,500.
    asset = _asset(
        month=4, net_price="20000", life_years=5, iab_addition="10000", iab_reduction="10000",
        special="4000", prior_profit="100000",
    )  # fmt: skip
    facts = {"eur_revenue": "100000", "eur_iab_open_prior": "10000"} | asset
    assert _profit(_eur(facts)) == D("94500")
    _refused(_eur(facts | {"eur_asset_1_special": "4000.01"}))
    _refused(_eur(facts | {"eur_asset_1_prior_profit": "200000.01"}))
    _refused(_eur(facts | {"eur_iab_open_prior": "9999"}))


def test_expiring_deductions_are_only_a_hint() -> None:
    case = _case(_eur({"eur_revenue": "1000", "eur_iab_expiring": "5000"}))
    assert euro(case, "investment_deduction_reversal_hint", "b1") == 5000
    assert euro(case, "cash_profit", "b1") == 1000


# --- disposal -------------------------------------------------------------------------------------


def _sale(price: str, *, profit: str = "0", allowance: bool = True, reduced: bool = False,
          day: str = "2026-06-30") -> dict[str, Any]:  # fmt: skip
    # Costs 10,000 and business assets 40,000: gain = price - 50,000.
    return {
        "src.b1.profit": profit,
        "src.b1.disposal": True,
        "src.b1.disposal_date": day,
        "src.b1.disposal_price": price,
        "src.b1.disposal_costs": "10000",
        "src.b1.disposal_assets_value": "40000",
        "src.b1.disposal_special": False,
        "src.b1.disposal_transition_result": "0",
        "src.b1.disposal_allowance_request": allowance,
        "src.b1.disposal_allowance_used_before": False,
        "src.b1.disposal_reduced_rate": reduced,
        "src.b1.disposal_reduced_rate_used_before": False,
    }


@pytest.mark.parametrize(
    ("price", "taxable"),
    [
        ("80000", "0"),  # gain 30,000, below the allowance
        ("200000", "119000"),  # gain 150,000, allowance 45,000 - 14,000
        ("231000", "181000"),  # gain 181,000, allowance used up
        ("45000", "-5000"),  # a loss gets no allowance
    ],
)
def test_allowance_and_taper(price: str, taxable: str) -> None:
    assert euro(_case(_sale(price)), "disposal_income", "a") == D(taxable)


def test_age_is_completed_the_day_before_the_birthday() -> None:
    born = {"tp.a.birth_date": "1971-03-10"}
    assert euro(_case(_sale("200000", day="2026-03-09") | born), "disposal_income", "a") == 119000
    early = _case(_sale("200000", day="2026-03-08") | born)
    assert value(early, "disposal_income", "a").status == Status.UNSUPPORTED


def test_five_year_rule_for_the_disposal_gain() -> None:
    # zvE 30,000 + 119,000 - 36 = 148,964; remaining 29,964: tax 4,206; with a fifth (53,764): 11,894.
    # 4,206 + 5 x (11,894 - 4,206) = 42,646.
    case = _case(_sale("200000", profit="30000"))
    assert euro(case, "taxable_income") == 148964
    assert euro(case, "tariff_tax") == 42646


def test_reduced_rate_for_the_disposal_gain() -> None:
    # Average rate of 148,964: tax 51,429, cut to 34.5244 %; 56 % of it cut to 19.3336 %.
    # 119,000 x 19.3336 % = 23,006.98 -> 23,006; plus the tax on the remaining 29,964 (4,206) = 27,212.
    case = _case(_sale("200000", profit="30000", reduced=True), kind="self_employed")
    assert euro(case, "tariff_tax") == 27212
    assert euro(case, "assessed_income_tax") == 27212


def test_reduced_rate_is_at_least_14_percent() -> None:
    # zvE 59,964 is all gain; 56 % of the average rate is 13.28 %, so 14 %: 8,394.96 -> 8,394.
    case = _case(_sale("110000", allowance=False, reduced=True))
    assert euro(case, "tariff_tax") == 8394


def test_current_profit_ends_with_the_sale_of_the_business() -> None:
    # Sold on 30 June: 6 of 12 months of 1,000 = 500 plus the full fifth of the collective item, 120.
    # 10,000 - 620 + transition 1,500 = 10,880. Sold on 29 June: 5 full months, 416.67, so 10,963.33.
    assets = _asset(1, net_price="6000", life_years=6, year=2024, month=1, book_value="4000", count=2)
    assets |= _asset(2, method="pool", net_price="600", year=2024)
    facts = _eur({"eur_revenue": "10000"} | assets)
    for day, expected in (("2026-06-30", "10880"), ("2026-06-29", "10963.33")):
        sale = _sale("50000", allowance=False, day=day) | {"src.b1.disposal_transition_result": "1500"}
        del sale["src.b1.profit"]
        assert euro(_case(facts | sale), "business_profit", "a") == D(expected)
    del sale["src.b1.disposal_transition_result"]
    missing = value(_case(facts | sale), "business_profit", "a").missing
    assert missing == ("src.b1.disposal_transition_result",)


def test_no_investment_deduction_in_the_year_of_the_sale() -> None:
    sale = _sale("50000", allowance=False)
    del sale["src.b1.profit"]
    assert "sale or closure" in _refused(_deduction("10000") | sale)


def test_trade_tax_credit_leaves_the_disposal_gain_out() -> None:
    # 4 x 3,000 = 12,000; limit 42,646 x 30,000 / (30,000 + 119,000) = 8,586.44.
    trade = {"src.b1.trade_tax_base_amount": "3000", "src.b1.trade_tax_payable": "12000"}
    case = _case(_sale("200000", profit="30000") | trade)
    assert euro(case, "trade_tax_reduction") == D("8586.44")


def test_trade_tax_credit_with_a_disposal_loss() -> None:
    # The loss of 5,000 only counts in the denominator, 30,000 / 25,000 is cut to 1 (BMF 03.11.2016, Rn. 16).
    # zvE 24,964: tax 2,841, above 4 x 300 = 1,200.
    trade = {"src.b1.trade_tax_base_amount": "300", "src.b1.trade_tax_payable": "1200"}
    case = _case(_sale("45000", profit="30000") | trade)
    assert euro(case, "trade_tax_reduction") == 1200


def test_reduced_rate_only_once() -> None:
    used = _sale("200000", reduced=True) | {"src.b1.disposal_reduced_rate_used_before": True}
    assert value(_case(used), "tariff_tax").status == Status.UNSUPPORTED


# --- volunteer allowances -------------------------------------------------------------------------


def _volunteer(year: int = 2026, met: bool = True, intent: bool = True, **amounts: str) -> Decimal:
    facts: dict[str, Any] = {
        "tp.a.volunteer_instructor_paid_tax_free": "0",
        "tp.a.volunteer_honorary_paid_tax_free": "0",
        "tp.a.volunteer_conditions_met": met,
        "tp.a.volunteer_as_employee": False,
        "tp.a.volunteer_profit_intent": intent,
    }
    facts |= {f"tp.a.volunteer_{key}": val for key, val in amounts.items()}
    return euro(build(year=year, facts=facts), "volunteer_income", "a")


def test_volunteer_allowances_differ_by_year() -> None:
    # 2026: 5,000 - 3,300 and 1,000 - 960. 2025: 5,000 - 3,000 and 1,000 - 840.
    amounts = {"instructor_income": "5000", "honorary_income": "1000"}
    assert _volunteer(2026, **amounts) == 1740
    assert _volunteer(2025, **amounts) == 2160


def test_volunteer_allowances_with_expenses() -> None:
    # Above the limit only expenses over 3,300 count: 1,700 - 700. Below it the excess of expenses is a loss.
    assert _volunteer(instructor_income="5000", instructor_expenses="4000") == 1000
    assert _volunteer(instructor_income="2000", instructor_expenses="4500") == -2500
    assert _volunteer(instructor_income="2000", guardian_income="2000") == 700
    assert _volunteer(met=False, instructor_income="5000") == 5000


def test_volunteer_loss_without_profit_intent_does_not_count() -> None:
    # The honorary work keeps its 1,000 - 960 = 40; the loss of 2,500 as instructor is dropped.
    amounts = {"instructor_income": "2000", "instructor_expenses": "4500", "honorary_income": "1000"}
    assert _volunteer(intent=False, **amounts) == 40


def test_allowance_already_used_by_an_employer_is_not_granted_twice() -> None:
    # 3,300 - 1,000 = 2,300 are left: 5,000 - 2,300.
    assert _volunteer(instructor_income="5000", instructor_paid_tax_free="1000") == 2700


def test_volunteer_pay_from_an_employer_is_refused() -> None:
    alone = build(facts={"tp.a.volunteer_as_employee": True})
    assert value(alone, "volunteer_income", "a").status == Status.UNSUPPORTED
    facts = {"tp.a.volunteer_instructor_income": "100", "tp.a.volunteer_as_employee": True}
    assert value(build(facts=facts), "volunteer_income", "a").status == Status.UNSUPPORTED


def _foreign_wages(income: str, costs: str) -> dict[str, Any]:
    values = {
        "state": "Italien", "type": "wages", "method": "exempt", "income": income, "costs": costs,
        "proof": True, "untaxed_reasons": "none",
    }  # fmt: skip
    return {"tp.a.abroad_items": 1, "tp.a.abroad_rare_cases": "none"} | {
        f"tp.a.abroad_1_{key}": val for key, val in values.items()
    }


def test_reduced_rate_with_foreign_income_under_the_progression_clause() -> None:
    # Foreign wages 20,000 - 1,230 = 18,770. Average rate of 148,964 + 18,770 = 167,734: tax 59,312, cut to
    # 35.3607 %; 56 % of it cut to 19.8019 %; x 119,000 = 23,564.26 -> 23,564.
    # Rest 29,964 at the rate of 48,734: 10,106 / 48,734 = 20.7370 %: 6,213.63 -> 6,213. Sum 29,777.
    case = _case(_sale("200000", profit="30000", reduced=True) | _foreign_wages("20000", "0"))
    assert euro(case, "tariff_tax") == 29777


def test_reduced_rate_with_negative_foreign_income() -> None:
    # The gain of 59,964 and foreign wages of -70,000: no average rate, so 14 percent: 8,394.96 -> 8,394.
    case = _case(_sale("110000", allowance=False, reduced=True) | _foreign_wages("0", "70000"))
    assert euro(case, "progression_amount") == -70000
    assert euro(case, "tariff_tax") == 8394


def test_five_year_rule_with_negative_rest_and_negative_foreign_income_is_refused() -> None:
    # Gain 60,000 and a loss of 10,000: the rest without the gain is negative.
    facts = _sale("110000", profit="-10000", allowance=False)
    assert value(_case(facts), "tariff_tax").status == Status.COMPLETE
    refused = value(_case(facts | _foreign_wages("0", "5000")), "tariff_tax")
    assert refused.status == Status.UNSUPPORTED
