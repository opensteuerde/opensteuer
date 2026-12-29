"""Foreign leftovers: border commuters, limited liability, rent abroad, moves.

Spec: docs/engine/e3r-foreign-church.md, section 2.

Tariff 2026 used in the comments (§ 32a), cut to full euros: zone 2, y = (zvE - 12,348) / 10,000,
tax = (914.51 y + 1,400) y; zone 3, y = (zvE - 17,799) / 10,000, tax = (173.10 y + 2,397) y + 1,034.87.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from builders import build, child_facts, euro, link_fact, person, salaried, single, status, value

D = Decimal


def _code(case: Any, name: str) -> str:
    result = value(case, name)
    assert result.status.label == "unsupported", (result.status.label, result.missing, result.reason)
    assert result.refusal is not None
    return result.refusal.code


# -- border commuters --------------------------------------------------------------------------------------


def _commuter(state: str, year: int = 2026, **fields: Any):
    """Taxable income 40,000 from wages of 41,266, all of them earned in the neighbouring state."""
    values = {
        "state": state,
        "type": "wages",
        "method": "unknown",
        "income": "41266",
        "tax_paid": "0",
        "wage_tax_withheld": False,
        "border_commuter": True,
        "border_days_away": 10,
        "border_full_time": True,
        **({} if state == "Schweiz" else {"border_obstacles": "none"}),
        **fields,
    }
    facts = {f"tp.a.abroad_1_{key}": val for key, val in values.items()}
    return single(40000, facts=facts | {"tp.a.abroad_items": 1, "tp.a.abroad_rare_cases": "none"}, year=year)


@pytest.mark.parametrize(
    ("fields", "credited"),
    [
        ({"tax_paid": "1500"}, "1500"),
        # At most 4.5 % of 41,266 = 1,856.97, rounded up to full euros (§ 36 Abs. 3 EStG).
        ({"tax_paid": "2500"}, "1857"),
        # The gross wage of the certificate is 50,000: 4.5 % = 2,250.
        ({"tax_paid": "2500", "border_gross": "50000"}, "2250"),
    ],
)
def test_swiss_tax_is_credited_like_wage_tax(fields: dict[str, Any], credited: str) -> None:
    # y = 2.2201, (384.29931 + 2,397) x 2.2201 + 1,034.87 = 7,209.63 -> 7,209, not reduced by the credit.
    case = _commuter("Schweiz", **fields)
    assert euro(case, "assessed_income_tax") == D("7209")
    assert euro(case, "withheld_income_tax") == D(credited)


@pytest.mark.parametrize("state", ["Frankreich", "Österreich"])
def test_french_and_austrian_wages_are_taxed_here_only(state: str) -> None:
    case = _commuter(state)
    assert euro(case, "assessed_income_tax") == D("7209")
    assert euro(case, "withheld_income_tax") == D("0")
    assert _code(_commuter(state, tax_paid="1"), "withheld_income_tax") == "border_tax_not_creditable"


@pytest.mark.parametrize(
    ("state", "away", "worked", "code"),
    [
        ("Schweiz", 60, None, None),  # Art. 15a Abs. 2: more than 60 working days
        ("Schweiz", 61, None, "border_conditions_not_met"),
        ("Schweiz", 24, 100, None),  # 60 x 100 / 250 = 24
        ("Schweiz", 25, 100, "border_part_time_unclear"),
        ("Frankreich", 45, None, None),
        ("Frankreich", 46, None, "border_conditions_not_met"),
        ("Frankreich", 18, 90, None),  # 20 % of 90
        ("Frankreich", 19, 90, "border_conditions_not_met"),
        ("Österreich", 45, None, None),
        ("Österreich", 46, None, "border_conditions_not_met"),
        ("Österreich", 32, 156, None),  # agreement: 31.2 days, rounded up to 32
        ("Österreich", 33, 156, "border_conditions_not_met"),
    ],
)
def test_days_away_from_home(state: str, away: int, worked: int | None, code: str | None) -> None:
    part = {} if worked is None else {"border_full_time": False, "border_work_days": worked}
    case = _commuter(state, border_days_away=away, **part)
    if code is None:
        assert euro(case, "assessed_income_tax") == D("7209")
    else:
        assert _code(case, "assessed_income_tax") == code


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        ({"border_obstacles": "too_far"}, "border_conditions_not_met"),
        ({"border_obstacles": "public_employer"}, "border_conditions_not_met"),
        ({"method": "exempt", "proof": True, "untaxed_reasons": "none"}, "border_method_wrong"),
    ],
)
def test_border_commuter_refused(fields: dict[str, Any], code: str) -> None:
    assert _code(_commuter("Frankreich", **fields), "assessed_income_tax") == code


# -- limited liability (§ 50 EStG) -------------------------------------------------------------------------

LIMITED = {
    "tp.a.lives_abroad": True,
    "tp.a.limited_liability": True,
    "tp.a.residence_state": "Polen",
    "tp.a.residence_eu_eea": True,
    "tp.a.eu_eea_national": True,
    "tp.a.treaty_limited_income": False,
    "tp.a.limited_extended": False,
}


def _property(rent: str = "12000", interest: str = "2000", **fields: Any) -> dict[str, Any]:
    """A let building without depreciation: income = rent - interest."""
    values = {
        "rental_property_type": "building",
        "rental_abroad": False,
        "rental_rent": rent,
        "rental_loan_interest": interest,
        "rental_cost_total": "0",
        "rental_land_cost": "0",
        "rental_useful_life_years": 50,
        "rental_depreciation_before": "0",
        "rental_completion_date": "2000-01-01",
        "rental_acquired_date": "2000-01-01",
        **fields,
    }
    return {f"src.r1.{key}": val for key, val in values.items()}


RENTAL = (("r1", "a", "rental"),)


def _limited_wages(wages: str, months: int, **kwargs: Any):
    facts = {
        "src.s1.wage_tax": "0",
        "src.s1.tax_class": "1",
        "tp.a.church_member": False,
        "tp.a.health_cost_support": True,
        "tp.a.limited_wage_assessment": "application",
        "tp.a.limited_wage_months": months,
        "tp.a.abroad_items": 0,
    }
    return salaried(wages, facts=LIMITED | facts | kwargs.pop("facts", {}), **kwargs)


def test_limited_liability_loses_the_basic_allowance() -> None:
    # Rent 10,000, no lump sum of § 10c: tariff(10,000 + 12,348 = 22,348): y = 0.4549,
    # (78.74319 + 2,397) x 0.4549 + 1,034.87 = 2,161.08 -> 2,161.
    case = person(facts=LIMITED | _property(), other_sources=RENTAL)
    assert euro(case, "taxable_income") == D("10000")
    assert euro(case, "assessed_income_tax") == D("2161")


def test_limited_liability_with_wages_of_six_months() -> None:
    # Lump sums by months: 1,230 x 6/12 = 615 and 36 x 6/12 = 18: 30,000 - 633 = 29,367. The allowance stays:
    # y = 1.1568, (200.24208 + 2,397) x 1.1568 + 1,034.87 = 4,039.35 -> 4,039.
    case = _limited_wages("30000", 6)
    assert euro(case, "taxable_income") == D("29367")
    assert euro(case, "assessed_income_tax") == D("4039")


def test_limited_liability_with_wages_and_income_abroad() -> None:
    # As above with 12,000 from Poland (§ 32b Abs. 1 Satz 1 Nr. 5): y = 2.3568,
    # (407.96208 + 2,397) x 2.3568 + 1,034.87 = 7,645.60 -> 7,645, 18.4809 %; x 29,367 = 5,427.29 -> 5,427.
    abroad = {
        "tp.a.abroad_items": 1,
        "tp.a.abroad_rare_cases": "none",
        "tp.a.abroad_1_state": "Polen",
        "tp.a.abroad_1_type": "other",
        "tp.a.abroad_1_method": "outside",
        "tp.a.abroad_1_income": "12000",
        "tp.a.abroad_1_german_rules": True,
    }
    assert euro(_limited_wages("30000", 6, facts=abroad), "assessed_income_tax") == D("5427")


def test_basic_allowance_is_kept_up_to_the_wages() -> None:
    # Wages 8,000 for 3 months: 8,000 - 307.50 - 9 = 7,683.50; rent 10,000: taxable 17,683. Added are only
    # 12,348 - 7,683.50 = 4,664.50: tariff(22,347): y = 0.4548, (78.72588 + 2,397) x 0.4548 + 1,034.87 =
    # 2,160.83 -> 2,160.
    case = _limited_wages("8000", 3, facts=_property(), other_sources=RENTAL)
    assert euro(case, "taxable_income") == D("17683")
    assert euro(case, "limited_basic_allowance") == D("4664.50")
    assert euro(case, "assessed_income_tax") == D("2160")


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        ({"tp.a.treaty_limited_income": True}, "treaty_limited_income"),
        ({"tp.a.limited_extended": True}, "limited_extended"),
        ({"tp.a.limited_wage_assessment": "none"}, "limited_wages_final"),
        ({"tp.a.eu_eea_national": False}, "limited_wages_no_choice"),
        ({"tp.a.residence_eu_eea": False, "tp.a.residence_state": "Kanada"}, "limited_wages_no_choice"),
        ({"tp.a.abroad_tax_withheld": "100"}, "limited_withheld"),
        ({"tp.a.capital_tax_withheld": "100"}, "limited_capital"),
    ],
)
def test_limited_liability_refused(fields: dict[str, Any], code: str) -> None:
    assert _code(_limited_wages("30000", 6, facts=fields), "assessed_income_tax") == code


# -- rent abroad taxed here --------------------------------------------------------------------------------


def _rent_abroad(state: str, eu: bool, method: str = "unknown", paid: str = "0", **fields: Any):
    """Wages of 31,266 (income 30,036 after the lump sum) and a property abroad."""
    values = {
        "rental_abroad": True,
        "rental_abroad_state": state,
        "rental_abroad_method": method,
        "rental_abroad_eu_eea": eu,
        "rental_abroad_tax": paid,
        **fields,
    }
    return single(30000, facts=_property(**values), other_sources=RENTAL)


@pytest.mark.parametrize(("paid", "credit"), [("1000", "1000"), ("2000", "1802.25")])
def test_rent_abroad_with_credit(paid: str, credit: str) -> None:
    # 30,000 + 10,000 rent = 40,000: tax 7,209; at most 7,209 x 10,000 / 40,000 = 1,802.25 is credited.
    case = _rent_abroad("Spanien", True, paid=paid)
    assert euro(case, "tariff_tax") == D("7209")
    assert euro(case, "income_tax_foreign_credit") == D(credit)


def test_loss_from_property_in_the_eu_counts_in_full() -> None:
    # 30,000 - 10,000 = 20,000: y = 0.2201, (38.09931 + 2,397) x 0.2201 + 1,034.87 = 1,570.83 -> 1,570.
    case = _rent_abroad("Spanien", True, rental_rent="2000", rental_loan_interest="12000")
    assert euro(case, "assessed_income_tax") == D("1570")


@pytest.mark.parametrize(
    ("state", "eu", "method", "fields", "code"),
    [
        ("Schweiz", False, "unknown", {"rental_rent": "0"}, "foreign_loss"),  # § 2a Abs. 1 Satz 1 Nr. 6
        ("Frankreich", True, "unknown", {}, "foreign_method_unknown"),
        ("Frankreich", True, "exempt", {}, "rental_abroad"),
        ("Schweiz", False, "exempt", {}, "rental_abroad_credited"),
    ],
)
def test_rent_abroad_refused(state: str, eu: bool, method: str, fields: dict[str, Any], code: str) -> None:
    assert _code(_rent_abroad(state, eu, method, **fields), "assessed_income_tax") == code


# -- foreign tax before the trade tax reduction (§ 35 Abs. 1 Satz 4) ----------------------------------------


@pytest.mark.parametrize(
    ("base", "payable", "reduction", "tax"),
    [
        # Taxable 50,000: y = 3.2201, (557.39931 + 2,397) x 3.2201 + 1,034.87 = 10,548.33 -> 10,548.
        # Foreign tax 1,500 < 10,548 x 10,000 / 50,000: 9,048 left. 4 x 1,000 = 4,000: 5,048.
        ("1000", "5000", "4000", "5048"),
        # 4 x 2,500 = 10,000, at most 9,048 x 40,036 / 50,036 = 7,239.70: 1,808.30.
        ("2500", "9999", "7239.70", "1808.30"),
    ],
)
def test_foreign_tax_is_credited_before_the_trade_tax(
    base: str, payable: str, reduction: str, tax: str
) -> None:
    facts = {
        "src.b1.profit": "40036",
        "src.b1.trade_tax_base_amount": base,
        "src.b1.trade_tax_payable": payable,
        "src.f1.profit": "10000",
        "tp.a.abroad_items": 1,
        "tp.a.abroad_rare_cases": "none",
        "tp.a.abroad_1_state": "Kanada",
        "tp.a.abroad_1_type": "self_employed",
        "tp.a.abroad_1_method": "credit",
        "tp.a.abroad_1_income": "10000",
        "tp.a.abroad_1_tax_paid": "1500",
        "tp.a.abroad_1_german_rules": True,
        "tp.a.abroad_1_in_german_income": True,
    }
    case = person(facts=facts, other_sources=(("b1", "a", "business"), ("f1", "a", "self_employed")))
    assert euro(case, "income_tax_foreign_credit") == D("1500")
    assert euro(case, "trade_tax_reduction") == D(reduction)
    assert euro(case, "assessed_income_tax") == D(tax)


# -- a year with a move ------------------------------------------------------------------------------------


def _moved(first: str, last: str, **fields: Any) -> dict[str, Any]:
    """Taxable income 40,000 here and 12,000 wages from Canada: tax 8,659 (see test_nodes_e3h.py)."""
    values = {
        "part_year_residence": True,
        "residence_from": first,
        "residence_until": last,
        "abroad_items": 1,
        "abroad_rare_cases": "none",
        "abroad_1_state": "Kanada",
        "abroad_1_type": "wages",
        "abroad_1_method": "outside",
        "abroad_1_income": "12000",
        **fields,
    }
    return {f"tp.a.{key}": val for key, val in values.items()}


ARRIVAL, DEPARTURE = ("2026-04-15", "2026-12-31"), ("2026-01-01", "2026-08-20")


@pytest.mark.parametrize(
    ("state", "period", "income_here", "expected"),
    [
        # 9 % of 8,659 = 779.31 in full: both liabilities begin or end together (§ 5 Abs. 2 KiStG NRW).
        ("NW", ARRIVAL, False, "779.31"),
        ("MV", DEPARTURE, False, "779.31"),
        ("SL", ARRIVAL, False, "779.31"),
        # German income of the time abroad is included: 8 months (January to August), 779.31 x 8/12 = 519.54.
        ("BB", DEPARTURE, True, "519.54"),
        # Arrival on 15 April: May to December, also 8 months.
        ("BE", ARRIVAL, True, "519.54"),
        # Saxony-Anhalt always splits.
        ("ST", ARRIVAL, False, "519.54"),
    ],
)
def test_church_tax_in_a_year_with_a_move(
    state: str, period: tuple[str, str], income_here: bool, expected: str
) -> None:
    facts = _moved(*period, income_here_while_abroad=income_here)
    case = single(40000, facts=facts, church=(True, state))
    assert euro(case, "assessed_income_tax") == D("8659")
    assert euro(case, "church_tax") == D(expected)


@pytest.mark.parametrize(
    ("state", "fields"),
    [
        ("HE", {}),
        ("NW", {"church_months": 6}),
        # The act does not say whether the tax is split.
        ("MV", {"income_here_while_abroad": True}),
        ("SL", {"income_here_while_abroad": True}),
        # The tax is split, but the first and last month were not read.
        ("NW", {"income_here_while_abroad": True}),
        ("RP", {"income_here_while_abroad": True}),
        ("BW", {}),
    ],
)
def test_church_tax_with_a_move_refused(state: str, fields: dict[str, Any]) -> None:
    facts = _moved(*ARRIVAL, **({"income_here_while_abroad": False} | fields))
    case = single(40000, facts=facts, church=(True, state))
    assert _code(case, "church_tax") == "church_tax_while_abroad"


@pytest.mark.parametrize(
    ("period", "months", "allowances"),
    [
        # Own half of both allowances: 3,414 + 1,464 = 4,878 a year, 406.50 a month (R 32.3 Satz 4 EStR).
        (("2026-09-15", "2026-12-31"), 4, "1626"),
        (DEPARTURE, 8, "3252"),
    ],
)
def test_child_allowances_only_for_the_months_here(
    period: tuple[str, str], months: int, allowances: str
) -> None:
    facts = _moved(*period) | child_facts("k1", "2018-05-01") | link_fact("k1", "a")
    case = single(40000, facts=facts, children=("k1",), links=(("k1", "a", "own"),))
    assert value(case, "child_months", "k1").value == months
    assert euro(case, "child_allowances_full", "k1") == D(allowances)


# -- capital income of a person who lives abroad (§ 1 Abs. 3) ------------------------------------------------


@pytest.mark.parametrize(("capital", "expected"), [("4261", "complete"), ("4262", "unsupported")])
def test_capital_income_counts_for_the_limit(capital: str, expected: str) -> None:
    # Poland: 12,348 x 75 % = 9,261. Other income 5,000 and capital income 4,261 just reach it. The rate only
    # looks at the 5,000 (§ 2 Abs. 5b): 1,987 as in test_nodes_e3h.py.
    values = {
        "lives_abroad": True,
        "limited_liability": False,
        "residence_state": "Polen",
        "residence_eu_eea": True,
        "eu_eea_national": True,
        "residence_certificate": True,
        "treaty_limited_income": False,
        "capital_income_while_abroad": True,
        "capital_abroad_income": capital,
        "abroad_items": 1,
        "abroad_rare_cases": "none",
        "abroad_1_state": "Polen",
        "abroad_1_type": "other",
        "abroad_1_method": "outside",
        "abroad_1_income": "5000",
        "abroad_1_german_rules": True,
    }
    case = single(18734, facts={f"tp.a.{key}": val for key, val in values.items()})
    if expected == "complete":
        assert euro(case, "assessed_income_tax") == D("1987")
    else:
        assert _code(case, "assessed_income_tax") == "limited_tax_liability"


def test_member_with_a_spouse_abroad_who_is_a_member_too() -> None:
    facts = {
        "tp.a.birth_date": "1990-01-01",
        "tp.b.birth_date": "1990-01-01",
        "tp.a.church_member": True,
        "tp.b.church_member": True,
        "tp.a.state": "NW",
        "src.s1.gross_wage": "61302",
        "src.s1.wage_tax": "0",
        "src.s1.tax_class": "3",
        "tp.a.eu_eea_national": True,
        "tp.b.health_cost_support": True,
        "tp.b.lives_abroad": True,
        "tp.b.residence_eu_eea": True,
        "tp.b.residence_state": "Polen",
        "tp.b.abroad_items": 0,
    }
    case = build(filing="joint", taxpayers=("a", "b"), sources=(("s1", "a"),), facts=facts)
    assert status(case, "assessed_income_tax") == "complete"
    assert _code(case, "church_tax") == "church_tax_while_abroad"


# -- the same rules in 2023 and 2024 -----------------------------------------------------------------------
#
# § 32a Abs. 1 Nr. 3 for 2023: z = (X - 15,999) / 10,000, (192.59 z + 2,397) z + 966.53; for 2024:
# z = (X - 17,005) / 10,000, (181.19 z + 2,397) z + 991.21; basic allowance 10,908 and 11,784.


@pytest.mark.parametrize(
    ("year", "tax"),
    [
        (2023, "7828"),  # z = 2.4001: 2,859.235259 z = 6,862.45; + 966.53 = 7,828.98
        (2024, "7461"),  # z = 2.2995: 2,813.646405 z = 6,469.97; + 991.21 = 7,461.18
    ],
)
def test_swiss_commuter_before_2025(year: int, tax: str) -> None:
    case = _commuter("Schweiz", year=year, tax_paid="2500")
    assert euro(case, "assessed_income_tax") == D(tax)
    # 4.5 % of 41,266 = 1,856.97, rounded up to full euros.
    assert euro(case, "withheld_income_tax") == D("1857")


@pytest.mark.parametrize(
    ("year", "away", "code"),
    [
        # 20 % of 156 work days = 31.2: the agreement of 2019 does not round, the one of 2023 rounds up to 32.
        (2023, 31, None),
        (2023, 32, "border_conditions_not_met"),
        (2024, 32, None),
        (2024, 33, "border_conditions_not_met"),
    ],
)
def test_share_of_days_for_austria_before_2025(year: int, away: int, code: str | None) -> None:
    case = _commuter(
        "Österreich", year=year, border_days_away=away, border_full_time=False, border_work_days=156
    )
    if code is None:
        assert status(case, "assessed_income_tax") == "complete"
    else:
        assert _code(case, "assessed_income_tax") == code


@pytest.mark.parametrize(
    ("year", "tax"),
    [
        (2023, "2189"),  # 20,908: z = 0.4909, 2,491.542431 z = 1,223.09; + 966.53 = 2,189.62
        (2024, "2178"),  # 21,784: z = 0.4779, 2,483.590701 z = 1,186.90; + 991.21 = 2,178.11
    ],
)
def test_limited_liability_before_2025(year: int, tax: str) -> None:
    case = person(facts=LIMITED | _property(), other_sources=RENTAL, year=year)
    assert euro(case, "assessed_income_tax") == D(tax)


@pytest.mark.parametrize(
    ("year", "tax", "church"),
    [
        # 52,000: z = 3.6001, tax 12,092, rate 23.2538 %, of 40,000 = 9,301. 9 % = 837.09, x 8/12 = 558.06.
        (2023, "9301", "558.06"),
        # 52,000: z = 3.4995, tax 11,598, rate 22.3038 %, of 40,000 = 8,921. 9 % = 802.89, x 8/12 = 535.26.
        (2024, "8921", "535.26"),
    ],
)
def test_church_tax_with_a_move_in_the_saarland_before_2025(year: int, tax: str, church: str) -> None:
    # § 3 Abs. 4 Satz 3 KiStG-Saar: split if German income of the time abroad is included, May to December.
    facts = _moved(f"{year}-04-15", f"{year}-12-31", income_here_while_abroad=True)
    case = single(40000, facts=facts, church=(True, "SL"), year=year)
    assert euro(case, "assessed_income_tax") == D(tax)
    assert euro(case, "church_tax") == D(church)


@pytest.mark.parametrize("year", [2023, 2024])
def test_church_tax_with_a_move_refused_before_2025(year: int) -> None:
    facts = _moved(f"{year}-04-15", f"{year}-12-31", income_here_while_abroad=True)
    case = single(40000, facts=facts, church=(True, "NW"), year=year)
    assert _code(case, "church_tax") == "church_tax_while_abroad"
