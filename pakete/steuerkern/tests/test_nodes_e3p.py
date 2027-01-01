"""Nodes of package E3p: recurring payments received, foreign pensions, costs, opening clause, capital."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from builders import build, euro, salaried, value
from steuerkern.engine import Status
from steuerkern.form_lines import form_engine

_ABROAD = {
    "src.q.pension_kind": "statutory",
    "src.q.pension_annual": "9600",
    "src.q.pension_start_year": 2020,
    "src.q.pension_reference_annual": "8400",
    "src.q.pension_abroad": True,
    "src.q.pension_abroad_state": "Polen",
    "src.q.pension_abroad_lump_sum": False,
    "src.q.pension_foreign_currency": False,
}
_EXEMPT = {**_ABROAD, "src.q.pension_abroad_method": "exempt", "src.q.pension_abroad_insurance": False}
_GERMAN = {
    "src.p.pension_kind": "statutory",
    "src.p.pension_annual": "21600",
    "src.p.pension_start_year": 2020,
    "src.p.pension_reference_annual": "17400",
}


def _case(facts: dict[str, Any], *pensions: str, year: int = 2025) -> Any:
    base = {"tp.a.birth_date": "1955-01-11", "tp.a.church_member": False, "tp.a.health_cost_support": True}
    return build(
        year=year,
        other_sources=tuple((p, "a", "pension") for p in pensions),
        facts={**base, **facts},
    )


def _refusal(assessment: Any, node: str) -> str:
    result = value(assessment, node, "a")
    assert result.status == Status.UNSUPPORTED
    assert result.refusal is not None
    return result.refusal.code


# -- maintenance and other recurring payments ----------------------------------------------------------------


def _maintenance(amount: str, insurance: str, sick_pay: str, **extra: Any) -> dict[str, Any]:
    return {
        "tp.a.maintenance_receives": True,
        "tp.a.maintenance_received": amount,
        "tp.a.maintenance_received_insurance": insurance,
        "tp.a.maintenance_received_insurance_sick_pay": sick_pay,
        **{f"tp.a.{key}": val for key, val in extra.items()},
    }


@pytest.mark.parametrize("year", [2025, 2026])
def test_maintenance_is_taxed_as_far_as_the_payer_deducts_it(year: int) -> None:
    # 13,805 + 3,000 - 4 % of 2,500 = 16,705, the same as the deduction of the payer.
    case = _case(_maintenance("20000", "3000", "2500"), year=year)
    assert euro(case, "recurring_receipts", "a") == Decimal("16705")
    payer = _case(
        {
            "tp.a.maintenance_paid": "20000",
            "tp.a.maintenance_insurance": "3000",
            "tp.a.maintenance_insurance_sick_pay": "2500",
        },
        year=year,
    )
    assert euro(payer, "maintenance_deduction") == Decimal("16705")


def test_payments_of_a_pension_equalisation_and_others_are_added() -> None:
    # 1,000 + 2,000 + 300 + 400 = 3,700; costs 150 + 50 = 200, more than the lump sum: 3,500.
    case = _case(
        _maintenance(
            "0",
            "0",
            "0",
            equalisation_received="1000",
            equalisation_avoidance_received="2000",
            maintenance_received_costs="150",
            recurring_receives=True,
            recurring_income="300",
            transfer_support_received="400",
            recurring_costs="50",
        )
    )
    assert euro(case, "recurring_income", "a") == Decimal("3500")


def test_payments_without_the_yes_are_not_read() -> None:
    assert euro(_case({"tp.a.maintenance_received": "5000"}), "recurring_income", "a") == 0
    others = {"tp.a.recurring_income": "5000", "tp.a.recurring_costs": "200", "tp.a.parliament_member": True}
    assert euro(_case(others), "recurring_income", "a") == 0


def test_two_payers_only_matter_above_the_cap() -> None:
    two = {"maintenance_received_two_payers": True}
    assert euro(_case(_maintenance("13805", "0", "0", **two)), "recurring_receipts", "a") == 13805
    case = _case(_maintenance("13805.01", "0", "0", **two))
    assert _refusal(case, "recurring_receipts") == "maintenance_received_two_payers"


@pytest.mark.parametrize("name", ["parliament_member", "recurring_from_corporations"])
def test_rare_payments_are_refused(name: str) -> None:
    assert _refusal(_case({"tp.a.recurring_receives": True, f"tp.a.{name}": True}), "other_income") == name


def test_maintenance_counts_for_the_age_relief() -> None:
    # Born 1955: first year 2020, 16 %. The pension uses up the lump sum, so 16 % of 3,000 = 480.
    case = _case({**_GERMAN, **_maintenance("3000", "0", "0")}, "p")
    assert euro(case, "recurring_income", "a") == Decimal("3000")
    assert euro(case, "old_age_relief", "a") == Decimal("480")


# -- costs and lump sum --------------------------------------------------------------------------------------


def test_the_lump_sum_exists_once_for_pensions_and_maintenance() -> None:
    # Annuity 200 x 22 % (60 at the start) = 44: the lump sum takes 44 there and 58 from the maintenance.
    pension = {
        "src.p.pension_kind": "annuity",
        "src.p.pension_annual": "200",
        "src.p.pension_start_age": 60,
    }
    case = _case({**pension, **_maintenance("1000", "0", "0")}, "p")
    assert euro(case, "pension_income", "a") == 0
    assert euro(case, "recurring_income", "a") == Decimal("942")


def test_costs_replace_the_lump_sum_only_if_they_are_higher() -> None:
    # 18,120 - 102; 18,120 - 102.01.
    assert euro(_case({**_GERMAN, "src.p.pension_costs": "90"}, "p"), "pension_income", "a") == 18018
    higher = _case({**_GERMAN, "src.p.pension_costs": "102.01"}, "p")
    assert euro(higher, "pension_income", "a") == Decimal("18017.99")


@pytest.mark.parametrize(
    ("year", "costs", "fees", "income"),
    [
        # § 9a Satz 3 (from 2026): 18,120 - 102 - 180; costs of 90 alone stay below the lump sum.
        (2026, "0", "180", "17838"),
        (2026, "90", "180", "17838"),
        (2026, "150", "180", "17790"),
        # Before, union fees are costs like all others: 18,120 - 180, and 90 stay below 102.
        (2025, "0", "180", "17940"),
        (2025, "0", "90", "18018"),
        (2025, "90", "180", "17850"),
    ],
)
def test_union_fees_of_a_pensioner_and_the_lump_sum(year: int, costs: str, fees: str, income: str) -> None:
    facts = {**_GERMAN, "src.p.pension_costs": costs, "src.p.pension_union_fees": fees}
    assert euro(_case(facts, "p", year=year), "pension_income", "a") == Decimal(income)


def test_union_fees_leave_the_lump_sum_to_the_maintenance() -> None:
    # Annuity 44: the lump sum takes 44 there and 58 from the maintenance, the 30 come on top: 44 - 44 - 30.
    pension = {
        "src.p.pension_kind": "annuity",
        "src.p.pension_annual": "200",
        "src.p.pension_start_age": 60,
        "src.p.pension_union_fees": "30",
    }
    case = _case({**pension, **_maintenance("1000", "0", "0")}, "p", year=2026)
    assert euro(case, "pension_income", "a") == -30
    assert euro(case, "recurring_income", "a") == 942


def test_union_fees_of_a_payout_reduce_the_age_relief() -> None:
    # Born 1955: 16 %. 3,000 - 102 - 98 = 2,800, 16 % = 448.
    facts = {
        "src.p.pension_kind": "payout",
        "src.p.pension_payout_full": "3000",
        "src.p.pension_annual": "3000",
    }
    case = _case({**facts, "src.p.pension_union_fees": "98"}, "p", year=2026)
    assert euro(case, "pension_income", "a") == 2800
    assert euro(case, "old_age_relief", "a") == 448


# -- foreign pensions ----------------------------------------------------------------------------------------


def test_union_fees_belong_to_their_own_foreign_pension() -> None:
    # The lump sum is used at home; the exempt pension loses only its own 50: 7,920 - 50.
    exempt = _case({**_GERMAN, **_EXEMPT, "src.q.pension_union_fees": "50"}, "p", "q", year=2026)
    assert euro(exempt, "pension_income", "a") == 18018
    assert euro(exempt, "exempt_pension_income", "a") == 7870
    # Credit: 7,920 - 31.02 (its share of the lump sum, see below) - 50.
    credit = {**_GERMAN, **_ABROAD, "src.q.pension_abroad_method": "credit", "src.q.pension_union_fees": "50"}
    credit["src.q.pension_abroad_tax_paid"] = "3000"
    case = _case(credit, "p", "q", year=2026)
    assert euro(case, "pension_income", "a") == 26040 - 102 - 50
    assert form_engine(case).value("form_foreign_pension", "q").value.betrag == Decimal("7838.98")


def test_exempt_pension_alone_gets_the_whole_lump_sum() -> None:
    # 9,600 - 1,680 = 7,920 - 102 = 7,818, not part of the income.
    case = _case(_EXEMPT, "q")
    assert euro(case, "exempt_pension_income", "a") == Decimal("7818")
    assert euro(case, "pension_income", "a") == 0
    assert euro(case, "foreign_progression_income") == Decimal("7818")


def test_exempt_pension_gets_what_the_costs_rise_by() -> None:
    # German costs 60 (lump sum 102 used), foreign costs 100: together 160, so 58 more.
    facts = {**_GERMAN, **_EXEMPT, "src.p.pension_costs": "60", "src.q.pension_costs": "100"}
    case = _case(facts, "p", "q")
    assert euro(case, "pension_income", "a") == Decimal("18018")
    assert euro(case, "exempt_pension_income", "a") == Decimal("7862")


def test_foreign_tax_is_credited_up_to_the_german_tax_on_the_pension() -> None:
    # 18,120 + 7,920 = 26,040 - 102 - 36 = 25,902, tax 3,169. Share of the lump sum 102 x 7,920 / 26,040 =
    # 31.02, income 7,888.98. 3,169 x 7,888.98 / 25,902 = 965.18, below the tax paid.
    facts = {
        **_GERMAN,
        **_ABROAD,
        "src.q.pension_abroad_method": "credit",
        "src.q.pension_abroad_tax_paid": "3000",
    }
    case = _case(facts, "p", "q")
    assert euro(case, "taxable_income") == Decimal("25902")
    assert euro(case, "income_tax_foreign_credit") == Decimal("965.18")


@pytest.mark.parametrize(
    ("facts", "code"),
    [
        ({"src.q.pension_abroad_method": "unknown"}, "foreign_pension_treaty_unknown"),
        ({"src.q.pension_abroad_insurance": True}, "foreign_pension_insurance"),
        ({"src.q.pension_abroad_lump_sum": True}, "foreign_pension_lump_sum"),
        ({"src.q.pension_kind": "payout_share"}, "foreign_pension_kind"),
        ({"tp.a.part_year_residence": True}, "foreign_pension_residence"),
    ],
)
def test_foreign_pensions_that_are_refused(facts: dict[str, Any], code: str) -> None:
    assert _refusal(_case({**_EXEMPT, **facts}, "q"), "pension_income") == code


def test_a_foreign_pension_is_not_entered_twice() -> None:
    item = {
        "tp.a.abroad_items": 1,
        "tp.a.abroad_rare_cases": "none",
        "tp.a.abroad_1_state": "Polen",
        "tp.a.abroad_1_type": "pension",
        "tp.a.abroad_1_method": "exempt",
        "tp.a.abroad_1_income": "7920",
        "tp.a.abroad_1_german_rules": True,
        "tp.a.abroad_1_untaxed_reasons": "none",
    }
    result = value(_case({**_EXEMPT, **item}, "q"), "foreign_progression_income")
    assert result.refusal is not None and result.refusal.code == "foreign_pension_twice"


def test_missing_treaty_answer_is_asked_for() -> None:
    result = value(_case(_ABROAD, "q"), "pension_income", "a")
    assert result.status == Status.INCOMPLETE
    assert "src.q.pension_abroad_method" in " ".join(result.missing)


def test_adjustment_above_the_pension_is_refused() -> None:
    facts = {
        **_ABROAD,
        "src.q.pension_abroad_method": "only_germany",
        "src.q.pension_foreign_currency": True,
        "src.q.pension_adjustment": "9600.01",
    }
    assert _refusal(_case(facts, "q"), "pension_income") == "pension_adjustment_too_high"


# -- opening clause, payout notices --------------------------------------------------------------------------


def _opening(**extra: Any) -> dict[str, Any]:
    return {
        "src.p.pension_kind": "statutory",
        "src.p.pension_annual": "20000",
        "src.p.pension_start_year": 2025,
        "src.p.pension_start_age": 65,
        "src.p.pension_opening_clause": True,
        "src.p.pension_opening_share": 12,
        **{f"src.p.{key}": val for key, val in extra.items()},
    }


def test_one_off_payment_is_free_as_far_as_the_opening_clause_applies() -> None:
    # Start 2025 (83.5 %): 88 % of 20,000 = 17,600 x 83.5 % = 14,696. 12 % of 15,000 = 1,800 x 18 % = 324.
    case = _case(_opening(pension_one_off="5000"), "p")
    assert euro(case, "pension_taxable_part", "p") == Decimal("15020")


def test_opening_clause_of_a_temporary_pension_uses_the_table_by_term() -> None:
    # 14,696 as above; 12 % of 20,000 = 2,400 x 16 % (term of 14 years, § 55 Abs. 2 EStDV) = 384.
    case = _case(_opening(pension_one_off="0", pension_opening_term_years=14), "p")
    assert euro(case, "pension_taxable_part", "p") == Decimal("15080")


@pytest.mark.parametrize(
    ("facts", "code"),
    [
        ({"pension_opening_share": 0}, "number_out_of_range"),
        ({"pension_one_off": "20000.01"}, "pension_one_off_too_high"),
        ({"pension_one_off": "1", "pension_start_year": 2024}, "pension_one_off_later"),
    ],
)
def test_opening_clause_refusals(facts: dict[str, Any], code: str) -> None:
    assert _refusal(_case(_opening(**facts), "p"), "pension_income") == code


def test_pension_fund_with_its_own_relief_and_lump_sum() -> None:
    # Start 2020: 16 % of 12,000 = 1,920, at most 1,200, plus 360 = 1,560. 12,000 - 1,560 - 102 = 10,338.
    # Beside it a German pension with its own lump sum: 18,018.
    fund = {
        "src.q.pension_kind": "payout_fund",
        "src.q.pension_annual": "12000",
        "src.q.pension_start_year": 2020,
        "src.q.pension_fund_base": "12000",
    }
    assert euro(_case(fund, "q"), "pension_income", "a") == Decimal("10338")
    assert euro(_case({**_GERMAN, **fund}, "p", "q"), "pension_income", "a") == Decimal("28356")
    # § 9a Satz 3, from 2026 (the relief depends on the start, not on the year): 10,338 - 60.
    fees = {**fund, "src.q.pension_union_fees": "60"}
    assert euro(_case(fees, "q", year=2026), "pension_income", "a") == Decimal("10278")
    second = {f"src.p.{key.rsplit('.', 1)[1]}": val for key, val in fund.items()}
    assert _refusal(_case({**fund, **second}, "p", "q"), "pension_income") == (
        "pension_fund_with_service_pension"
    )


def test_payout_share_is_taxed_like_a_statutory_pension() -> None:
    facts = {**_GERMAN, "src.p.pension_kind": "payout_share"}
    assert euro(_case(facts, "p"), "pension_taxable_part", "p") == Decimal("18120")


# -- staking, capital ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(("costs", "income"), [("50", "0"), ("44", "256")])
def test_staking_shares_the_limit_with_other_services(costs: str, income: str) -> None:
    # 100 + 200 - 50 = 250 stay free, 100 + 200 - 44 = 256 are taxed in full.
    facts = {
        "tp.a.services_22_3": "100",
        "tp.a.crypto_services_income": "200",
        "tp.a.crypto_services_costs": costs,
    }
    assert euro(_case(facts), "services_income", "a") == Decimal(income)


def test_late_interest_is_capital_income_that_has_to_be_declared() -> None:
    # 1,500 - 1,000 saver allowance = 500 x 25 % = 125.
    case = salaried(
        30000,
        year=2025,
        facts={
            "tp.a.church_member": False,
            "src.s1.wage_tax": "4000",
            "src.s1.tax_class": "1",
            "tp.a.cap_late_interest": "1500",
        },
    )
    assert euro(case, "capital_flat_tax") == Decimal("125")
    assert "32d" in value(case, "assessment_reason").value.numbers


def test_notional_tax_shares_the_limit_of_the_item() -> None:
    # 100 paid + 200 notional = 300, at most 25 % of 1,000 = 250.
    facts = {
        "tp.a.foreign_tax_items": 1,
        "tp.a.foreign_tax_1_income": "1000",
        "tp.a.foreign_tax_1_paid": "100",
        "tp.a.foreign_tax_1_notional": "200",
    }
    assert euro(_case(facts), "capital_foreign_tax_creditable") == Decimal("250")


def test_tax_withheld_on_income_at_the_tariff_is_credited() -> None:
    facts = {
        "tp.a.capital_tax_withheld": "10",
        "tp.a.capital_tariff_tax_withheld": "250",
        "tp.a.capital_tariff_soli_withheld": "13.75",
        "tp.a.capital_tariff_church_withheld": "20",
    }
    case = _case(facts)
    assert euro(case, "withheld_income_tax") == Decimal("260")
    assert euro(case, "withheld_solidarity") == Decimal("13.75")
    assert euro(case, "withheld_church_tax") == Decimal("20")


def test_prepayments_lower_the_balance_and_nothing_else() -> None:
    base = {"tp.a.capital_tax_withheld": "10"}
    paid = {"hh.prepaid_income_tax": "800", "hh.prepaid_solidarity": "4.40", "hh.prepaid_church_tax": "64"}
    before, after = _case(base), _case(base | paid)
    assert euro(after, "assessed_income_tax") == euro(before, "assessed_income_tax")
    assert euro(after, "withheld_income_tax") == Decimal("10")
    old, new = value(before, "balance").value, value(after, "balance").value
    assert (old.income_tax - new.income_tax).betrag == Decimal("800")
    assert (old.solidarity - new.solidarity).betrag == Decimal("4.40")
    assert (old.church_tax - new.church_tax).betrag == Decimal("64")
    assert (old.total - new.total).betrag == Decimal("868.40")


def test_negative_prepayments_are_refused() -> None:
    result = value(_case({"hh.prepaid_income_tax": "-1"}), "balance")
    assert result.status == Status.UNSUPPORTED
    assert result.refusal is not None
    assert result.refusal.code == "negative_amount"


def test_each_kind_of_withheld_income_tax_is_rounded_up_to_full_euros() -> None:
    facts = {
        "tp.a.capital_tax_withheld": "10.01",
        "tp.a.capital_tariff_tax_withheld": "20.02",
        "tp.a.abroad_tax_withheld": "5.50",
        "tp.a.capital_soli_withheld": "0.55",
    }
    case = _case(facts)
    # Capital gains tax 30.03 -> 31, tax under § 50a 5.50 -> 6.
    assert euro(case, "withheld_income_tax") == Decimal("37")
    assert euro(case, "withheld_solidarity") == Decimal("0.55")
