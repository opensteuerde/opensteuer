"""Synthetic families for tax year 2023, end to end through `calculate`, and rules that differ in 2023.

All persons are invented. The tax is computed by hand from § 32a Abs. 1 EStG for 2023 (X = taxable income,
result cut to full euros): with y = (X - 10,908) / 10,000 up to 15,999: (979.18 y + 1,400) y;
with z = (X - 15,999) / 10,000 up to 62,809: (192.59 z + 2,397) z + 966.53. No case reaches the
solidarity surcharge (tax up to 17,543, jointly 35,086).
"""

from __future__ import annotations

import pytest
from builders import build, child_facts, couple, euro, link_fact, salaried, single, value
from steuerkern import calculate
from steuerkern.engine import Status
from steuerkern.geld import Euro
from steuerkern.model import Assessment

PLAIN = {"tp.a.church_member": False, "src.s1.tax_class": "1", "src.s1.wage_tax": "0"}


def test_employee_with_a_commute_over_20_km() -> None:
    # 32 km on 220 days: 20 km x 0.30 + 12 km x 0.38 = 10.56 a day = 2,323.20 (more than 1,230).
    # Income 54,000 - 2,323.20 = 51,676.80. Pension 5,022 (in full from 2023 on), health 4,617 - 184 = 4,433,
    # care 1,296 = 10,751. Taxable 51,676.80 - 36 - 10,751 = 40,889.80 -> 40,889.
    # z = 2.4890: (192.59 z + 2,397) z = 2,876.35651 x 2.4890 = 7,159.25; + 966.53 = 8,125.78 -> 8,125.
    result = calculate(
        salaried(
            54000,
            year=2023,
            facts=PLAIN
            | {
                "src.s1.wage_tax": "8200",
                "src.s1.pension_employee": "5022",
                "src.s1.pension_employer": "5022",
                "src.s1.health_employee": "4617",
                "src.s1.care_employee": "1296",
                "src.s1.unemployment_employee": "702",
                "src.s1.health_sick_pay": True,
                "src.s1.commuting_km": "32",
                "src.s1.commuting_days": "220",
                "src.s1.commuting_own_car": True,
            },
        )
    )
    assert result.status == Status.COMPLETE
    assert result.values["taxable_income"] == Euro("40889")
    assert result.values["assessed_income_tax"] == Euro("8125")
    assert result.values["balance"].total == Euro("-75")  # 8,125 - 8,200


def _family(wage_a: int, wage_b: int, *, wage_tax: tuple[str, str], childcare: str = "0") -> Assessment:
    return couple(
        wage_a,
        wage_b,
        year=2023,
        classes=("4", "4"),
        children=("k",),
        links=(("k", "a", "own"), ("k", "b", "own")),
        facts={
            "src.s1.wage_tax": wage_tax[0],
            "src.s2.wage_tax": wage_tax[1],
            **child_facts("k", "2018-04-08", childcare_costs=childcare),
            **link_fact("k", "a"),
            **link_fact("k", "b"),
        },
    )


def test_couple_with_childcare_and_the_child_allowances_of_2023() -> None:
    # 110,000 - 2,460 = 107,540; two thirds of 4,500 = 3,000 (instead of the lump sum of 72) = 104,540;
    # half 52,270: z = 3.6271, 3,095.543189 z = 11,227.84; + 966.53 = 12,194.37, tax 24,388.
    # With 6,024 + 2,928 = 8,952: 95,588; half 47,794: z = 3.1795, 3,009.339905 z = 9,568.20; + 966.53 =
    # 10,534.73, tax 21,068. Saving 3,320 > 12 x 250 = 3,000, so 21,068 + 3,000.
    result = calculate(_family(70000, 40000, wage_tax=("14000", "6000"), childcare="4500"))
    assert result.status == Status.COMPLETE
    assert result.values["taxable_income"] == Euro("95588")
    assert result.values["child_allowances"] == Euro("8952")
    assert result.values["assessed_income_tax"] == Euro("24068")
    assert result.values["balance"].total == Euro("4068")


