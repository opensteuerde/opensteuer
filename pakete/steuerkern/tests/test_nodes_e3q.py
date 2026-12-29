"""E3q: partnerships and other separate findings, § 17, credits, VAT on rent, refused foreign cases.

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


def _entry(n: int = 1, **fields: Any) -> dict[str, Any]:
    values = {"type": "partnership", "kind": "business", "more": False} | fields
    return {"tp.a.participations": n} | {f"tp.a.participation_{n}_{key}": val for key, val in values.items()}


def _sale(n: int = 1, **fields: Any) -> dict[str, Any]:
    values = {"event": "sale", "holding_percent": "10", "sold_percent": "10"} | fields
    return {"tp.a.share_sales": n} | {f"tp.a.share_sale_{n}_{key}": val for key, val in values.items()}


def _person(facts: dict[str, Any], **kwargs: Any) -> Any:
    base = {"tp.a.birth_date": "1965-01-01", "tp.a.church_member": False, "tp.a.health_cost_support": False}
    return build(facts=base | facts, **kwargs)


def _refused(assessment: Any, node: str, entity: str | None = "a") -> str:
    result = value(assessment, node, entity)
    assert result.status == Status.UNSUPPORTED, (result.status, result.missing)
    return str(result.reason)


# --- partnerships ---------------------------------------------------------------------------------


@pytest.mark.parametrize(("year", "tax"), [(2025, "13592"), (2026, "13406")])
def test_employee_with_a_limited_partners_share(year: int, tax: str) -> None:
    # Wage 51,230 - 1,230 = 50,000. Profit share 12,000 - special expenses 1,000 = 11,000 business income.
    # Taxable income 61,000 - 36 = 60,964.
    # 2026: z = 4.3165; (173.10 z + 2,397) z = 13,571.88; + 1,034.87 = 14,606.75 -> 14,606.
    # 2025: z = 4.3521; (176.64 z + 2,397) z = 13,777.68; + 1,015.13 = 14,792.81 -> 14,792.
    # § 35: 4 x 300 = 1,200, less than the trade tax 1,300 and than 11,000 / 61,000 of the tariff.
    facts = _entry(share="12000", special_result="-1000", trade_tax_base="300", trade_tax_payable="1300")
    case = salaried("51230", facts=facts, year=year)
    assert euro(case, "business_profit", "a") == D("11000")
    assert euro(case, "taxable_income") == D("60964")
    assert euro(case, "trade_tax_reduction") == D("1200")
    assert euro(case, "assessed_income_tax") == D(tax)


@pytest.mark.parametrize(("year", "tax"), [(2025, "20152"), (2026, "19929")])
def test_joint_practice_with_special_expenses(year: int, tax: str) -> None:
    # 80,000 - special business expenses 6,000 = 74,000 self-employed income, no trade tax.
    # 74,000 - 36 = 73,964. 2026: 31,064.88 - 11,135.63 = 19,929.25; 2025: 31,064.88 - 10,911.92 = 20,152.96.
    case = _person(_entry(kind="self_employed", share="80000", special_result="-6000"), year=year)
    assert euro(case, "business_profit", "a") == D("74000")
    assert euro(case, "trade_tax_reduction") == D("0")
    assert euro(case, "assessed_income_tax") == D(tax)


def test_trade_tax_of_several_partnerships() -> None:
    # First 4 x 100 = 400 (payable 1,000) + maximum of lower partnerships 250; second min(4 x 200; 500) = 500.
    # Together 1,150; all income is commercial, so the limit is the whole tariff.
    facts = _entry(
        share="50000",
        trade_tax_base="100",
        trade_tax_payable="1000",
        more=True,
        rare_cases="none",
        trade_tax_indirect="250",
    ) | _entry(2, share="20000", trade_tax_base="200", trade_tax_payable="500")
    assert euro(_person(facts), "trade_tax_reduction") == D("1150")


def test_trade_tax_amounts_are_needed_for_a_profit_only() -> None:
    result = value(_person(_entry(share="5000")), "trade_tax_reduction")
    assert result.status == Status.INCOMPLETE
    assert euro(_person(_entry(share="-5000")), "trade_tax_reduction") == D("0")


def test_partial_income_in_the_share() -> None:
    # 40 % of 5,000 = 2,000 are tax free: 10,000 - 2,000 = 8,000, or 10,000 if they are taken out already.
    more = {"more": True, "rare_cases": "none", "partial_income": "5000"}
    whole = _entry(share="10000", kind="self_employed", partial_income_included=True, **more)
    taxable = _entry(share="10000", kind="self_employed", partial_income_included=False, **more)
    assert euro(_person(whole), "business_profit", "a") == D("8000")
    assert euro(_person(taxable), "business_profit", "a") == D("10000")
    for facts in (whole, taxable):
        assert euro(_person(facts), "partial_income_adjustment") == D("2000")


def test_losses_of_a_limited_partner() -> None:
    # -30,000 + 20,000 not deductible = -10,000; 30,000 - 12,000 of earlier years = 18,000.
    more = {"more": True, "rare_cases": "none"}
    facts = _entry(share="-30000", loss_not_deductible="20000", **more)
    assert euro(_person(facts), "business_profit", "a") == D("-10000")
    facts = _entry(share="30000", loss_offset="12000", trade_tax_base="0", trade_tax_payable="0", **more)
    assert euro(_person(facts), "business_profit", "a") == D("18000")
    facts = _entry(share="10000", loss_not_deductible="1", **more)
    assert "§ 15a" in _refused(_person(facts), "business_profit")


def test_sale_of_a_share_with_the_allowance() -> None:
    # Gain 60,000 - allowance 45,000 = 15,000 with the five-year rule; current profit 1,000.
    facts = _entry(
        share="1000",
        more=True,
        rare_cases="none",
        extraordinary="0",
        disposal=True,
        disposal_date="2026-06-30",
        disposal_partial_income=False,
        disposal_gain="60000",
        disposal_allowance_request=True,
        disposal_allowance_used_before=False,
        trade_tax_base="0",
        trade_tax_payable="0",
    )
    case = _person(facts)
    assert euro(case, "business_profit", "a") == D("16000")
    assert euro(case, "disposal_five_year_income", "a") == D("15000")
    second = {
        f"src.b1.{key}": val
        for key, val in {
            "profit": "0",
            "cash_accounting": False,
            "disposal": True,
            "disposal_special": False,
            "disposal_date": "2026-03-31",
            "disposal_price": "5000",
            "disposal_assets_value": "0",
            "disposal_transition_result": "0",
            "disposal_allowance_request": True,
            "disposal_allowance_used_before": False,
        }.items()
    }
    twice = _person(facts | second, other_sources=(("b1", "a", "business"),))
    assert "one disposal" in _refused(twice, "disposal_income")


def test_reduced_rate_for_the_sale_of_a_share() -> None:
    facts = _entry(
        kind="self_employed",
        share="0",
        more=True,
        rare_cases="none",
        disposal=True,
        disposal_date="2026-06-30",
        disposal_partial_income=False,
        disposal_gain="100000",
        disposal_reduced_rate=True,
        disposal_reduced_rate_used_before=False,
    )
    assert euro(_person(facts), "reduced_rate_income") == D("100000")
    assert "both parts" in _refused(
        _person(facts | {"tp.a.participation_1_disposal_partial_income": True}), "business_profit"
    )


def test_extraordinary_part_and_refused_cases() -> None:
    more = {"share": "9000", "kind": "self_employed", "more": True}
    facts = _entry(rare_cases="none", extraordinary="4000", extraordinary_concentrated=True, **more)
    assert euro(_person(facts), "extraordinary_income_own", "a") == D("4000")
    assert "§ 15b" in _refused(_person(_entry(rare_cases="tax_deferral,futures", **more)), "business_profit")


def test_farm_share_gets_the_farm_allowance() -> None:
    assert euro(_person(_entry(kind="agriculture", share="10000")), "farm_allowance") == D("900")


def test_carried_interest_is_self_employed_income() -> None:
    case = _person(
        {
            "tp.a.participations": 1,
            "tp.a.participation_1_type": "carried_interest",
            "tp.a.participation_1_share": "6000",
        }
    )
    assert euro(case, "business_profit", "a") == D("6000")
    assert euro(case, "partial_income_adjustment") == D("0")


# --- sale of shares (§ 17) ------------------------------------------------------------------------


@pytest.mark.parametrize("year", [2025, 2026])
@pytest.mark.parametrize(
    ("price", "costs", "taxable"),
    [
        # Gain 5,000, 60 % = 3,000, below 10 % of 36,100 = 3,610: allowance 10 % of 9,060 = 906.
        ("30000", "0", "2094"),
        # Gain 7,000, 60 % = 4,200, 590 above the limit: allowance 906 - 590 = 316.
        ("32000", "0", "3884"),
        # Gain 60,000 - 1,000 - 25,000 = 34,000, 60 % = 20,400: no allowance left.
        ("60000", "1000", "20400"),
        # Gain 1,000, 60 % = 600: the allowance ends at the gain.
        ("26000", "0", "0"),
    ],
)
def test_sale_of_ten_percent(year: int, price: str, costs: str, taxable: str) -> None:
    case = _person(_sale(price=price, costs=costs, acquisition_cost="25000"), year=year)
    assert euro(case, "business_profit", "a") == D(taxable)


@pytest.mark.parametrize("year", [2025, 2026])
def test_loss_from_a_company(year: int) -> None:
    # 10,000 - 45,000 - 500 - later costs 4,500 = -40,000, 60 % = -24,000 offsets the wages:
    # 50,000 - 24,000 - 36 = 25,964.
    facts = _sale(
        event="liquidation", price="10000", acquisition_cost="45000", extra_costs="500", later_costs="4500"
    )
    held = facts | {"tp.a.share_sale_1_loss_shares": "held"}
    case = salaried("51230", facts=held, year=year)
    assert euro(case, "share_sale_income", "a") == D("-24000")
    assert euro(case, "taxable_income") == D("25964")
    assert euro(case, "partial_income_adjustment") == D("-16000")
    assert value(salaried("51230", facts=facts, year=year), "taxable_income").status == Status.INCOMPLETE


def test_losses_that_do_not_count() -> None:
    facts = _sale(price="0", acquisition_cost="1000")
    key = "tp.a.share_sale_1_loss_"
    for given in (
        {f"{key}shares": "bought_below"},
        {f"{key}shares": "gifted", f"{key}predecessor": False},
        {"tp.a.share_sale_1_event": "repayment"},
    ):
        assert euro(_person(facts | given), "share_sale_income", "a") == D("0")
        assert euro(_person(facts | given), "partial_income_adjustment") == D("0")
    predecessor = {f"{key}shares": "gifted", f"{key}predecessor": True}
    assert euro(_person(facts | predecessor), "share_sale_income", "a") == D("-600")
    assert "blocks" in _refused(_person(facts | {f"{key}shares": "mixed"}), "share_sale_income")


@pytest.mark.parametrize(
    ("fields", "reason"),
    [
        ({"event": "other"}, "valuation"),
        ({"holding_percent": "0.9", "sold_percent": "0.9"}, "capital income"),
        ({"holding_percent": "10", "sold_percent": "11"}, "more sold"),
        ({"holding_percent": "101"}, "at most 100"),
    ],
)
def test_refused_sales(fields: dict[str, str], reason: str) -> None:
    facts = _sale(**({"price": "10", "acquisition_cost": "0"} | fields))
    assert reason in _refused(_person(facts), "share_sale_income")


def test_sale_of_shares_only_widens_the_limit_of_the_trade_tax_reduction() -> None:
    # Share 20,000 with 4 x 2,000 = 8,000 (payable 9,000); sale: gain 30,000, 60 % = 18,000, no allowance.
    # 38,000 - 36 = 37,964: z = 2.0165; (173.10 z + 2,397) z = 5,537.42; + 1,034.87 = 6,572.29 -> 6,572.
    # Limit 6,572 x 20,000 / 38,000 = 3,458.947 -> 3,458.94.
    facts = _entry(share="20000", trade_tax_base="2000", trade_tax_payable="9000") | _sale(
        price="55000", acquisition_cost="25000"
    )
    assert euro(_person(facts), "trade_tax_reduction") == D("3458.94")


# --- credits, moves, rent -------------------------------------------------------------------------


def test_credits_of_businesses_and_notices() -> None:
    # 500 + 3,000 from the notice, 200 + 50 of the own business.
    facts = _entry(
        kind="self_employed",
        share="1000",
        more=True,
        rare_cases="none",
        construction_tax="500",
        research_allowance="3000",
    )
    own = {"src.b1.profit_construction_tax": "200", "src.b1.profit_research_allowance": "50"}
    case = _person(facts | own, other_sources=(("b1", "a", "business"),))
    assert euro(case, "withheld_income_tax") == D("3750")


def test_tax_withheld_while_living_abroad() -> None:
    case = _person({"tp.a.abroad_tax_withheld": "1500", "tp.a.abroad_solidarity_withheld": "82.50"})
    assert euro(case, "withheld_income_tax") == D("1500")
    assert euro(case, "withheld_solidarity") == D("82.50")


def test_exit_tax_and_special_foreign_cases_are_refused() -> None:
    moved = {"part_year_residence": True, "capital_income_while_abroad": False, "exit_tax_shares": True}
    case = salaried(
        50000, facts={f"tp.a.{key}": val for key, val in moved.items()} | {"tp.a.church_member": False}
    )
    assert "§ 6 AStG" in _refused(case, "assessed_income_tax", None)
    case = salaried(50000, facts={"tp.a.abroad_rare_cases": "public_pay"})
    assert "§ 34c Abs. 5" in _refused(case, "assessed_income_tax", None)


def test_rent_with_vat_and_garages() -> None:
    # Receipts 12,000 + garage 600 + VAT 2,394 + refund 100 = 15,094.
    # Half the house is let: interest 4,000 / 2 = 2,000; VAT paid 1,900 and VAT in the costs 300 in full.
    facts = {
        "rental_property_type": "building",
        "rental_abroad": False,
        "rental_rent": "12000",
        "rental_garages": "600",
        "rental_vat": True,
        "rental_vat_collected": "2394",
        "rental_vat_refunded": "100",
        "rental_vat_paid": "1900",
        "rental_vat_input": "300",
        "rental_loan_interest": "4000",
        "rental_area_total": "200",
        "rental_area_rented": "100",
        "rental_cost_total": "0",
        "rental_land_cost": "0",
        "rental_useful_life_years": 50,
        "rental_depreciation_before": "0",
        "rental_completion_date": "2000-01-01",
        "rental_acquired_date": "2000-01-01",
    }
    case = _person(
        {f"src.r1.{key}": val for key, val in facts.items()}, other_sources=(("r1", "a", "rental"),)
    )
    assert euro(case, "rental_receipts", "r1") == D("15094")
    assert euro(case, "rental_deductible_costs", "r1") == D("4200")
    without = {f"src.r1.{key}": val for key, val in (facts | {"rental_vat": False}).items()}
    assert euro(_person(without, other_sources=(("r1", "a", "rental"),)), "rental_receipts", "r1") == D(
        "12600"
    )
