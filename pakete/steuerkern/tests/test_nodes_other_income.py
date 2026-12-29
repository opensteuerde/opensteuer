"""Anlage SO (§ 22 Nr. 3, § 23), Anlage R pensions, § 24a relief (synthetic)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from builders import euro, person, salaried, status, with_carryforwards
from steuerkern.model import Claim

WAIVER = Claim(kind="waive_loss_carryback")


def _so(**facts: object):
    return person(facts={f"tp.a.{key}": val for key, val in facts.items()})


# --- § 22 Nr. 3 ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        ("255.99", 0),  # below 256: not taxable (Freigrenze)
        ("256", 256),  # at the limit: "weniger als 256" is not met, taxable in full
        ("1000", 1000),  # above: taxable in full, no allowance
    ],
)
def test_services_freigrenze(result: str, expected: int) -> None:
    assert euro(_so(services_22_3=result), "services_income", "a") == expected


def test_services_loss_needs_waiver_and_goes_to_pot() -> None:
    assert status(_so(services_22_3="-100"), "services_income", "a") == "unsupported"
    assessment = _so(services_22_3="-100").model_copy(update={"claims": (WAIVER,)})
    assert euro(assessment, "services_income", "a") == 0
    assert euro(assessment, "services_closing", "a") == 100  # pot 0 + loss 100


def test_services_opening_pot_with_income_is_not_supported() -> None:
    assessment = with_carryforwards(_so(services_22_3="500"), ("a", "other_services_22_3", 200))
    assert status(assessment, "services_income", "a") == "unsupported"


def test_services_opening_pot_stays_when_there_is_no_income() -> None:
    assessment = with_carryforwards(_so(), ("a", "other_services_22_3", 200))
    assert euro(assessment, "services_closing", "a") == 200


# --- § 23 ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("gains", "losses", "expected"),
    [
        ("1500", "400", 1100),  # net 1,100 >= 1,000: taxable in full
        ("1000", "1", 0),  # net 999 < 1,000: free
        ("1000", "0", 1000),  # net 1,000 is not below the limit: taxable
        ("500", "900", 0),  # net loss: nothing taxable
    ],
)
def test_private_sales_freigrenze(gains: str, losses: str, expected: int) -> None:
    assessment = _so(private_sales_gains=gains, private_sales_losses=losses).model_copy(
        update={"claims": (WAIVER,)}
    )
    assert euro(assessment, "private_sales_income", "a") == expected


def test_crypto_gain_above_the_limit_is_fully_taxable() -> None:
    # One crypto gain of 3,000 within the holding period: 3,000 enter the sum of income.
    assert euro(_so(private_sales_gains="3000"), "other_income", "a") == 3000


def test_private_sales_net_loss_goes_to_pot() -> None:
    assessment = with_carryforwards(
        _so(private_sales_gains="500", private_sales_losses="900"), ("a", "private_sales_23", 100)
    ).model_copy(update={"claims": (WAIVER,)})
    assert euro(assessment, "private_sales_closing", "a") == 500  # 100 + (900 - 500)


def test_private_sales_pot_is_used_above_the_limit() -> None:
    # Net 1,100, pot 300: 800 taxable, pot 0.
    assessment = with_carryforwards(_so(private_sales_gains="1100"), ("a", "private_sales_23", 300))
    assert euro(assessment, "private_sales_income", "a") == 800
    assert euro(assessment, "private_sales_closing", "a") == 0


def test_private_sales_pot_stays_below_the_limit() -> None:
    assessment = with_carryforwards(_so(private_sales_gains="900"), ("a", "private_sales_23", 300))
    assert euro(assessment, "private_sales_income", "a") == 0
    assert euro(assessment, "private_sales_closing", "a") == 300


def test_negative_private_sales_input_is_not_supported() -> None:
    assert status(_so(private_sales_gains="-5"), "private_sales_income", "a") == "unsupported"


# --- pensions -----------------------------------------------------------------------------------


def _pension(**facts: object):
    merged = {f"src.p1.{key}": val for key, val in facts.items()}
    return person(other_sources=(("p1", "a", "pension"),), facts=merged, birth="1955-03-03")


def test_statutory_pension_from_earlier_year_uses_fixed_exempt_part() -> None:
    # Start 2020: 80 %. Reference annual (2021) 10,000 -> exempt 10,000 - 8,000 = 2,000.
    # 2026 annual 12,000 -> taxable 10,000; less 102 lump sum = 9,898.
    assessment = _pension(
        pension_kind="statutory",
        pension_annual="12000",
        pension_start_year=2020,
        pension_reference_annual="10000",
    )
    assert euro(assessment, "pension_taxable_part", "p1") == 10000
    assert euro(assessment, "pension_income", "a") == 9898


def test_statutory_pension_starting_in_the_year() -> None:
    # Start 2026: 84 % of 6,000 = 5,040; less 102 = 4,938.
    assessment = _pension(pension_kind="statutory", pension_annual="6000", pension_start_year=2026)
    assert euro(assessment, "pension_income", "a") == 4938


def test_statutory_pension_start_before_2006_uses_the_first_row() -> None:
    # Start 1998 counts as "bis 2005": 50 %. Reference 12,000 -> exempt 6,000; annual 12,600 -> 6,600.
    assessment = _pension(
        pension_kind="statutory",
        pension_annual="12600",
        pension_start_year=1998,
        pension_reference_annual="12000",
    )
    assert euro(assessment, "pension_taxable_part", "p1") == 6600


def test_exempt_amount_from_the_notice_replaces_the_computation() -> None:
    assessment = _pension(
        pension_kind="statutory",
        pension_annual="12000",
        pension_start_year=2020,
        pension_exempt_amount="2100",
    )
    assert euro(assessment, "pension_taxable_part", "p1") == 9900


def test_missing_reference_amount_is_incomplete() -> None:
    assessment = _pension(pension_kind="statutory", pension_annual="12000", pension_start_year=2020)
    assert status(assessment, "pension_income", "a") == "incomplete"


def test_annuity_uses_the_yield_share_by_age() -> None:
    # Age 65 at the start: 18 % of 5,000 = 900; less 102 = 798.
    assessment = _pension(pension_kind="annuity", pension_annual="5000", pension_start_age=65)
    assert euro(assessment, "pension_income", "a") == 798


def test_annuity_age_between_table_rows() -> None:
    # Age 66 is in the row "65" (65 to 66 years): 18 %. Age 67: 17 %.
    for age, share in ((66, 900), (67, 850)):
        assessment = _pension(pension_kind="annuity", pension_annual="5000", pension_start_age=age)
        assert euro(assessment, "pension_taxable_part", "p1") == share


def test_lump_sum_is_at_most_the_taxable_part() -> None:
    # Age 65: 18 % of 400 = 72, below the lump sum 102 -> income 0.
    assessment = _pension(pension_kind="annuity", pension_annual="400", pension_start_age=65)
    assert euro(assessment, "pension_income", "a") == 0


@pytest.mark.parametrize(
    "facts",
    [
        {"pension_kind": "statutory", "pension_annual": "1", "pension_start_year": 2030},
        {"pension_kind": "civil_service", "pension_annual": "1"},
    ],
)
def test_unsupported_pensions(facts: dict[str, object]) -> None:
    assert status(_pension(**facts), "pension_income", "a") == "unsupported"


# --- § 24a --------------------------------------------------------------------------------------


def test_old_age_relief_boundary_at_the_cap() -> None:
    # Born 1962-01-01: the 64th year ended 2025-12-31, first year 2026: 12.8 %, max 608.
    # 12.8 % of 40,000 = 5,120 -> cap 608. Born 1962-01-02: no relief in 2026.
    assert euro(salaried(40000, facts={"tp.a.birth_date": "1962-01-01"}), "old_age_relief", "a") == 608
    assert euro(salaried(40000, facts={"tp.a.birth_date": "1962-01-02"}), "old_age_relief", "a") == 0


def test_old_age_relief_percent_below_the_cap() -> None:
    # Born 1950-06-01: 64th year completed 2014, first year 2015: 24.0 %, max 1,140.
    # 24 % of 3,000 wages = 720.
    assert euro(salaried(3000, facts={"tp.a.birth_date": "1950-06-01"}), "old_age_relief", "a") == 720


def test_old_age_relief_counts_private_sales_but_not_pensions() -> None:
    # 24 % of private sales 3,000 = 720; a pension adds nothing.
    assessment = person(
        birth="1950-06-01",
        other_sources=(("p1", "a", "pension"),),
        facts={
            "tp.a.private_sales_gains": "3000",
            "src.p1.pension_kind": "annuity",
            "src.p1.pension_annual": "20000",
            "src.p1.pension_start_age": 65,
        },
    )
    assert euro(assessment, "old_age_relief", "a") == 720


def test_old_age_relief_is_in_total_income() -> None:
    # Wages 40,000 - 1,230 = 38,770 less relief 608 = 38,162.
    assessment = salaried(40000, facts={"tp.a.birth_date": "1962-01-01"})
    assert euro(assessment, "total_income") == 38162


def test_private_sales_freigrenze_is_judged_before_the_pot() -> None:
    # Net 1,000.01 >= 1,000: taxable; pot 500 is then used: 500.01 taxable, pot 0.
    assessment = with_carryforwards(_so(private_sales_gains="1000.01"), ("a", "private_sales_23", 500))
    assert euro(assessment, "private_sales_income", "a") == Decimal("500.01")
    assert euro(assessment, "private_sales_closing", "a") == 0
