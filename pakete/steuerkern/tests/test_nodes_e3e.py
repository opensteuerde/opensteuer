"""E3e: five-year rule (§ 34 EStG) and capital income in detail (§ 32d, § 20 EStG, InvStG).

The expected values of the four examples of 2025 are the figures printed in the official handbook
(EStH 2025, H 34.2, "Berechnungsbeispiele"). All others are computed by hand in the comments with the
tariff of § 32a Abs. 1 EStG for 2026:
    17,800 to 69,878: z = (zvE - 17,799) / 10,000; tax = (173.10 z + 2,397) z + 1,034.87
    69,879 to 277,825: tax = 0.42 zvE - 11,135.63
    up to 12,348: 0
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from builders import build, couple, euro, person, salaried, single, status, value
from steuerkern.model import Claim

D = Decimal
TARIFF_OPTION = (Claim(kind="capital_tariff_check"),)


def _severance(amount: int, concentrated: bool = True, sid: str = "s1") -> dict[str, Any]:
    return {f"src.{sid}.severance": str(amount), f"src.{sid}.extraordinary_concentrated": concentrated}


def _self_employed(profit: int, extraordinary: int) -> dict[str, Any]:
    return {
        "src.b1.profit": str(profit),
        "src.b1.profit_extraordinary": str(extraordinary),
        "src.b1.profit_extraordinary_concentrated": True,
    }


def _single_wage(taxable: int, **facts: Any) -> Any:
    """Single employee of 2025 with the given taxable income (lump sums 1,230 and 36)."""
    base = {"src.s1.wage_tax": "0", "src.s1.tax_class": "1", "tp.a.church_member": False}
    return salaried(taxable + 1266, year=2025, facts=base | facts)


# --- § 34 Abs. 1 ----------------------------------------------------------------------------------


def test_official_example_1_joint() -> None:
    # H 34.2 example 1: joint, taxable 72,150 with 25,000 compensation: 5,102 + 5 x (6,430 - 5,102).
    # Wages 74,682 - 2 x 1,230 - 72 = 72,150 (the second spouse earns 1,230).
    case = couple(73452, 1230, year=2025, facts=_severance(25000))
    assert euro(case, "taxable_income") == 72150
    assert euro(case, "tariff_tax") == 11742
    assert euro(case, "assessed_income_tax") == 11742


def test_church_tax_and_solidarity_follow_the_reduced_tax() -> None:
    # Example 1 with both spouses in Bavaria: 8 % of 11,742 = 939.36; below the joint soli limit.
    case = couple(73452, 1230, year=2025, church=(True, "BY"), facts=_severance(25000))
    assert euro(case, "church_tax") == D("939.36")
    assert euro(case, "solidarity_surcharge") == 0


def test_official_example_2_negative_remaining_income() -> None:
    # H 34.2 example 2 (§ 34 Abs. 1 Satz 3): taxable 182,150, extraordinary 225,000, remaining -42,850:
    # five times the splitting tax on 36,430 (2,402) = 12,010. Profit 182,222 - 72 = 182,150.
    case = build(
        year=2025,
        filing="joint",
        taxpayers=("a", "b"),
        other_sources=(("b1", "a", "self_employed"),),
        facts={
            "tp.a.birth_date": "1985-01-01",
            "tp.b.birth_date": "1986-01-01",
            "tp.a.church_member": False,
            "tp.b.church_member": False,
            "tp.a.health_cost_support": False,
            "tp.b.health_cost_support": False,
            **_self_employed(182222, 225000),
        },
    )
    assert euro(case, "taxable_income") == 182150
    assert euro(case, "tariff_tax") == 12010


def test_official_example_3_with_progression_clause() -> None:
    # H 34.2 example 3: taxable 96,800, extraordinary 30,000, unemployment benefit 20,000 -> 31,443.
    case = _single_wage(96800, **_severance(30000), **{"tp.a.benefit_unemployment": "20000"})
    assert euro(case, "tariff_tax") == 31443
    # Soli 2025: min(5.5 % of 31,443, 11.9 % x (31,443 - 19,950)) = 1,367.66.
    assert euro(case, "solidarity_surcharge") == D("1367.66")


def test_parental_allowance_counts_like_other_benefits() -> None:
    case = _single_wage(96800, **_severance(30000), **{"tp.a.benefit_parental": "20000"})
    assert euro(case, "tariff_tax") == 31443


def test_official_example_4_negative_remaining_income_and_progression() -> None:
    # H 34.2 example 4: taxable 15,000, extraordinary 30,000, benefit 40,000; the benefit counts only
    # with 40,000 - 15,000 = 25,000: rate of 28,000 on 3,000 = 400, times five = 2,000.
    # Wages 10,000 - 1,230 + profit 6,266 - 36 = 15,000.
    case = salaried(
        10000,
        year=2025,
        other_sources=(("b1", "a", "self_employed"),),
        facts={
            "src.s1.wage_tax": "0",
            "src.s1.tax_class": "1",
            "tp.a.church_member": False,
            "tp.a.benefit_unemployment": "40000",
            **_self_employed(6266, 30000),
        },
    )
    assert euro(case, "taxable_income") == 15000
    assert euro(case, "tariff_tax") == 2000


def test_severance_alone() -> None:
    # Only the severance 121,266: extraordinary 121,266 - 1,230 (unused lump sum) = 120,036,
    # taxable 120,000, remaining -36: Satz 3, five times the tax on 24,000:
    # z = 0.6201; (173.10 x 0.6201 + 2,397) x 0.6201 + 1,034.87 = 2,587; x 5 = 12,935.
    case = single(120000, facts=_severance(121266))
    assert euro(case, "extraordinary_income") == 120036
    assert euro(case, "tariff_tax") == 12935


def test_severance_beside_wages_and_without_concentration() -> None:
    # Taxable 70,000, severance 30,000, remaining 40,000 (7,209); with 6,000 more 46,000 (9,171):
    # 7,209 + 5 x 1,962 = 17,019. Not concentrated: 0.42 x 70,000 - 11,135.63 = 18,264.
    assert euro(single(70000, facts=_severance(30000)), "tariff_tax") == 17019
    assert euro(single(70000, facts=_severance(30000, False)), "tariff_tax") == 18264


def test_pay_for_several_years_and_direct_costs() -> None:
    # Wages 61,266 including 30,000 for several years, 5,000 lawyer costs: 25,000 extraordinary.
    facts = {
        "src.s1.multi_year_wage": "30000",
        "src.s1.extraordinary_costs": "5000",
        "src.s1.extraordinary_concentrated": True,
    }
    case = single(60000, facts=facts)
    assert euro(case, "extraordinary_income") == 25000
    # Actual costs 5,000 replace the lump sum of 1,230: taxable 60,000 - 3,770 = 56,230.
    assert euro(case, "taxable_income") == 56230


def test_unused_lump_sum_reduces_the_extraordinary_income() -> None:
    # Ordinary wages 1,000, lump sum 1,230: 230 reduce the severance of 30,000.
    case = single(29734, facts=_severance(30000))
    assert euro(case, "extraordinary_income") == 29770


def test_concentration_must_be_answered_and_amounts_must_fit() -> None:
    assert status(single(30000, facts={"src.s1.severance": "1000"}), "tariff_tax") == "incomplete"
    assert status(single(30000, facts=_severance(40000)), "tariff_tax") == "unsupported"
    assert status(single(30000, facts=_severance(-1)), "tariff_tax") == "unsupported"


# --- capital income -------------------------------------------------------------------------------


def _investor(claims: tuple[Claim, ...] = (), church: tuple[bool, str] = (False, ""), **cap: str) -> Any:
    return person(church=church, facts={f"tp.a.{k}": v for k, v in cap.items()}, claims=claims)


def test_loan_to_a_related_party_is_taxed_at_the_tariff() -> None:
    # § 32d Abs. 2 Nr. 1: no saver allowance; taxable 30,000 - 36 = 29,964: z = 1.2165 -> 4,206.
    case = _investor(cap_tariff_taxed="30000")
    assert euro(case, "capital_flat_tax") == 0
    assert euro(case, "assessed_income_tax") == 4206


def test_loss_under_abs_2_offsets_wages() -> None:
    case = single(40000, facts={"tp.a.cap_tariff_taxed": "-5000"})
    assert euro(case, "taxable_income") == 35000


def _option(request: bool, church: tuple[bool, str] = (False, "")) -> Any:
    return person(
        church=church,
        facts={
            "tp.a.cap_option_dividends": "50000",
            "tp.a.cap_option_expenses": "10000",
            "tp.a.cap_option_request": request,
            "tp.a.capital_tax_withheld": "12500",
        },
    )


def test_option_with_partial_income_method() -> None:
    # 60 % x (50,000 - 10,000) = 24,000, taxable 23,964: z = 0.6165 -> 2,578. Withheld 12,500.
    case = _option(True)
    assert euro(case, "capital_tariff_income", "a") == 24000
    assert euro(case, "assessed_income_tax") == 2578
    assert value(case, "balance").value.income_tax.betrag == 2578 - 12500


def test_without_the_option_the_dividends_bear_the_flat_tax() -> None:
    # 50,000 - 1,000 = 49,000 x 25 % = 12,250, expenses not deductible.
    case = _option(False)
    assert euro(case, "capital_taxable") == 49000
    assert euro(case, "capital_flat_tax") == 12250


def test_church_tax_adds_the_exempt_part_back() -> None:
    # § 51a Abs. 2 Satz 2: 23,964 + 40 % x 50,000 - 40 % x 10,000 = 39,964: z = 2.2165 -> 7,198;
    # 8 % = 575.84.
    assert euro(_option(True, (True, "BY")), "church_tax") == D("575.84")


def test_option_needs_an_answer() -> None:
    assert status(_investor(cap_option_dividends="100"), "capital_taxable") == "incomplete"


def _items(*items: tuple[str, str]) -> dict[str, str]:
    facts = {"foreign_tax_items": str(len(items))}
    for n, (income, paid) in enumerate(items, start=1):
        facts |= {f"foreign_tax_{n}_income": income, f"foreign_tax_{n}_paid": paid}
    return facts


def test_foreign_tax_is_limited_per_item() -> None:
    # Item 1: 300 paid on 1,000 -> 250; item 2: 150 on 2,000 -> 150; certificate 100: q = 500.
    # 4,000 x 25 % - 500 = 500.
    cap = _items(("1000", "300"), ("2000", "150")) | {"cap_other": "5000", "cap_foreign_tax": "100"}
    assert euro(_investor(**cap), "capital_flat_tax") == 500
    # With church tax 9 %: (1,000 - 500) / 1.0225 = 488.99.
    assert euro(_investor(church=(True, "NW"), **cap), "capital_flat_tax") == D("488.99")


def test_foreign_tax_credit_ends_at_the_german_tax() -> None:
    assert euro(_investor(cap_other="1500", cap_foreign_tax="400"), "capital_flat_tax") == 0


def test_tariff_check_credits_foreign_tax_against_the_tariff() -> None:
    # Taxable 19,000 - 36 = 18,964: z = 0.1165 -> 1,316; credit 1,000 -> 316, far below 3,750 flat tax.
    case = _investor(TARIFF_OPTION, cap_other="20000", cap_foreign_tax="1000")
    assert value(case, "capital_tax_option").value == "tariff"
    assert euro(case, "capital_foreign_tax_credit") == 1000
    assert euro(case, "assessed_income_tax") == 316


def test_tariff_check_keeps_the_flat_rate_with_high_income() -> None:
    # 500 - 200 = 300 flat tax against 42 % of 2,000 = 840 - 200 at the tariff.
    case = single(80000, facts={"tp.a.cap_other": "3000", "tp.a.cap_foreign_tax": "200"})
    case = case.model_copy(update={"claims": TARIFF_OPTION})
    assert value(case, "capital_tax_option").value == "flat"
    assert euro(case, "capital_flat_tax") == 300
    assert euro(case, "capital_foreign_tax_credit") == 0


def _fund(year: int = 2026, **item: Any) -> Any:
    facts = {"tp.a.fund_items": "1", "tp.a.fund_1_type": "equity", "tp.a.cap_other": "2000"}
    facts |= {f"tp.a.fund_1_{key}": str(val) for key, val in item.items()}
    return build(year=year, facts={"tp.a.birth_date": "1990-01-01", "tp.a.church_member": False, **facts})


def _equity_lump_sum(case: Any) -> Decimal:
    return value(case, "fund_advance_lump_sums", "a").value["equity"].betrag


def test_advance_lump_sum_of_a_fund() -> None:
    # 2026 uses the base rate of 2025: 10,000 x 2.53 % x 70 % = 177.10; taxable
    # 2,000 + 70 % x 177.10 (123.97) - 1,000 = 1,123.97.
    case = _fund(value_start=10000, value_end=11000)
    assert _equity_lump_sum(case) == D("177.10")
    assert euro(case, "capital_taxable") == D("1123.97")


def test_advance_lump_sum_limits() -> None:
    # Bought in April (3 full months before): 177.10 x 9 / 12 = 132.83.
    assert _equity_lump_sum(_fund(value_start=10000, value_end=11000, months_before=3)) == D("132.83")
    # Rise 50 plus distributions 20 = 70 caps the basic return; minus 20 distributed: 50.
    assert _equity_lump_sum(_fund(value_start=10000, value_end=10050, distributions=20)) == 50
    assert _equity_lump_sum(_fund(value_start=10000, value_end=9000)) == 0
    # 2025 uses the base rate of 2024: 10,000 x 2.29 % x 70 % = 160.30.
    assert _equity_lump_sum(_fund(2025, value_start=10000, value_end=11000)) == D("160.30")


def test_saver_allowance_moves_between_spouses() -> None:
    facts = {"tp.a.cap_other": "1800", "tp.b.cap_other": "100"}
    case = couple(40000, 30000, facts=facts)
    assert euro(case, "saver_allowance_used") == 1900
    assert euro(case, "capital_taxable") == 0


def test_income_without_withholding_makes_the_assessment_mandatory() -> None:
    case = single(30000, facts={"tp.a.cap_other": "100", "tp.a.cap_without_withholding": True})
    assert value(case, "assessment_reason").value.numbers == ("32d",)
    loan = single(30000, facts={"tp.a.cap_tariff_taxed": "5000"})
    assert value(loan, "assessment_reason").value.numbers == ("1",)
