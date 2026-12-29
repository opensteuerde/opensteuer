"""E3d: pensions of every kind, Versorgungsbezuege, civil servants and Riester (synthetic, hand-computed).

Every expected value is worked out in the comment of its test from the statute and the rule files.
No real data is used.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from builders import (
    build,
    child_facts,
    couple,
    euro,
    link_fact,
    person,
    salaried,
    single,
    single_parent,
    status,
)

D = Decimal


def _pension(year: int = 2026, **facts: object):
    merged = {f"src.p1.{key}": val for key, val in facts.items()}
    return person(other_sources=(("p1", "a", "pension"),), facts=merged, birth="1955-03-03", year=year)


# --- statutory pensions: follow-up, adjustment, year 2025
# -----------------------------------------------------


def test_follow_up_pension_uses_the_earlier_start_year_for_the_percentage() -> None:
    # Start 2024, earlier pensions ran 6 years: percentage of 2018 (76 %). Reference 10,000: exempt 2,400;
    # annual 10,400 -> taxable 8,000. Without the follow-up flag 2024 (83 %) would give exempt 1,700 -> 8,700.
    base = {
        "pension_kind": "statutory",
        "pension_annual": "10400",
        "pension_start_year": 2024,
        "pension_reference_annual": "10000",
    }
    follow = _pension(**base, pension_follow_up=True, pension_previous_years=6)
    assert euro(follow, "pension_taxable_part", "p1") == 8000
    assert euro(_pension(**base), "pension_taxable_part", "p1") == 8700


def test_follow_up_pension_is_not_below_the_first_row() -> None:
    # 2024 - 30 = 1994 -> row 2005 (50 %): reference 10,000 -> exempt 5,000; annual 10,000 -> taxable 5,000.
    follow = _pension(
        pension_kind="statutory",
        pension_annual="10000",
        pension_start_year=2024,
        pension_reference_annual="10000",
        pension_follow_up=True,
        pension_previous_years=30,
    )
    assert euro(follow, "pension_taxable_part", "p1") == 5000


def test_follow_up_without_the_previous_years_is_incomplete() -> None:
    follow = _pension(
        pension_kind="statutory",
        pension_annual="1",
        pension_start_year=2020,
        pension_reference_annual="1",
        pension_follow_up=True,
    )
    assert status(follow, "pension_taxable_part", "p1") == "incomplete"


def test_changed_annual_amount_changes_the_exempt_part_in_the_same_ratio() -> None:
    # Start 2020 (80 %), reference 10,000 -> exempt 2,000. The annual amount changes to 12,000 (not a regular
    # adjustment): exempt part 2,000 x 12,000 / 10,000 = 2,400; annual 12,000 -> taxable 9,600.
    assessment = _pension(
        pension_kind="statutory",
        pension_annual="12000",
        pension_start_year=2020,
        pension_reference_annual="10000",
        pension_changed_annual="12000",
    )
    assert euro(assessment, "pension_taxable_part", "p1") == 9600


def test_back_payment_is_part_of_the_annual_amount_and_the_exempt_part_stays() -> None:
    # Start 2020 (80 %), regular annual amount 10,000 -> exempt 2,000. A back payment of 3,000 for earlier
    # months raises the amount received to 13,000; the exempt part stays: taxable 11,000.
    assessment = _pension(
        pension_kind="statutory",
        pension_annual="13000",
        pension_start_year=2020,
        pension_reference_annual="10000",
    )
    assert euro(assessment, "pension_taxable_part", "p1") == 11000


def test_statutory_pension_in_2025_uses_the_2025_percentage() -> None:
    # Start 2025 (83.5 %): 6,000 x 83.5 % = 5,010; minus the lump sum 102 = 4,908.
    assessment = _pension(year=2025, pension_kind="statutory", pension_annual="6000", pension_start_year=2025)
    assert euro(assessment, "pension_taxable_part", "p1") == 5010
    assert euro(assessment, "pension_income", "a") == 4908


# --- abgekuerzte Leibrenten (§ 55 Abs. 2 EStDV)
# -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("age", "term", "annual", "expected"),
    [
        (50, 10, "6000", "720"),  # term 10: 12 % (age limit 75)
        (74, 10, "6000", "720"),  # still below the age limit
        (75, 10, "6000", "660"),  # age 75 -> lifetime table: 75 = 11 %
        (76, 10, "6000", "600"),  # age 76 -> lifetime table: 76 to 77 = 10 %
        (30, 14, "1000", "160"),  # terms 14 and 15 share one row: 16 %
        (30, 15, "1000", "160"),
        (30, 16, "1000", "180"),  # next row (16 and 17): 18 %
        (40, 1, "1000", "0"),  # term 1: 0 %
        (40, 2, "1000", "10"),  # term 2: 1 %
        (40, 3, "1000", "20"),  # term 3: 2 %, age limit 97
        (97, 3, "1000", "10"),  # age 97 -> lifetime table: 1 %
        (40, 79, "1000", "380"),  # term 77 to 79: 2 % from age 2 on, so age 40 uses the lifetime table: 38 %
        (40, 80, "1000", "380"),  # term 80 and more: always the lifetime table (39 to 40 = 38 %)
    ],
)
def test_temporary_pension_yield_share(age: int, term: int, annual: str, expected: str) -> None:
    assessment = _pension(
        pension_kind="temporary", pension_annual=annual, pension_start_age=age, pension_term_years=term
    )
    assert euro(assessment, "pension_taxable_part", "p1") == D(expected)


def test_temporary_pension_without_a_term_is_incomplete() -> None:
    assessment = _pension(pension_kind="temporary", pension_annual="1000", pension_start_age=50)
    assert status(assessment, "pension_taxable_part", "p1") == "incomplete"


# --- payouts of § 22 Nr. 5
# -------------------------------------------------------------------------------------


def test_payout_notice_lines() -> None:
    # Notice with 5,500 paid: 3,000 fully taxable; 2,000 lifelong pension from unfunded contributions
    # at age 66
    # (table: 65 to 66 = 18 %) = 360; difference 500 as stated. Taxable 3,000 + 360 + 500 = 3,860.
    assessment = _pension(
        pension_kind="payout",
        pension_annual="5500",
        pension_payout_full="3000",
        pension_payout_life_annuity="2000",
        pension_start_age=66,
        pension_payout_difference="500",
    )
    assert euro(assessment, "pension_taxable_part", "p1") == 3860


def test_payout_with_only_fully_taxable_benefit_needs_no_age() -> None:
    assessment = _pension(pension_kind="payout", pension_annual="1200", pension_payout_full="1200")
    assert euro(assessment, "pension_taxable_part", "p1") == 1200


def test_payout_lines_above_the_payments_are_unsupported() -> None:
    assessment = _pension(pension_kind="payout", pension_annual="1000", pension_payout_full="1500")
    assert status(assessment, "pension_taxable_part", "p1") == "unsupported"


def test_lump_sum_of_102_is_shared_by_all_pension_sources_of_a_person() -> None:
    # Payout 1,000 + annuity (age 65: 18 % of 1,000 = 180): 1,180 - 102 once = 1,078.
    assessment = build(
        other_sources=(("p1", "a", "pension"), ("p2", "a", "pension")),
        facts={
            "tp.a.birth_date": "1955-03-03",
            "src.p1.pension_kind": "payout",
            "src.p1.pension_annual": "1000",
            "src.p1.pension_payout_full": "1000",
            "src.p2.pension_kind": "annuity",
            "src.p2.pension_annual": "1000",
            "src.p2.pension_start_age": 65,
        },
    )
    assert euro(assessment, "pension_income", "a") == 1078


# --- Versorgungsbezuege (§ 19 Abs. 2)
# ----------------------------------------------------------------------------


def _benefit(gross: str, start: int, base: str, gap: int = 0):
    facts = {
        "src.s1.service_pension_gross": gross,
        "src.s1.service_pension_start_year": start,
        "src.s1.service_pension_base": base,
        "src.s1.service_pension_gap_months": gap,
    }
    return salaried(gross, facts=facts)


@pytest.mark.parametrize(
    ("gross", "start", "base", "gap", "relief", "income"),
    [
        # Start 2020: 16.0 %, max 1,200, Zuschlag 360. 16 % of 36,000 = 5,760 -> 1,200; Zuschlag 360;
        # relief 1,560; 36,000 - 1,560 - 102 = 34,338.
        ("36000", 2020, "36000", 0, "1560", "34338"),
        # Start 2026: 12.8 %, max 960, Zuschlag 288. 12.8 % of 24,000 = 3,072 -> 960; relief 1,248;
        # 24,000 - 1,248 - 102 = 22,650.
        ("24000", 2026, "24000", 0, "1248", "22650"),
        # Start 2026 in April: 3 months without payment, 9/12 of 960 = 720 and of 288 = 216 -> 936;
        # gross 18,000 - 936 - 102 = 16,962.
        ("18000", 2026, "24000", 3, "936", "16962"),
        # Start 2020, base 2,000: 16 % = 320 (below the maximum); Zuschlag min(360, 2,000 - 320) = 360;
        # relief 680; 2,000 - 680 - 102 = 1,218.
        ("2000", 2020, "2000", 0, "680", "1218"),
        # Base 400: 16 % = 64; Zuschlag limited to 400 - 64 = 336; relief 400 = the whole gross; income 0.
        ("400", 2020, "400", 0, "400", "0"),
        # Start 1998 uses the row "bis 2005": 40 %, max 3,000, Zuschlag 900. 40 % of 12,000 = 4,800 -> 3,000;
        # relief 3,900; 12,000 - 3,900 - 102 = 7,998.
        ("12000", 1998, "12000", 0, "3900", "7998"),
    ],
)
def test_service_pension_relief_and_income(
    gross: str, start: int, base: str, gap: int, relief: str, income: str
) -> None:
    assessment = _benefit(gross, start, base, gap)
    assert euro(assessment, "service_pension_relief", "a") == D(relief)
    assert euro(assessment, "service_pension_income", "a") == D(income)


def test_service_pension_in_2025_uses_the_2025_row() -> None:
    # Start 2025: 13.2 %, max 990, Zuschlag 297. Base 24,000: 13.2 % = 3,168 -> 990; relief 1,287.
    facts = {
        "src.s1.service_pension_gross": "24000",
        "src.s1.service_pension_start_year": 2025,
        "src.s1.service_pension_base": "24000",
    }
    assessment = salaried(24000, facts=facts, year=2025)
    assert euro(assessment, "service_pension_relief", "a") == 1287


def test_several_benefits_use_the_maximum_and_zuschlag_of_the_first() -> None:
    # A started 2010 (32.0 %, max 2,400, Zuschlag 720), base 12,000: 3,840. B started 2020 (16.0 %), base
    # 6,000: 960. Together 4,800, limited to the maximum of the first benefit 2,400. Zuschlag 720 (Satz 6).
    assessment = build(
        sources=(("s1", "a"), ("s2", "a")),
        facts={
            "tp.a.birth_date": "1950-01-01",
            "src.s1.gross_wage": "12000",
            "src.s1.service_pension_gross": "12000",
            "src.s1.service_pension_start_year": 2010,
            "src.s1.service_pension_base": "12000",
            "src.s2.gross_wage": "6000",
            "src.s2.service_pension_gross": "6000",
            "src.s2.service_pension_start_year": 2020,
            "src.s2.service_pension_base": "6000",
        },
    )
    assert euro(assessment, "service_pension_relief", "a") == 3120
    assert euro(assessment, "service_pension_income", "a") == 14778  # 18,000 - 3,120 - 102


def test_wages_and_benefits_in_one_certificate_are_separated() -> None:
    # Gross 50,000 of which 20,000 Versorgungsbezuege (start 2020, base 18,000: 16 % = 2,880 -> 1,200,
    # Zuschlag 360; relief 1,560). Wages 30,000 - 1,230 = 28,770. Benefits 20,000 - 1,560 - 102 = 18,338.
    facts = {
        "src.s1.service_pension_gross": "20000",
        "src.s1.service_pension_start_year": 2020,
        "src.s1.service_pension_base": "18000",
    }
    assessment = salaried(50000, facts=facts)
    assert euro(assessment, "wages", "a") == 30000
    assert euro(assessment, "work_expenses", "a") == 1230
    assert euro(assessment, "service_pension_income", "a") == 18338
    assert euro(assessment, "employment_income", "a") == 47108


def test_benefits_are_no_basis_of_the_old_age_relief() -> None:
    # Born 1950: 24.0 % (max 1,140) of the wages only. Wages 3,000 -> 720; the pension of 20,000 does
    # not count.
    facts = {
        "tp.a.birth_date": "1950-06-01",
        "src.s1.service_pension_gross": "20000",
        "src.s1.service_pension_start_year": 2020,
        "src.s1.service_pension_base": "18000",
    }
    assert euro(salaried(23000, facts=facts), "old_age_relief", "a") == 720


def _payout(prefix: str = "p", **extra: object) -> dict[str, object]:
    values = {"kind": "payout", "annual": "9000", "payout_full": "3000", "payout_difference": "1000", **extra}
    return {f"src.{prefix}.pension_{key}": value for key, value in values.items()}


def _relief(year: int, birth: str, facts: dict[str, object], *pensions: str) -> Decimal:
    sources = tuple((p, "a", "pension") for p in pensions)
    case = build(year=year, other_sources=sources, facts={"tp.a.birth_date": birth, **facts})
    return euro(case, "old_age_relief", "a")


@pytest.mark.parametrize(
    ("year", "birth", "expected"),
    [
        # First year 2020: 16 % of 3,000 + 1,000 - 102 = 3,898: 623.68, rounded up 624.
        (2025, "1955-01-11", 624),
        (2026, "1955-01-11", 624),
        # The first year is the year itself. 2025: 13.2 % of 3,898 = 514.536 -> 515,
        # 2026: 12.8 % = 498.944 -> 499.
        (2025, "1960-06-01", 515),
        (2026, "1961-06-01", 499),
    ],
)
def test_payouts_taxed_in_full_count_for_the_age_relief(year: int, birth: str, expected: int) -> None:
    assert _relief(year, birth, _payout(), "p") == expected


@pytest.mark.parametrize("year", [2025, 2026])
def test_the_lump_sum_goes_to_the_leibrenten_first(year: int) -> None:
    born = "1955-01-11"
    # Lifelong part 2,000 x 18 % (66 at the start) = 360 is left out and takes the 102: 16 % of 4,000 = 640.
    life = _payout(payout_life_annuity="2000", start_age=66)
    assert _relief(year, born, life, "p") == 640
    # Lifelong part 300 x 18 % = 54 takes 54, the other 48 reduce the rest: 16 % of 3,952 = 632.32 -> 633.
    assert _relief(year, born, {**life, "src.p.pension_payout_life_annuity": "300"}, "p") == 633
    # Costs of 500 belong to the payout: 16 % of 3,500 = 560.
    assert _relief(year, born, {**life, "src.p.pension_costs": "500"}, "p") == 560


@pytest.mark.parametrize("year", [2025, 2026])
def test_pensions_that_the_law_leaves_out_give_no_age_relief(year: int) -> None:
    statutory = {"start_year": 2020, "reference_annual": "8000", "payout_full": "0", "payout_difference": "0"}
    fund = {"start_year": 2020, "fund_base": "9000", "payout_full": "0", "payout_difference": "0"}
    for facts in (
        _payout(kind="statutory", **statutory),
        _payout(kind="payout_share", **statutory),
        _payout(kind="payout_fund", **fund),
        _payout(kind="annuity", start_age=65),
    ):
        assert _relief(year, "1955-01-11", facts, "p") == 0


@pytest.mark.parametrize(
    ("method", "expected"),
    # 16 % of 3,898 as above; an exempt pension is no income in Germany.
    [("only_germany", 624), ("credit", 624), ("exempt", 0)],
)
def test_foreign_occupational_pension_and_the_age_relief(method: str, expected: int) -> None:
    abroad = {
        "abroad": True,
        "abroad_state": "Schweiz",
        "abroad_method": method,
        "abroad_tax_paid": "100",
        "abroad_insurance": False,
        "abroad_lump_sum": False,
    }
    assert _relief(2025, "1955-01-11", _payout(**abroad), "p") == expected


@pytest.mark.parametrize(
    "facts",
    [
        {"src.s1.service_pension_gross": "30000"},  # more than the gross wage 20,000
        {"src.s1.service_pension_gross": "-1"},
        {"src.s1.service_pension_gross": "100", "src.s1.service_pension_start_year": 2027},
    ],
)
def test_service_pension_unsupported_inputs(facts: dict[str, object]) -> None:
    merged = {"src.s1.service_pension_base": "100", **facts}
    assert status(salaried(20000, facts=merged), "service_pension_income", "a") == "unsupported"


def test_service_pension_without_the_start_year_is_incomplete() -> None:
    facts = {"src.s1.service_pension_gross": "100", "src.s1.service_pension_base": "100"}
    assert status(salaried(20000, facts=facts), "service_pension_income", "a") == "incomplete"


# --- Riester (§ 10a, §§ 79 to 86)
# ------------------------------------------------------------------------------


def _riester(contributions: str, prior: str, wage: int = 40000, **more: object):
    facts = {
        "tp.a.riester_status": "direct",
        "tp.a.riester_contributions": contributions,
        "tp.a.riester_prior_year_income": prior,
        **more,
    }
    return salaried(wage, facts=facts)


def test_riester_basic_allowance_with_the_minimum_contribution_met() -> None:
    # Minimum: 4 % of 40,000 = 1,600 - 175 = 1,425; paid 1,425 -> full basic allowance 175.
    assert euro(_riester("1425", "40000"), "riester_allowance", "a") == 175


def test_riester_allowance_is_cut_in_the_ratio_to_the_minimum_contribution() -> None:
    # Paid 712.50 of 1,425: half -> 87.50.
    assert euro(_riester("712.50", "40000"), "riester_allowance", "a") == D("87.50")


def test_riester_minimum_is_at_least_the_floor_of_60() -> None:
    # 4 % of 1,000 = 40 - 175 < 60: minimum 60. Paid 30 -> half of 175 = 87.50; paid 60 -> full.
    assert euro(_riester("30", "1000"), "riester_allowance", "a") == D("87.50")
    assert euro(_riester("60", "1000"), "riester_allowance", "a") == 175


def test_riester_minimum_is_limited_by_the_maximum_deduction() -> None:
    # 4 % of 200,000 = 8,000 -> 2,100 - 175 = 1,925 is the minimum: paid 1,925 gets the full allowance;
    # paid 1,924 gets 175 x 1,924 / 1,925 = 174.9090... cut to the cent: 174.90.
    assert euro(_riester("1925", "200000"), "riester_allowance", "a") == 175
    assert euro(_riester("1924", "200000"), "riester_allowance", "a") == D("174.90")


def test_riester_child_allowances_by_birth_year() -> None:
    # Child k1 born 2007 (185), k2 born 2008 (300), k3 born 2012 without child benefit (0), k4 not paid
    # through the contract. Allowance 175 + 185 + 300 = 660. Minimum: 4 % of 60,000 = 2,400 -> 2,100 -
    # 660 = 1,440.
    facts = {
        "tp.a.riester_status": "direct",
        "tp.a.riester_contributions": "1440",
        "tp.a.riester_prior_year_income": "60000",
        "tp.a.single_parent_months": 0,
        **child_facts("k1", "2007-12-31"),
        **child_facts("k2", "2008-01-01"),
        **child_facts("k3", "2012-05-05", child_benefit_months=0),
        **child_facts("k4", "2015-05-05"),
        **link_fact("k1", "a", riester_child_allowance=True),
        **link_fact("k2", "a", riester_child_allowance=True),
        **link_fact("k3", "a", riester_child_allowance=True),
        **link_fact("k4", "a", riester_child_allowance=False),
    }
    assessment = salaried(
        50000,
        facts=facts,
        children=("k1", "k2", "k3", "k4"),
        links=(("k1", "a", "own"), ("k2", "a", "own"), ("k3", "a", "own"), ("k4", "a", "own")),
    )
    assert euro(assessment, "riester_allowance", "a") == 660


@pytest.mark.parametrize(
    ("birth", "expected"),
    [
        ("2001-01-02", "375"),  # 25th year not completed on 1 January 2026: bonus 200
        ("2001-01-01", "175"),  # 25th year completed at the end of 31 December 2025: no bonus
        ("2005-06-01", "375"),
    ],
)
def test_riester_youth_bonus_age_limit(birth: str, expected: str) -> None:
    facts = {"tp.a.birth_date": birth, "tp.a.riester_youth_bonus_open": True}
    assert euro(_riester("1925", "30000", **facts), "riester_allowance", "a") == D(expected)


def test_riester_youth_bonus_needs_the_claim_and_is_no_part_of_the_deduction() -> None:
    # Allowance with bonus 375, but the deduction counts contributions plus 175: 2,175 -> maximum 2,100.
    young = {"tp.a.birth_date": "2005-06-01", "tp.a.riester_youth_bonus_open": True}
    assessment = _riester("2000", "30000", **young)
    assert euro(assessment, "riester_allowance", "a") == 375
    assert euro(assessment, "riester_deduction_claim") == 2100
    # Without the claim there is no bonus.
    no_bonus = _riester("1025", "30000", **{"tp.a.birth_date": "2005-06-01"})  # minimum 1,200 - 175 = 1,025
    assert euro(no_bonus, "riester_allowance", "a") == 175
    assert euro(no_bonus, "riester_deduction_claim") == 1200


def test_riester_without_status_has_no_allowance_and_no_deduction() -> None:
    assessment = salaried(40000, facts={"tp.a.riester_contributions": "2000"})
    assert euro(assessment, "riester_allowance", "a") == 0
    assert euro(assessment, "riester_deduction_claim") == 0


def test_riester_both_spouses_direct_have_separate_maxima() -> None:
    # a: prior 60,000 -> minimum 2,100 - 175 = 1,925, paid 2,000 -> allowance 175, claim min(2,100,
    # 2,175) = 2,100.
    # b: prior 20,000 -> 800 - 175 = 625, paid 500 -> allowance 175 x 500 / 625 = 140; claim 500 + 140 = 640.
    assessment = couple(
        40000,
        40000,
        facts={
            "tp.a.riester_status": "direct",
            "tp.a.riester_contributions": "2000",
            "tp.a.riester_prior_year_income": "60000",
            "tp.b.riester_status": "direct",
            "tp.b.riester_contributions": "500",
            "tp.b.riester_prior_year_income": "20000",
        },
    )
    assert euro(assessment, "riester_allowance", "a") == 175
    assert euro(assessment, "riester_allowance", "b") == 140
    assert euro(assessment, "riester_deduction_claim") == 2740


def _spouse_case(a_contributions: str, b_contributions: str = "100"):
    # a is entitled directly, b through a (own contract). Child k (born 2012, child benefit) is paid to b.
    facts = {
        "tp.a.riester_status": "direct",
        "tp.a.riester_contributions": a_contributions,
        "tp.a.riester_prior_year_income": "40000",
        "tp.b.riester_status": "indirect",
        "tp.b.riester_contributions": b_contributions,
        **child_facts("k", "2012-03-04"),
        **link_fact("k", "b", riester_child_allowance=True),
    }
    return couple(40000, 0, facts=facts, children=("k",), links=(("k", "b", "own"),))


def test_riester_indirectly_entitled_spouse_gets_the_allowance_and_one_deduction() -> None:
    # Allowances: a 175, b 175 + 300 (born 2012) = 475; together 650. Minimum of a: 1,600 - 650 = 950
    # (paid 950).
    # Claim: contributions 950 + 100 plus allowances 650 = 1,700, below the maximum 2,100 + 60 = 2,160.
    assessment = _spouse_case("950")
    assert euro(assessment, "riester_allowance", "a") == 175
    assert euro(assessment, "riester_allowance", "b") == 475
    assert euro(assessment, "riester_deduction_claim") == 1700


def test_riester_deduction_of_spouses_is_limited_to_the_maximum_plus_60() -> None:
    # a pays 2,000, b 300: 2,300 + allowances 650 = 2,950 > 2,100 + 60 -> 2,160.
    assert euro(_spouse_case("2000", "300"), "riester_deduction_claim") == 2160


def test_riester_spouse_below_the_minimum_contribution_of_60_has_no_allowance() -> None:
    # b pays 59: no entitlement (§ 79 Satz 2 Nr. 4), also the child allowance of b is lost. Minimum of a:
    # 1,600 - 175 = 1,425; claim 1,425 + 175 = 1,600.
    assessment = _spouse_case("1425", "59")
    assert euro(assessment, "riester_allowance", "b") == 0
    assert euro(assessment, "riester_deduction_claim") == 1600


def test_riester_indirect_spouse_with_a_spouse_below_the_minimum_is_unsupported() -> None:
    assert status(_spouse_case("949"), "riester_allowance", "b") == "unsupported"


def test_riester_indirect_status_needs_joint_assessment() -> None:
    facts = {"tp.a.riester_status": "indirect", "tp.a.riester_contributions": "100"}
    assert status(salaried(40000, facts=facts), "riester_allowance", "a") == "unsupported"


def test_riester_direct_status_without_prior_income_is_incomplete() -> None:
    facts = {"tp.a.riester_status": "direct", "tp.a.riester_contributions": "100"}
    assert status(salaried(40000, facts=facts), "riester_allowance", "a") == "incomplete"


def test_riester_comparison_deduction_wins() -> None:
    # Taxable income without Riester 30,000 (tariff 4,217). Claim 2,100 (contributions 1,925 + allowance 175)
    # -> 27,900, tariff 3,632: saving 585 > 175 -> the deduction applies and the allowance is added.
    facts = {
        "tp.a.riester_status": "direct",
        "tp.a.riester_contributions": "1925",
        "tp.a.riester_prior_year_income": "30000",
    }
    assessment = single(30000, facts=facts)
    assert euro(assessment, "riester_deduction") == 2100
    assert euro(assessment, "riester_allowance_addition") == 175
    assert euro(assessment, "taxable_income") == 27900
    assert euro(assessment, "tariff_tax") == 3632
    assert euro(assessment, "assessed_income_tax") == 3807  # 3,632 + 175


def test_riester_comparison_allowance_wins() -> None:
    # Taxable income without Riester 13,000 (tariff 95); with the claim 10,900 (tariff 0): saving 95 < 175 ->
    # no deduction, no addition; the allowance is paid to the contract only.
    facts = {
        "tp.a.riester_status": "direct",
        "tp.a.riester_contributions": "1925",
        "tp.a.riester_prior_year_income": "30000",
    }
    assessment = single(13000, facts=facts)
    assert euro(assessment, "riester_deduction") == 0
    assert euro(assessment, "riester_allowance_addition") == 0
    assert euro(assessment, "taxable_income") == 13000
    assert euro(assessment, "assessed_income_tax") == 95
    assert euro(assessment, "riester_allowance", "a") == 175


def test_riester_small_claim_with_a_small_saving_is_not_deducted() -> None:
    # Contributions 100 + allowance 175 = claim 275; taxable 13,000 -> 12,725: tariff(13,000) = 95 and
    # tariff(12,725): y = 0.0377, (914.51 x 0.0377 + 1,400) x 0.0377 = 54.08 -> 54; saving 41 < 175 ->
    # no deduction.
    facts = {
        "tp.a.riester_status": "direct",
        "tp.a.riester_contributions": "100",
        "tp.a.riester_prior_year_income": "1000",
    }
    assessment = single(13000, facts=facts)
    assert euro(assessment, "riester_deduction") == 0
    assert euro(assessment, "assessed_income_tax") == 95


# --- Riester: allowance after the reductions, comparison on the final tax (§ 2 Abs. 6 Satz 2, § 10a Abs. 2)
# ------------------------------------------------------------------------------

_RIESTER_FULL = {
    "tp.a.riester_status": "direct",
    "tp.a.riester_contributions": "1925",
    "tp.a.riester_prior_year_income": "30000",
}


def test_riester_allowance_is_added_after_the_reductions() -> None:
    # Without the deduction: tariff(30,000) = 4,217; the § 35a reduction 20 % of 20,000 = 4,000 (cap) leaves
    # 217. With the claim 2,100: tariff(27,900) = 3,632; the reduction is capped at this tax, then the
    # allowance 175 is added (BFH 09.04.2025, X R 11/21). 175 < 217: the deduction applies.
    facts = {**_RIESTER_FULL, "hh.household_services": "20000", "hh.shared_household": False}
    assessment = single(30000, facts=facts)
    assert euro(assessment, "riester_deduction") == 2100
    assert euro(assessment, "tariff_tax") == 3632
    assert euro(assessment, "household_reduction") == 3632
    assert euro(assessment, "assessed_income_tax") == 175


def test_riester_deduction_is_dropped_when_the_added_allowance_makes_it_worse() -> None:
    # The case of BFH X R 11/21 with the tariff of 2026. Taxable 29,800: z = 1.2001, (173.10 z + 2,397) z +
    # 1,034.87 = 4,160.82 -> 4,160; minus 4,000 = 160. With the claim 27,700: z = 0.9901 -> 3,577.83 -> 3,577,
    # reduction 3,577, plus the allowance = 175. The tariff saves 583 > 175, but 175 > 160: no deduction.
    facts = {**_RIESTER_FULL, "hh.household_services": "20000", "hh.shared_household": False}
    assessment = single(29800, facts=facts)
    assert euro(assessment, "riester_deduction") == 0
    assert euro(assessment, "tariff_tax") == 4160
    assert euro(assessment, "assessed_income_tax") == 160


def test_riester_deduction_is_dropped_when_the_reduction_wipes_out_the_tax_anyway() -> None:
    # Taxable 22,000: tariff 2,072, the reduction (4,000) cancels all of it -> final tax 0. With the claim:
    # tariff(19,900) = 1,546, reduction 1,546, plus the allowance -> final tax 175. Not more favourable
    # (a comparison on the tariff tax alone would see 526 > 175 and wrongly deduct).
    facts = {**_RIESTER_FULL, "hh.household_services": "20000", "hh.shared_household": False}
    assessment = single(22000, facts=facts)
    assert euro(assessment, "riester_deduction") == 0
    assert euro(assessment, "riester_allowance_addition") == 0
    assert euro(assessment, "taxable_income") == 22000
    assert euro(assessment, "assessed_income_tax") == 0


def test_riester_comparison_with_granted_child_allowances() -> None:
    # Single parent, wage 60,000: income before the deduction 54,474. Allowances 4,878, benefit 1,554
    # (259 x 12 / 2). Without the deduction: tariff(54,474) = 12,154, with the allowances tariff(49,596) =
    # 10,406; saving 1,748 > 1,554 -> granted: 10,406 + 1,554 = 11,960.
    # With the claim 2,100: income 52,374, taxable 47,496, tariff 9,679; the allowances save 11,391 - 9,679 =
    # 1,712 > 1,554 -> granted: 9,679 + 1,554 + 175 = 11,408 < 11,960 -> the deduction applies.
    assessment = single_parent(60000, facts=_RIESTER_FULL)
    assert euro(assessment, "riester_deduction") == 2100
    assert euro(assessment, "child_allowances") == 4878
    assert euro(assessment, "tariff_tax") == 9679
    assert euro(assessment, "assessed_income_tax") == 11408


def test_riester_comparison_with_the_child_benefit_kept() -> None:
    # Single parent, wage 30,000: income 24,474. Without the deduction the allowances save only
    # 2,711 - 1,471 = 1,240 < 1,554 -> not granted, tax 2,711 (the child benefit stays).
    # With the claim: income 22,374, tariff 2,167, the allowances would save 2,167 - 963 = 1,204 < 1,554 ->
    # not granted; 2,167 + 175 = 2,342 < 2,711 -> the deduction applies, no child benefit is added.
    assessment = single_parent(30000, facts=_RIESTER_FULL)
    assert euro(assessment, "riester_deduction") == 2100
    assert euro(assessment, "child_allowances") == 0
    assert euro(assessment, "child_benefit_addition") == 0
    assert euro(assessment, "assessed_income_tax") == 2342


def test_service_pension_relief_is_rounded_up_like_the_payroll_program() -> None:
    # Start 2020: 16.0 %, Zuschlag 360. Base 400.05: 16 % = 64.008 -> up to the cent 64.01 (the statute
    # states no rounding, the Programmablaufplan of the BMF rounds up). Zuschlag limited to 400.05 - 64.01 =
    # 336.04 -> up to the euro 337. Relief 401.01; income 1,000 - 401.01 - 102 = 496.99.
    assessment = _benefit("1000", 2020, "400.05")
    assert euro(assessment, "service_pension_relief", "a") == D("401.01")
    assert euro(assessment, "service_pension_income", "a") == D("496.99")