def test_pensioner_since_2023_with_the_energy_lump_sum() -> None:
    # Pension since January 2023: 82.5 % taxable (§ 22 Nr. 1 Satz 3 Buchst. a Doppelbuchst. aa EStG in the
    # version of the Wachstumschancengesetz), 17.5 % of 21,600 = 3,780 free: 17,820 - 102 = 17,718. The energy
    # lump sum paid in 2023 is taxed in full (Buchst. c): 18,018. It is no Leibrente, so the age relief counts
    # it: 14.0 % of 300 = 42. 18,018 - 42 - 36 - 2,624.40 = 15,315.60 -> 15,315.
    # y = 0.4407: 1,831.524626 y = 807.15 -> 807.
    result = calculate(
        build(
            year=2023,
            other_sources=(("p", "a", "pension"),),
            facts={
                "tp.a.birth_date": "1958-01-11",
                "tp.a.church_member": False,
                "tp.a.health_cost_support": False,
                "tp.a.private_basic_health": "2624.40",
                "src.p.pension_kind": "statutory",
                "src.p.pension_annual": "21600",
                "src.p.pension_start_year": 2023,
                "src.p.pension_energy_payment": "300",
            },
        )
    )
    assert result.status == Status.COMPLETE
    assert result.values["sum_of_income"] == Euro("18018")
    assert result.values["taxable_income"] == Euro("15315")
    assert result.values["assessed_income_tax"] == Euro("807")


def test_self_employed_with_an_electric_car_and_a_declining_asset() -> None:
    # Electric car of 2023, list price 70,000 (above the limit of 60,000 until 2023): a half is 35,000,
    # 1 % x 12 = 4,200. Machine of April 2022 for 10,000 over 10 years: declining 25 % (window 2020 to 2022),
    # book value 10,000 - 1,875 = 8,125, so 2,031.25. 50,000 + 4,200 - 5,000 - 2,031.25 = 47,168.75; - 36 =
    # 47,132.75 -> 47,132. z = 3.1133: 2,996.590447 z = 9,329.29; + 966.53 = 10,295.82 -> 10,295.
    facts = {
        "cash_accounting": True,
        "eur_small_business": True,
        "eur_special_items": False,
        "eur_revenue": "50000",
        "eur_vehicle": "business",
        "eur_vehicle_private_use": True,
        "eur_vehicle_costs": "5000",
        "eur_cars": 1,
        "eur_car_1_fuel": "electric",
        "eur_car_1_list_price": "70000",
        "eur_car_1_acquired": "2023-01-02",
        "eur_car_1_method": "flat",
        "eur_car_1_mostly_business": True,
        "eur_car_1_asset": 0,
        "eur_car_1_private_months": 12,
        "eur_car_1_running_costs": "5000",
        "eur_assets": 1,
        "eur_asset_1_kind": "movable",
        "eur_asset_1_month": 4,
        "eur_asset_1_year": 2022,
        "eur_asset_1_method": "declining",
        "eur_asset_1_net_price": "10000",
        "eur_asset_1_life_years": 10,
        "eur_asset_1_book_value": "8125",
    }
    result = calculate(
        build(
            year=2023,
            other_sources=(("f", "a", "self_employed"),),
            facts={
                "tp.a.birth_date": "1975-01-01",
                "tp.a.church_member": False,
                "tp.a.health_cost_support": False,
                **{f"src.f.{key}": val for key, val in facts.items()},
            },
        )
    )
    assert result.status == Status.COMPLETE, (result.missing, result.reason)
    assert result.values["sum_of_income"] == Euro("47168.75")
    assert result.values["taxable_income"] == Euro("47132")
    assert result.values["assessed_income_tax"] == Euro("10295")


# --- rules that differ in 2023 -----------------------------------------------------------------------------


def test_nothing_bought_in_2023_can_be_written_off_with_declining_rates() -> None:
    facts = {
        "cash_accounting": True,
        "eur_small_business": True,
        "eur_special_items": False,
        "eur_revenue": "50000",
        "eur_assets": 1,
        "eur_asset_1_kind": "movable",
        "eur_asset_1_month": 4,
        "eur_asset_1_year": 2023,
        "eur_asset_1_method": "declining",
        "eur_asset_1_net_price": "10000",
        "eur_asset_1_life_years": 10,
    }
    case = build(
        year=2023,
        other_sources=(("f", "a", "self_employed"),),
        facts={f"src.f.{key}": val for key, val in facts.items()},
    )
    assert value(case, "business_depreciation", "f").status == Status.UNSUPPORTED


@pytest.mark.parametrize(("gains", "taxed"), [("599.99", "0"), ("600", "600")])
def test_private_sales_are_free_below_600(gains: str, taxed: str) -> None:
    # § 23 Abs. 3 Satz 5 EStG in the version for 2023; 1,000 from 2024 on.
    case = single(30000, year=2023, facts={"tp.a.private_sales_gains": gains})
    assert euro(case, "other_income", "a") == int(taxed)


def test_no_advance_lump_sum_of_funds_for_2022() -> None:
    # Base rate of 3 January 2022: -0.05 % (BMF 07.01.2022).
    fund = {"type": "equity", "value_start": "10000", "value_end": "11000"}
    facts = {"tp.a.fund_items": 1} | {f"tp.a.fund_1_{key}": val for key, val in fund.items()}
    assert euro(single(30000, year=2023, facts=facts), "capital_taxable") == 0
