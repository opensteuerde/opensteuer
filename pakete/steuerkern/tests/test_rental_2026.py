"""E3f: rental income § 21 EStG (synthetic, hand-computed).

Every expected value is worked out in the comment of its test from the statute and the rule files.
No real data is used.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from builders import build, couple, euro, person, salaried, status, value, with_facts

D = Decimal


def _facts(sid: str, **values: Any) -> dict[str, Any]:
    return {f"src.{sid}.rental_{key}": val for key, val in values.items()}


def _building(sid: str = "r1", **values: Any) -> dict[str, Any]:
    """A building of 100,000 (land 20,000 of 120,000), completed 2000, so 2 % = 2,000 a year."""
    base: dict[str, Any] = {
        "property_type": "building",
        "completion_date": "2000-01-01",
        "acquired_date": "2020-01-01",
        "cost_total": "120000",
        "land_cost": "20000",
        "rent": "0",
    }
    return _facts(sid, **(base | values))


def _rental(year: int = 2026, **values: Any):
    return person(other_sources=(("r1", "a", "rental"),), facts=_building(**values), year=year)


def _income(assessment: Any) -> Decimal:
    return euro(assessment, "rental_property_income", "r1")


# -- depreciation --------------------------------------------------------------------------------------


@pytest.mark.parametrize("year", [2025, 2026])
def test_old_building_two_and_a_half_percent(year: int) -> None:
    # Completed before 1925: 2.5 % of 200,000 - 40,000 = 160,000 -> 4,000.
    # Rent 12,000 - interest 3,000 - property tax 300 - depreciation 4,000 = 4,700.
    case = _rental(
        year,
        completion_date="1910-01-01",
        acquired_date="2015-01-01",
        cost_total="200000",
        land_cost="40000",
        rent="12000",
        loan_interest="3000",
        property_tax="300",
    )
    assert euro(case, "rental_depreciation", "r1") == 4000
    assert _income(case) == 4700
    assert euro(case, "sum_of_income") == 4700


def test_new_building_three_percent_from_the_month_of_completion() -> None:
    # Bought March 2026, finished May 2026: 3 % of 240,000 = 7,200, May to December = 8/12 -> 4,800.
    case = _rental(
        completion_date="2026-05-15", acquired_date="2026-03-01", cost_total="300000", land_cost="60000"
    )
    assert euro(case, "rental_depreciation", "r1") == 4800


def test_shorter_useful_life_replaces_the_rate() -> None:
    # 25 years instead of 50 (2 %): 100,000 / 25 = 4,000. 60 years is not shorter: stays 2,000.
    assert euro(_rental(useful_life_years="25"), "rental_depreciation", "r1") == 4000
    assert euro(_rental(useful_life_years="60"), "rental_depreciation", "r1") == 2000


def test_last_year_takes_only_the_rest_and_stops_before_the_handover_month() -> None:
    # 99,000 of 100,000 already deducted -> 1,000 left. Handover in April: January to March of 2,000 = 500.
    assert euro(_rental(depreciation_before="99000"), "rental_depreciation", "r1") == 1000
    assert euro(_rental(end_date="2026-04-10"), "rental_depreciation", "r1") == 500


def _declining(year: int, **values: Any):
    base = {
        "completion_date": "2025-07-01",
        "acquired_date": "2025-07-01",
        "cost_total": "500000",
        "land_cost": "100000",
        "declining": True,
        "declining_start_date": "2024-02-01",
    }
    return _rental(year, **(base | values))


def test_declining_depreciation_first_and_second_year() -> None:
    # § 7 Abs. 5a: 2025: 5 % of 400,000 = 20,000, July to December = 10,000.
    # 2026: 5 % of 390,000 = 19,500.
    assert euro(_declining(2025), "rental_depreciation", "r1") == 10000
    assert euro(_declining(2026, depreciation_before="10000"), "rental_depreciation", "r1") == 19500
    assert status(_declining(2026), "rental_depreciation", "r1") == "incomplete"


def test_switch_from_declining_to_straight_line() -> None:
    # 3 % building: 400 months of useful life, 6 gone at 1 January 2026.
    # 390,000 x 12 / 394 = 11,878.17.
    case = _declining(2026, depreciation_before="10000", declining_switched=True)
    assert euro(case, "rental_depreciation", "r1") == D("11878.17")


def test_declining_dates() -> None:
    assert status(_declining(2025, declining_start_date="2023-09-30"), "rental_depreciation", "r1") == (
        "unsupported"
    )
    assert euro(_declining(2025, declining_start_date="2023-10-01"), "rental_depreciation", "r1") == 10000


@pytest.mark.parametrize(
    ("bought", "own_since", "expected"),
    [
        # 2,000 a year; the previous owner has January to April: 2,000 - 666.67.
        ("2020-01-01", "2026-05-20", "1333.33"),
        ("2020-01-01", "2024-05-20", "2000"),
        ("2020-01-01", "2027-01-01", "0"),
        # 50 years were over at the end of 2025: nothing is left for the heir.
        ("1976-01-01", "2026-05-20", "0"),
        # 597 months used, 500 left for 2026: 333.33 for January and February, the rest for the heir.
        ("1976-04-01", "2026-03-10", "166.67"),
    ],
)
def test_inherited_building_goes_on(bought: str, own_since: str, expected: str) -> None:
    # § 11d Abs. 1 EStDV: cost, rate and used-up depreciation of the previous owner.
    case = _rental(
        completion_date="1976-01-01", acquired_date=bought, free_of_charge=True, own_since=own_since
    )
    assert euro(case, "rental_depreciation", "r1") == D(expected)


def test_inherited_building_declining_in_the_year_of_the_transfer() -> None:
    # 19,500 for 2026 (see above), July to December belong to the heir: half.
    case = _declining(2026, depreciation_before="10000", free_of_charge=True, own_since="2026-07-31")
    assert euro(case, "rental_depreciation", "r1") == 9750


def test_inherited_building_refusals() -> None:
    wrong = _rental(free_of_charge=True, own_since="2019-12-31")
    assert status(wrong, "rental_depreciation", "r1") == "unsupported"
    assert status(_rental(free_of_charge=True), "rental_depreciation", "r1") == "incomplete"
    special = {"free_of_charge": True, "own_since": "2026-02-01"}
    assert status(_special(**special), "rental_special_depreciation", "r1") == "unsupported"
    later = _special(**(special | {"own_since": "2025-06-01"}))
    assert euro(later, "rental_special_depreciation", "r1") == 20000


def _special(year: int = 2026, **values: Any):
    base = {
        "completion_date": "2025-03-01",
        "acquired_date": "2025-03-01",
        "cost_total": "500000",
        "land_cost": "80000",
        "special": True,
        "special_application_date": "2023-06-01",
        "special_living_area": "100",
        "special_conditions_met": True,
    }
    return _rental(year, **(base | values))


def test_special_depreciation_with_cost_limit_and_base_cap() -> None:
    # 420,000 / 100 m2 = 4,200 <= 5,200; base capped at 4,000 x 100 = 400,000; 5 % = 20,000 (no months).
    # Linear beside it: 3 % of 420,000 = 12,600.
    assert euro(_special(), "rental_special_depreciation", "r1") == 20000
    assert euro(_special(), "rental_depreciation", "r1") == 12600
    # 610,000 - 80,000 = 530,000 is above 5,200 x 100: no special depreciation at all.
    assert euro(_special(cost_total="610000"), "rental_special_depreciation", "r1") == 0
    assert status(_special(special_application_date="2022-06-01"), "rental_special_depreciation", "r1") == (
        "unsupported"
    )


def test_after_the_special_period_the_rest_is_spread_over_the_remaining_life() -> None:
    # Completed January 2021 (2 %, 600 months), first window. 2025 is year five, 48 months gone.
    # Base 200,000, 56,000 deducted: 144,000 x 12 / 552 = 3,130.43.
    case = _special(
        2025,
        completion_date="2021-01-01",
        acquired_date="2021-01-01",
        cost_total="240000",
        land_cost="40000",
        special_application_date="2019-05-01",
        depreciation_before="56000",
    )
    assert euro(case, "rental_special_depreciation", "r1") == 0
    assert euro(case, "rental_depreciation", "r1") == D("3130.43")


def test_furniture_by_months() -> None:
    # Kitchen 6,000 over 10 years, April 2026: 9 months = 450. Bought April 2025: a full year = 600.
    new = _rental(
        furniture_count="1", furniture_1_cost="6000", furniture_1_years="10", furniture_1_date="2026-04-10"
    )
    old = _rental(
        furniture_count="1", furniture_1_cost="6000", furniture_1_years="10", furniture_1_date="2025-04-10"
    )
    assert euro(new, "rental_furniture_depreciation", "r1") == 450
    assert euro(old, "rental_furniture_depreciation", "r1") == 600


# -- works near the acquisition, spread maintenance ----------------------------------------------------


def _modernised(net: str):
    # Building 200,000 (15 % = 30,000), 2 % = 4,000; works of 35,700 gross paid this year; rent 10,000.
    return _rental(
        completion_date="1990-01-01",
        acquired_date="2024-01-01",
        cost_total="250000",
        land_cost="50000",
        rent="10000",
        modernisation_net_3y=net,
        modernisation_gross_3y="35700",
        modernisation_gross_year="35700",
    )


def test_fifteen_percent_limit_not_exceeded_at_exactly_15() -> None:
    # Deductible at once: 10,000 - 4,000 - 35,700 = -29,700.
    case = _modernised("30000")
    assert euro(case, "rental_near_acquisition_cost", "r1") == 0
    assert _income(case) == -29700


def test_fifteen_percent_limit_exceeded_by_one_cent() -> None:
    # Building cost: base 235,700, 2 % = 4,714; 10,000 - 4,714 = 5,286.
    case = _modernised("30000.01")
    assert euro(case, "rental_near_acquisition_cost", "r1") == 35700
    assert _income(case) == 5286


def _spread(*items: tuple[str, str, str], **values: Any):
    facts: dict[str, Any] = {"spread_count": str(len(items)), "mainly_residential": True}
    for n, (amount, years, year) in enumerate(items, start=1):
        facts |= {f"spread_{n}_amount": amount, f"spread_{n}_years": years, f"spread_{n}_year": year}
    return _rental(**(facts | values))


def test_spread_maintenance_including_earlier_years() -> None:
    # 9,000 from 2025 over 3 -> 3,000; 10,000 from 2026 over 3 -> 3,333.33;
    # 10,000 from 2024 over 3, last year -> 10,000 - 2 x 3,333.33 = 3,333.34; 2023 over 3 is used up.
    case = _spread(
        ("9000", "3", "2025"), ("10000", "3", "2026"), ("10000", "3", "2024"), ("600", "3", "2023")
    )
    assert euro(case, "rental_spread_maintenance", "r1") == D("9666.67")


def test_spread_rest_is_deducted_when_the_letting_ends() -> None:
    # § 82b Abs. 2: 9,000 over 5 from 2025: 1,800 deducted in 2025, the rest 7,200 in 2026.
    case = _spread(("9000", "5", "2025"), end_date="2026-06-30")
    assert euro(case, "rental_spread_maintenance", "r1") == 7200


# -- reduced rent, own use, vacancy --------------------------------------------------------------------


def _cheap(agreed: str, **values: Any):
    # Shared costs: interest 4,000 + depreciation 2,000 = 6,000; direct costs 100; rent 4,800.
    return _rental(
        rent="4800",
        loan_interest="4000",
        direct_costs="100",
        reduced_rent=True,
        rent_monthly=agreed,
        local_rent_monthly="1000",
        **values,
    )


def test_rent_below_half_is_split() -> None:
    # 40 %: 6,000 x 0.4 + 100 x 0.4 = 2,440; 4,800 - 2,440 = 2,360.
    assert _income(_cheap("400")) == 2360


def test_rent_between_50_and_66_percent_depends_on_the_forecast() -> None:
    # 60 %: positive forecast -> all 6,100: -1,300. Negative -> 3,660: 1,140.
    assert _income(_cheap("600", surplus_forecast=True)) == -1300
    assert _income(_cheap("600", surplus_forecast=False)) == 1140
    assert status(_cheap("500"), "rental_property_income", "r1") == "incomplete"


def test_rent_from_66_percent_counts_as_fully_paid() -> None:
    assert _income(_cheap("660")) == -1300


def test_holiday_flat_with_own_use_and_area_split() -> None:
    # 80 of 100 m2 rented; 146 days rented, 73 own use, 146 empty: time share 146 / 219 = 2/3.
    # 6,000 x 0.8 x 2/3 = 3,200; plus direct costs 100 -> 3,300.
    values = {
        "loan_interest": "4000",
        "direct_costs": "100",
        "area_total": "100",
        "area_rented": "80",
        "days_rented": "146",
        "days_own_use": "73",
        "days_vacant": "146",
        "holiday_flat": True,
    }
    case = _rental(**values, holiday_surplus_forecast=True)
    assert euro(case, "rental_deductible_costs", "r1") == 3300
    refused = _rental(**values, holiday_surplus_forecast=False)
    assert status(refused, "rental_deductible_costs", "r1") == "unsupported"


def test_vacancy_with_and_without_intention_to_let() -> None:
    # 6,000 shared costs; 292 days rented, 73 empty. Without intention: 4/5 = 4,800; with: 6,000.
    values = {"loan_interest": "4000", "days_rented": "292", "days_vacant": "73"}
    assert euro(_rental(**values, intention_to_let=False), "rental_deductible_costs", "r1") == 4800
    assert euro(_rental(**values, intention_to_let=True), "rental_deductible_costs", "r1") == 6000


# -- receipts, shares, the rest of the assessment ------------------------------------------------------


def test_receipts_and_the_turn_of_the_year() -> None:
    # 12,000 + 1,000 December paid in January - 1,000 previous December - 500 next January = 11,500;
    # plus 2,400 + 300 + 200 + 100 = 14,500.
    case = _rental(
        rent="12000",
        december_paid_in_january="1000",
        previous_december_paid_in_january="1000",
        january_paid_in_december="500",
        service_charges="2400",
        back_payments="300",
        deposits_kept="200",
        subsidies="100",
    )
    assert euro(case, "rental_receipts", "r1") == 14500


def test_loss_reduces_wage_income() -> None:
    # Rent 6,000 - interest 10,000 - depreciation 2,000 = -6,000.
    plain = salaried(50000, facts={"src.s1.tax_class": "1", "tp.a.church_member": False})
    case = salaried(
        50000,
        facts={
            "src.s1.tax_class": "1",
            "tp.a.church_member": False,
            **_building(rent="6000", loan_interest="10000"),
        },
        other_sources=(("r1", "a", "rental"),),
    )
    # 50,000 - 1,230 - 6,000 = 42,770.
    assert euro(case, "sum_of_income") == 42770
    assert euro(plain, "taxable_income") - euro(case, "taxable_income") == 6000
    assert euro(case, "side_income", "a") == -6000
    assert euro(case, "hardship_relief") == 0


def test_two_properties_offset_each_other() -> None:
    # r1: 12,000 - 2,000 = 10,000; r2: 6,000 - 10,000 - 2,000 = -6,000; together 4,000.
    case = person(
        other_sources=(("r1", "a", "rental"), ("r2", "a", "rental")),
        facts=_building(rent="12000") | _building("r2", rent="6000", loan_interest="10000"),
    )
    assert euro(case, "rental_income", "a") == 4000


def _joint(share_b_rent: str = "12000"):
    facts = _building(rent=share_b_rent, ownership_percent="50")
    facts |= _building("r2", rent=share_b_rent, ownership_percent="50")
    base = couple(50000, 30000, facts=facts)
    from steuerkern.model import IncomeSource

    rentals = (
        IncomeSource(id="r1", taxpayer_id="a", kind="rental"),
        IncomeSource(id="r2", taxpayer_id="b", kind="rental"),
    )
    return base.model_copy(update={"sources": base.sources + rentals})


def test_joint_filing_with_half_shares() -> None:
    # Each half of 12,000 - 2,000 = 5,000. Wages 80,000 - 2 x 1,230 + 10,000 = 87,540.
    case = _joint()
    assert euro(case, "rental_income", "a") == 5000
    assert euro(case, "rental_income", "b") == 5000
    assert euro(case, "sum_of_income") == 87540
    assert euro(case, "hardship_relief") == 0
    assert value(case, "assessment_reason").value.kind == "mandatory"


def test_hardship_relief_counts_rental_income() -> None:
    # Single employee, rental 2,300 - 2,000 = 300 (<= 410): relief 300. 2,500 - 2,000 = 500: 820 - 500 = 320.
    def case(rent: str):
        return salaried(40000, facts=_building(rent=rent), other_sources=(("r1", "a", "rental"),))

    assert euro(case("2300"), "hardship_relief") == 300
    assert euro(case("2500"), "hardship_relief") == 320


def test_hardship_relief_is_reduced_by_the_age_relief_on_the_income() -> None:
    # Born June 1950: 64 in 2014, so the row of 2015 applies: 24 %, at most 1,140. Wages 3,000, rental
    # 2,600 - 2,000 = 600: relief 24 % x 3,600 = 864, of which 24 % x 3,000 = 720 fall on the wages.
    # 600 - 144 = 456; 820 - 456 = 364 (§ 46 Abs. 3 Satz 2, § 70 EStDV).
    facts = {"tp.a.birth_date": "1950-06-01", **_building(rent="2600")}
    case = salaried(3000, facts=facts, other_sources=(("r1", "a", "rental"),))
    assert euro(case, "old_age_relief", "a") == 864
    assert euro(case, "hardship_relief") == 364
    # 2,530 - 2,000 = 530: relief 24 % x 3,530 = 847.20, rounded up 848 (R 24a Abs. 1 Satz 4 EStR), 128 beyond
    # the wages: 402 is within 410, no mandatory assessment.
    facts |= {**_building(rent="2530"), "src.s1.tax_class": "1"}
    low = salaried(3000, facts=facts, other_sources=(("r1", "a", "rental"),))
    assert euro(low, "hardship_relief") == 402
    assert value(low, "assessment_reason").value.kind == "application"


def _joint_shares(share_a: str, share_b: str):
    from steuerkern.model import IncomeSource

    facts = _facts("r1", property_type="notice_share", notice_share=share_a)
    facts |= _facts("r2", property_type="notice_share", notice_share=share_b)
    base = couple(50000, 30000, facts=facts)
    rentals = (
        IncomeSource(id="r1", taxpayer_id="a", kind="rental"),
        IncomeSource(id="r2", taxpayer_id="b", kind="rental"),
    )
    return base.model_copy(update={"sources": base.sources + rentals})


def test_joint_loss_is_netted_before_the_hardship_limits() -> None:
    # One sum for both spouses (EStH H 46.3): -500 + 900 = 400 <= 410: relief 400.
    assert euro(_joint_shares("-500", "900"), "hardship_relief") == 400
    # 300 + 300 = 600: 820 - 600 = 220 (not 300 + 300 per spouse).
    assert euro(_joint_shares("300", "300"), "hardship_relief") == 220
    # -500 + 3,000 = 2,500 is above 820: no relief.
    assert euro(_joint_shares("-500", "3000"), "hardship_relief") == 0
    # A negative sum gives no relief; a mandatory assessment under Nr. 1 needs a positive sum above 410.
    case = _joint_shares("-5000", "3000")
    assert euro(case, "hardship_relief") == 0
    assert "1" not in value(case, "assessment_reason").value.numbers


def test_notice_share_is_taken_over() -> None:
    case = person(
        other_sources=(("r1", "a", "rental"),),
        facts=_facts("r1", property_type="notice_share", notice_share="-500"),
    )
    assert euro(case, "rental_income", "a") == -500


def test_exempt_rent_abroad_is_not_rental_income() -> None:
    abroad: dict[str, Any] = {"abroad": True, "abroad_state": "frankreich", "abroad_method": "exempt"}
    assert status(_rental(**abroad), "rental_income", "a") == "unsupported"


def test_photovoltaic_limits() -> None:
    values: dict[str, Any] = {"rent": "5000", "pv": True, "pv_units": "2", "pv_before_2025": False}
    assert _income(_rental(**values, pv_kwp="60")) == 3000
    assert status(_rental(**values, pv_kwp="61"), "rental_property_income", "r1") == "unsupported"
    old = values | {"pv_before_2025": True, "pv_single_family": False, "pv_kwp": "31"}
    assert status(_rental(**old), "rental_property_income", "r1") == "unsupported"


# -- sale within ten years -----------------------------------------------------------------------------


def _sale(bought: str, sold: str):
    # 200,000 building, 24,000 deducted before, 2026 until the handover in April: 3/12 of 4,000 = 1,000.
    return _rental(
        cost_total="250000",
        land_cost="50000",
        depreciation_before="24000",
        end_date="2026-04-01",
        sold=True,
        purchase_contract_date=bought,
        sale_contract_date=sold,
        sale_price="300000",
        sale_costs="5000",
    )


def test_sale_gain_adds_back_the_depreciation() -> None:
    # 300,000 - 5,000 - (250,000 - 25,000) = 70,000.
    case = _sale("2020-05-10", "2026-03-01")
    assert euro(case, "rental_sale_gain", "r1") == 70000
    assert euro(case, "private_sales_income", "a") == 70000


def test_sale_gain_of_an_heir_counts_the_months_of_the_previous_owner() -> None:
    # Inherited in February: 333.33 for January and 666.67 for the heir, together the same 1,000.
    inherited = {"src.r1.rental_free_of_charge": True, "src.r1.rental_own_since": "2026-02-15"}
    case = with_facts(_sale("2020-05-10", "2026-03-01"), inherited)
    assert euro(case, "rental_depreciation", "r1") == D("666.67")
    assert euro(case, "rental_sale_gain", "r1") == 70000


def test_sale_after_ten_years_is_free() -> None:
    assert euro(_sale("2016-03-01", "2026-03-01"), "rental_sale_gain", "r1") == 70000
    assert euro(_sale("2016-03-01", "2026-03-02"), "rental_sale_gain", "r1") == 0


def test_missing_property_type_is_incomplete() -> None:
    case = build(other_sources=(("r1", "a", "rental"),), facts={"tp.a.birth_date": "1990-01-01"})
    assert status(with_facts(case, {}), "rental_income", "a") == "incomplete"
