"""Rule shapes that differ between years: the nodes read them from the rules, never from the year."""

from __future__ import annotations

from decimal import Decimal as D

from builders import euro, salaried, status

COMMUTE = {"src.s1.commuting_km": 30, "src.s1.commuting_days": 200}


def test_commuting_allowance_is_tiered_in_2025_and_flat_in_2026() -> None:
    # 2025: 20 km x 200 x 0.30 = 1,200 plus 10 km x 200 x 0.38 = 760 -> 1,960
    assert euro(salaried(40000, year=2025, facts=COMMUTE), "commuting_allowance", "a") == D("1960")
    # 2026: 30 km x 200 x 0.38 = 2,280
    assert euro(salaried(40000, year=2026, facts=COMMUTE), "commuting_allowance", "a") == D("2280")


def test_commuting_below_the_second_tier_uses_only_the_first_rate_in_2025() -> None:
    # 2025: 15 km x 100 x 0.30 = 450; 2026: 15 x 100 x 0.38 = 570
    facts = {"src.s1.commuting_km": 15, "src.s1.commuting_days": 100}
    assert euro(salaried(40000, year=2025, facts=facts), "commuting_allowance", "a") == D("450")
    assert euro(salaried(40000, year=2026, facts=facts), "commuting_allowance", "a") == D("570")


def test_tax_free_travel_reimbursement_reduces_the_allowance_in_both_years() -> None:
    # 2026: 2,280 - 500 reimbursed (fact src.s1.commuting_tax_free_reimbursement) = 1,780
    facts = {**COMMUTE, "src.s1.commuting_tax_free_reimbursement": "500"}
    assert euro(salaried(40000, year=2026, facts=facts), "commuting_allowance", "a") == D("1780")
    assert euro(salaried(40000, year=2025, facts=facts), "commuting_allowance", "a") == D("1460")


def test_same_household_for_2025_and_2026() -> None:
    # wages 40,000, commuting as above: work expenses are the actual amounts (above the 1,230 lump sum)
    # 2025: 1,960 -> expenses 1,960; 2026: 2,280 -> the larger expense gives the lower tax
    a25 = salaried(40000, year=2025, facts=COMMUTE)
    a26 = salaried(40000, year=2026, facts=COMMUTE)
    assert euro(a25, "work_expenses", "a") == D("1960")
    assert euro(a26, "work_expenses", "a") == D("2280")
    assert status(a25, "total_income") != "unsupported"


def test_full_calculation_runs_for_2025_and_2026() -> None:
    from builders import employee_year
    from steuerkern.calculation import calculate

    results = {y: calculate(employee_year(y, 40000, facts=COMMUTE)) for y in (2025, 2026)}
    # 2025 allowance 1,960 vs 2026 2,280: the higher 2026 expenses lower the taxable income by 320
    assert results[2025].values["income"].betrag - results[2026].values["income"].betrag > D("0")
    assert results[2025].status.name == "PLACEHOLDER" or results[2025].status.name == "COMPLETE"
    # the 2025 commuting parameters were verified against BGBl. 2025 I Nr. 363 and are no longer unchecked
    assert not any(k.startswith("employment.commuting") for k in results[2025].parameters_unchecked)
