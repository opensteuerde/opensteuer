"""E3h: foreign income, spouses and children abroad, country groups, travel abroad.

Tariff 2026 used in the comments (§ 32a): zone 3, y = (zvE - 17,799) / 10,000,
tax = (173.10 y + 2,397) y + 1,034.87, cut to full euros.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from builders import build, child_facts, couple, euro, link_fact, salaried, single, status, value
from steuerkern.parameters import load_parameters

D = Decimal


def _item(taxpayer: str = "a", number: int = 1, **fields: Any) -> dict[str, Any]:
    """Facts of foreign income `number`: `state=...` becomes `tp.<t>.abroad_<n>_state`."""
    return {f"tp.{taxpayer}.abroad_{number}_{name}": value for name, value in fields.items()}


def _items(taxpayer: str = "a", count: int = 1) -> dict[str, Any]:
    """The number of entries with foreign income and "nothing of this" in the list of rare cases."""
    return {f"tp.{taxpayer}.abroad_items": count, f"tp.{taxpayer}.abroad_rare_cases": "none"}


def _wages(state: str, income: str, **fields: Any) -> dict[str, Any]:
    """Exempt foreign wages with proof and no refusal of the exemption."""
    defaults = {"proof": True, "untaxed_reasons": "none"}
    return _item(state=state, type="wages", method="exempt", income=income, **(defaults | fields))


def _credit(state: str, income: str, paid: str, number: int = 1, **fields: Any) -> dict[str, Any]:
    defaults = {"type": "wages", "method": "credit", "wage_tax_withheld": True}
    return _item(number=number, state=state, income=income, tax_paid=paid, **(defaults | fields))


def _abroad(facts: dict[str, Any], count: int = 1, taxable: int = 40000, **kwargs: Any):
    return single(taxable, facts=_items("a", count) | facts, **kwargs)


# -- progression clause (§ 32b Abs. 1 Satz 1 Nr. 3) --------------------------------------------------------


def test_exempt_wages_raise_the_rate() -> None:
    # Domestic zvE 40,000 (wages 41,266); foreign wages 20,000, costs 500. Domestic and foreign costs (500)
    # stay below the lump sum already used, so 20,000 count. Tariff(60,000): y = 4.2201,
    # (730.49931 + 2,397) x 4.2201 + 1,034.87 = 14,233.22 -> 14,233,
    # 23.7216 %; x 40,000 = 9,488.64 -> 9,488.
    case = _abroad(_wages("Italien", "20000", costs="500"))
    assert euro(case, "progression_amount") == D("20000")
    assert euro(case, "tariff_tax") == D("9488")


def test_foreign_costs_above_the_lump_sum() -> None:
    # Costs 2,000 exceed the lump sum 1,230 by 770: progression 19,230. Tariff(59,230) = 13,937;
    # 13,937 / 59,230 = 23.5303 %; x 40,000 = 9,412.12 -> 9,412.
    case = _abroad(_wages("Italien", "20000", costs="2000"))
    assert euro(case, "progression_amount") == D("19230")
    assert euro(case, "tariff_tax") == D("9412")


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        # EU/EEA rental: no progression (§ 32b Abs. 1 Satz 2 Nr. 3); third state: progression.
        ({"type": "rental", "eu_eea": True}, 0),
        ({"type": "rental", "eu_eea": False}, 8000),
        # EU business: only an active permanent establishment counts (Satz 2 Nr. 2).
        ({"type": "business", "eu_eea": True, "active_business": False}, 0),
        ({"type": "business", "eu_eea": True, "active_business": True}, 8000),
    ],
)
def test_exceptions_of_the_progression_clause(fields: dict[str, Any], expected: int) -> None:
    facts = _item(
        state="Spanien", method="exempt", income="8000", untaxed_reasons="none", german_rules=True, **fields
    )
    assert euro(_abroad(facts), "progression_amount") == expected


def test_extraordinary_part_counts_with_one_fifth() -> None:
    # 20,000 wages of which 10,000 extraordinary: 10,000 + 10,000 / 5 = 12,000.
    case = _abroad(_wages("Italien", "20000", extraordinary="10000"))
    assert euro(case, "progression_amount") == D("12000")


def test_official_example_for_exempt_wages() -> None:
    # EStH 2025, H 32b "Beispiel für Einkünfte aus nichtselbständiger Arbeit": wages 20,000 with costs 500,
    # exempt wages 10,000 with costs 400: together below 1,230, so 10,000 count.
    facts = _wages("Italien", "10000", costs="400") | _items()
    case = salaried(20000, facts=facts | {"src.s1.other_work_expenses": "500"})
    assert euro(case, "progression_amount") == D("10000")


def test_costs_beyond_the_ordinary_wages_reduce_the_extraordinary_part() -> None:
    # 10,000 wages, all extraordinary; costs 2,000 - 1,230 = 770 reduce them: (10,000 - 770) / 5 = 1,846.
    case = _abroad(_wages("Italien", "10000", costs="2000", extraordinary="10000"))
    assert euro(case, "progression_amount") == D("1846")


def test_benefits_and_foreign_income_together_make_the_assessment_mandatory() -> None:
    # 300 + 300 = 600 > 410, although each alone is below (§ 46 Abs. 2 Nr. 1).
    case = _abroad(_wages("Italien", "300") | {"tp.a.benefit_sickness": "300"})
    assert value(case, "assessment_reason").value.numbers == ("1",)


@pytest.mark.parametrize(
    "facts",
    [
        _wages("Italien", "20000", proof=False),  # § 50d Abs. 8
        _wages("Italien", "20000", untaxed_reasons="not_competent"),  # § 50d Abs. 9
        _wages("Schweiz", "20000", border_commuter=True, border_days_away=0, border_full_time=True),
        _item(state="Spanien", type="business", method="exempt", income="-500"),  # loss
        _item(state="Spanien", type="rental", method="credit", income="500", german_rules=True),
        # No move, lives in Germany.
        _item(state="Spanien", type="other", method="outside", income="500", german_rules=True),
        _item(state="Spanien", type="pension", method="exempt", income="500", german_rules=False),
        _item(state="Spanien", type="other", method="exempt", income="500", costs="5", german_rules=True),
        _credit("Spanien", "500", "10", type="other", german_rules=True, in_german_income=False),
        _credit("Spanien", "500", "10", type="pension", german_rules=True, in_german_income=True)
        | _item(deduct_tax=True),
        _credit("Spanien", "500", "10", deduct_tax=True),
        _credit("Spanien", "50000", "10"),  # more than the wages of all jobs
        _credit("Spanien", "500", "10", extraordinary="100"),
        _wages("Helvetia", "20000"),  # not a state of the list
    ],
)
def test_foreign_cases_that_are_refused(facts: dict[str, Any]) -> None:
    assert status(_abroad(facts), "assessed_income_tax") == "unsupported"


# -- credit and deduction (§ 34c) --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("paid", "credit", "tax"),
    [
        # Wages 61,266, zvE 60,000, tax 14,233. The lump sum is shared by the wages:
        # 1,230 x 20,000 / 61,266 = 401.52, foreign income 19,598.48;
        # limit 14,233 x 19,598.48 / 60,000 = 4,649.08.
        ("3000", "3000", "11233"),
        ("4649.08", "4649.08", "9583.92"),
        ("6000", "4649.08", "9583.92"),
    ],
)
def test_credit_below_and_at_the_limit(paid: str, credit: str, tax: str) -> None:
    case = _abroad(_credit("Italien", "20000", paid), taxable=60000)
    assert euro(case, "income_tax_foreign_credit") == D(credit)
    assert euro(case, "assessed_income_tax") == D(tax)


def test_credit_limit_with_actual_costs() -> None:
    # Costs 2,500, of which 500 for the foreign wages: zvE 61,266 - 2,500 - 36 = 58,730; y = 4.0931,
    # (708.51561 + 2,397) x 4.0931 + 1,034.87 = 13,746.06 -> 13,746; x 19,500 / 58,730 = 4,564.05.
    facts = _credit("Italien", "20000", "6000", costs="500") | {"src.s1.other_work_expenses": "2500"}
    case = _abroad(facts, taxable=60000)
    assert euro(case, "income_tax_foreign_credit") == D("4564.05")


def test_two_states_have_their_own_limits() -> None:
    # Italy 4,649.08 (paid 6,000, capped); Japan 1,000 paid, income 10,000 - 1,230 x 10,000 / 61,266
    # = 9,799.24, limit 14,233 x 9,799.24 / 60,000 = 2,324.54. 14,233 - 5,649.08 = 8,583.92.
    facts = _credit("Italien", "20000", "6000") | _credit("Japan", "10000", "1000", number=2)
    case = _abroad(facts, count=2, taxable=60000)
    assert euro(case, "income_tax_foreign_credit") == D("5649.08")
    assert euro(case, "assessed_income_tax") == D("8583.92")


def _other_income(paid: str, number: int = 1, **fields: Any) -> dict[str, Any]:
    kind = {"type": "other", "german_rules": True, "in_german_income": True}
    return _credit("Italien", "20000", paid, number=number, **(kind | fields))


def test_deduction_instead_of_credit() -> None:
    # Wages 41,266 (zvE 40,000) plus 20,000 of § 22 Nr. 3 from Italy = 60,000, minus 3,000 foreign tax =
    # 57,000: y = 3.9201, (678.56931 + 2,397) x 3.9201 + 1,034.87 = 13,091.40 -> 13,091.
    case = _abroad(_other_income("3000", deduct_tax=True) | {"tp.a.services_22_3": "20000"})
    assert euro(case, "income_tax_foreign_credit") == 0
    assert euro(case, "assessed_income_tax") == D("13091")


def test_credit_and_deduction_for_the_same_state_are_refused() -> None:
    facts = _other_income("3000", deduct_tax=True) | _other_income("100", number=2)
    case = _abroad(facts | {"tp.a.services_22_3": "40000"}, count=2)
    assert status(case, "assessed_income_tax") == "unsupported"


def test_foreign_wages_without_wage_tax_are_side_income() -> None:
    # 20,000 - 401.52 share of the lump sum (see above).
    case = _abroad(_credit("Italien", "20000", "3000", wage_tax_withheld=False), taxable=60000)
    assert euro(case, "side_income", "a") == D("19598.48")


# -- method not known, check lists --------------------------------------------------------------------------


def _unknown_method(state: str, **fields: Any) -> dict[str, Any]:
    kind = {"type": "other", "method": "unknown", "german_rules": True, "in_german_income": True}
    return _credit(state, "20000", "3000", **(kind | fields)) | {"tp.a.services_22_3": "20000"}


@pytest.mark.parametrize("year", [2025, 2026])
def test_without_a_treaty_the_foreign_tax_is_credited(year: int) -> None:
    # Brazil has had no treaty since 2006. Same result as with the answer "credit": 3,000 is far below the
    # limit (tariff on 60,000 x 1/3, above 4,000 in both years).
    for facts in (_unknown_method("brasilien"), _unknown_method("brasilien", method="credit")):
        assert euro(_abroad(facts, year=year), "income_tax_foreign_credit") == 3000


@pytest.mark.parametrize(
    ("facts", "code"),
    [
        (_unknown_method("italien"), "foreign_method_unknown"),  # a treaty: it decides
        # Wages can be exempt without a treaty (decree on work abroad).
        (_unknown_method("brasilien", type="wages"), "foreign_method_unknown"),
        # Left out of the table on purpose (own agreement).
        (_unknown_method("taiwan"), "foreign_method_unknown"),
        (_unknown_method("brasilien", method="exempt", proof=True), "foreign_exempt_without_treaty"),
        (
            _credit("italien", "500", "10") | {"tp.a.abroad_rare_cases": "public_pay,old_losses"},
            "abroad_special_cases",
        ),
        (_wages("italien", "500", untaxed_reasons="limited_rate"), "foreign_exemption_denied"),
        (_wages("italien", "500", untaxed_reasons="anything"), "unknown_choice"),
    ],
)
def test_what_is_not_certain_is_refused(facts: dict[str, Any], code: str) -> None:
    result = value(_abroad(facts), "assessed_income_tax")
    assert result.status.label == "unsupported"
    assert result.refusal is not None and result.refusal.code == code


def test_list_of_rare_cases_is_required_with_foreign_income() -> None:
    facts = _items() | _credit("Italien", "500", "10")
    del facts["tp.a.abroad_rare_cases"]
    case = single(40000, facts=facts)
    assert status(case, "assessed_income_tax") == "incomplete"


@pytest.mark.parametrize("year", [2025, 2026])
def test_states_without_a_treaty_are_in_the_list_of_states(year: int) -> None:
    rules = load_parameters(year)
    listed = rules.get("foreign.states_without_treaty").value
    assert set(listed) <= set(rules.get("country-groups.group_of_state").value)
    # Belarus: suspended from 2025; United Arab Emirates: ended on 31.12.2021. Named in the letters.
    assert {"belarus", "vereinigte_arabische_emirate", "brasilien"} <= set(listed)
    assert not {"italien", "schweiz", "tuerkei", "taiwan", "ukraine", "zypern"} & set(listed)


# -- residence (§ 1 Abs. 3, § 1a, § 2 Abs. 7) --------------------------------------------------------------


def _couple(spouse_eu: bool, national: bool = True):
    facts = {
        "tp.a.birth_date": "1990-01-01",
        "tp.b.birth_date": "1990-01-01",
        "tp.a.church_member": False,
        "tp.b.church_member": False,
        "src.s1.gross_wage": "61302",  # zvE 60,000 = 61,302 - 1,230 - 72
        "src.s1.wage_tax": "0",
        "src.s1.tax_class": "3",
        "tp.a.eu_eea_national": national,
        "tp.b.health_cost_support": True,
        "tp.b.lives_abroad": True,
        "tp.b.residence_eu_eea": spouse_eu,
        "tp.b.residence_state": "Polen",
        **_items("b"),
        **_item("b", state="Polen", type="wages", method="outside", income="10000"),
    }
    return build(filing="joint", taxpayers=("a", "b"), sources=(("s1", "a"),), facts=facts)


def test_spouse_in_the_eu_is_assessed_jointly() -> None:
    # Spouse's wages 10,000 less the lump sum 1,230 = 8,770 progression. Splitting on 68,770:
    # half 34,385, y = 1.6586, (287.10366 + 2,397) x 1.6586 + 1,034.87 = 5,486.72 -> 5,486,
    # doubled 10,972, 15.9546 %; x 60,000 = 9,572.76 -> 9,572.
    case = _couple(spouse_eu=True)
    assert euro(case, "progression_amount") == D("8770")
    assert euro(case, "assessed_income_tax") == D("9572")
    assert "7" in value(case, "assessment_reason").value.numbers


@pytest.mark.parametrize(("spouse_eu", "national"), [(False, True), (True, False)])
def test_spouse_outside_the_conditions_of_1a(spouse_eu: bool, national: bool) -> None:
    assert status(_couple(spouse_eu, national), "assessed_income_tax") == "unsupported"


@pytest.mark.parametrize(("foreign", "expected"), [("18522", "complete"), ("18523", "unsupported")])
def test_both_spouses_abroad_share_twice_the_allowance(foreign: str, expected: str) -> None:
    # Poland: 2 x 9,261 = 18,522. German income 18,770 is far below 90 % of the total.
    facts = {
        "src.s1.gross_wage": "20000",
        "src.s1.wage_tax": "0",
        "src.s1.tax_class": "1",
        "tp.a.abroad_items": 0,
        **_items("b"),
        "tp.b.health_cost_support": True,
        **_item("b", state="Polen", type="other", method="outside", income=foreign, german_rules=True),
    }
    for tid in ("a", "b"):
        facts |= _resident_abroad(tid)
        facts |= {f"tp.{tid}.birth_date": "1990-01-01", f"tp.{tid}.church_member": False}
    case = build(filing="joint", taxpayers=("a", "b"), sources=(("s1", "a"),), facts=facts)
    assert status(case, "assessed_income_tax") == expected


def _resident_abroad(taxpayer: str = "a", **fields: Any) -> dict[str, Any]:
    values = {
        "lives_abroad": True,
        "residence_state": "Polen",
        "residence_eu_eea": True,
        "eu_eea_national": True,
        "residence_certificate": True,
        "treaty_limited_income": False,
        "capital_income_while_abroad": False,
    }
    return {f"tp.{taxpayer}.{name}": value for name, value in (values | fields).items()}


def _nonresident(foreign: str, taxable: int = 18734, method: str = "outside", **fields: Any):
    """Lives in Poland (group 2: allowance 12,348 x 75 % = 9,261); German wages 20,000."""
    facts = _resident_abroad(**fields) | _items() | {"tp.a.abroad_1_untaxed_reasons": "none"}
    facts |= _item(state="Polen", type="other", method=method, income=foreign, german_rules=True)
    return single(taxable, facts=facts)


def test_non_resident_below_the_limit_by_application() -> None:
    # German income 18,770 is below 90 % of 23,770, but 5,000 <= 9,261. Rate on 18,734 + 5,000 = 23,734:
    # y = 0.5935, (102.73485 + 2,397) x 0.5935 + 1,034.87 = 2,518.46 -> 2,518,
    # 10.6092 %; x 18,734 = 1,987.53 -> 1,987.
    assert euro(_nonresident("5000"), "assessed_income_tax") == D("1987")


@pytest.mark.parametrize(
    ("foreign", "taxable", "expected"),
    [
        ("9261", 18734, "complete"),  # exactly the reduced allowance
        ("9262", 18734, "unsupported"),
        # German income 99,964 + 36 = 100,000: 100,000 / 111,111 = 90.00009 %, 100,000 / 111,112 = 89.99928 %.
        ("11111", 99964, "complete"),
        ("11112", 99964, "unsupported"),
    ],
)
def test_limits_of_the_application(foreign: str, taxable: int, expected: str) -> None:
    assert status(_nonresident(foreign, taxable), "assessed_income_tax") == expected


@pytest.mark.parametrize(
    "fields",
    [
        {"residence_certificate": False},
        {"treaty_limited_income": True},
        {"capital_income_while_abroad": True, "capital_abroad_income": "10000"},
        {"part_year_residence": True},
        {"method": "exempt"},  # would lose the progression of rent and business (I R 5/22)
    ],
)
def test_non_resident_refused(fields: dict[str, Any]) -> None:
    assert status(_nonresident("5000", **fields), "assessed_income_tax") == "unsupported"


def test_partial_year_residence() -> None:
    # zvE 40,000 in Germany, 12,000 wages before moving in (no extra lump sum):
    # tariff(52,000): y = 3.4201, (592.01931 + 2,397) x 3.4201 + 1,034.87 = 11,257,
    # 21.6480 %; x 40,000 = 8,659.20 -> 8,659.
    assert euro(_abroad(_moved()), "assessed_income_tax") == D("8659")


def _moved() -> dict[str, Any]:
    return {
        "tp.a.part_year_residence": True,
        "tp.a.capital_income_while_abroad": False,
        **_item(state="Kanada", type="wages", method="outside", income="12000"),
    }


def test_partial_year_needs_the_number_of_foreign_incomes() -> None:
    case = single(40000, facts={"tp.a.part_year_residence": True})
    assert status(case, "assessed_income_tax") == "incomplete"


# -- country groups ----------------------------------------------------------------------------------------


def _support(state: str, year: int = 2026, **fields: Any):
    person = {"paid": "10000", "months": 12, "conditions_met": True, "abroad": True, "state": state}
    person |= {"abroad_conditions_met": True, "relation": "spouse"}
    person |= fields
    facts = {f"hh.support_1_{name}": value for name, value in person.items()}
    facts |= {"hh.support_persons": 1, "hh.support_paid": person["paid"]}
    return salaried(50000, facts={"src.s1.wage_tax": "0", "src.s1.tax_class": "1", **facts}, year=year)


@pytest.mark.parametrize(
    ("state", "expected"),
    [("Schweiz", "10000"), ("Polen", "9261"), ("China", "6174"), ("Ägypten", "3087")],
)
def test_support_per_country_group(state: str, expected: str) -> None:
    # 12,348 x 100 / 75 / 50 / 25 %, at most the 10,000 paid.
    assert euro(_support(state), "support_deduction") == D(expected)


def test_support_own_income_is_reduced_by_group() -> None:
    # Group 2: 9,261 - (1,000 - 624 x 75 % = 468) = 8,729.
    assert euro(_support("Polen", own_income="1000"), "support_deduction") == D("8729")


def test_support_abroad_for_part_of_the_year_2025() -> None:
    # 9 months: 12,096 x 9/12 = 9,072, x 75 % = 6,804. Own income 1,000 above 624 x 75 % x 9/12 = 351:
    # 6,804 - 649 = 6,155.
    case = _support("Polen", year=2025, paid="7000", months=9, own_income="1000")
    assert euro(case, "support_deduction") == D("6155")


def test_support_insurance_is_not_reduced() -> None:
    # BMF 15.10.2025, Rn. 36: group 3: 12,348 x 50 % + 500 insurance = 6,674.
    assert euro(_support("China", insurance="500"), "support_deduction") == D("6674")


def test_support_abroad_conditions() -> None:
    assert euro(_support("China", abroad_conditions_met=False), "support_deduction") == 0


def test_support_in_an_unlisted_state_is_refused() -> None:
    assert status(_support("Atlantis"), "support_deduction") == "unsupported"


def _child(birth: str = "2018-05-01", **fields: Any):
    fields = {"residence_state": "Polen", "foreign_child_benefit": False} | fields
    facts = child_facts("k1", birth, **fields) | link_fact("k1", "a")
    return single(40000, facts=facts, children=("k1",), links=(("k1", "a", "own"),))


@pytest.mark.parametrize(
    ("fields", "allowances", "childcare"),
    [
        # 3,414 + 1,464 = 4,878 for one parent; childcare 80 % of 7,000 = 5,600, at most 4,800.
        ({}, "4878", "4800"),
        # China (group 3): half of everything.
        ({"abroad": True, "residence_eu_eea": False, "residence_state": "China"}, "2439", "2400"),
        # Poland (group 2): allowances in full (ECJ C-328/20), childcare cap 4,800 x 75 %.
        ({"abroad": True, "residence_eu_eea": True}, "4878", "3600"),
    ],
)
def test_child_abroad(fields: dict[str, Any], allowances: str, childcare: str) -> None:
    case = _child(childcare_costs="7000", **fields)
    assert euro(case, "child_allowances_full", "k1") == D(allowances)
    assert euro(case, "childcare_expenses") == D(childcare)


@pytest.mark.parametrize(
    ("eu", "state", "expected"),
    [(True, "Polen", "600"), (False, "China", "300"), (False, "Indien", "150")],
)
def test_education_allowance_abroad(eu: bool, state: str, expected: str) -> None:
    # 1,200 for the year, half for one parent = 600; EU in full, group 3 half, group 4 a quarter.
    case = _child(
        "2005-01-01",
        abroad=True,
        residence_eu_eea=eu,
        residence_state=state,
        training_all_year=True,
        education_away_months=12,
    )
    assert euro(case, "education_allowance") == D(expected)


@pytest.mark.parametrize(
    "fields",
    [
        {"foreign_child_benefit": True, "abroad": True, "residence_eu_eea": True},
        {"moved_abroad": True},
        {"abroad": True, "residence_eu_eea": True, "disability_degree": 50},
    ],
)
def test_child_abroad_refused(fields: dict[str, Any]) -> None:
    assert status(_child(**fields), "assessed_income_tax") == "unsupported"


# -- travel and double household abroad --------------------------------------------------------------------


def _work(year: int = 2026, **facts: Any):
    return salaried(50000, facts={f"src.s1.{name}": value for name, value in facts.items()}, year=year)


def test_trip_abroad_to_paris() -> None:
    # Paris 58 / 39. 2 full days 116 + 2 part days 78 = 194; 2 breakfasts x 20 % of 58 = 23.20;
    # one part day with one main meal: 40 % of 58 = 23.20 (below 39).
    # 194 - 23.20 - 23.20 = 147.60.
    case = _work(
        business_travel=True,
        travel_abroad=True,
        travel_three_month_limit_ok=True,
        trip_abroad_items=1,
        trip_abroad_1_place="Frankreich, Paris",
        trip_abroad_1_days_full=2,
        trip_abroad_1_days_partial=2,
        trip_abroad_1_full_breakfast_days=2,
        trip_abroad_1_part_one_main_meal_days=1,
    )
    assert euro(case, "business_travel_expenses", "a") == D("147.60")


@pytest.mark.parametrize(
    ("year", "place", "expected"),
    [
        (2025, "Schweiz", "64"),
        (2026, "Schweiz", "70"),
        (2026, "Schweiz, Bern", "82"),
        (2026, "Grenada", "66"),  # rates of Trinidad und Tobago
        (2026, "Mikronesien", "41"),  # rates of the Philippinen
        (2025, "Afghanistan", "30"),
        (2026, "Luxemburg", "63"),
        (2025, "not_listed", "63"),  # "my country is missing" stands for Luxemburg (page 2 of both letters)
        (2026, "not_listed", "63"),
        (2026, "frankreich__paris", "58"),  # the keys of the table, as the list in the app stores them
        (2026, "schweiz__bern", "82"),
    ],
)
def test_full_day_rates_of_both_letters(year: int, place: str, expected: str) -> None:
    case = _work(
        year,
        business_travel=True,
        travel_abroad=True,
        travel_three_month_limit_ok=True,
        trip_abroad_items=1,
        trip_abroad_1_place=place,
        trip_abroad_1_days_full=1,
    )
    assert euro(case, "business_travel_expenses", "a") == D(expected)


def test_state_without_a_rate_is_refused() -> None:
    # Afghanistan is not in the 2026 letter any more: the traveller has to name Luxemburg.
    facts = {"trip_abroad_items": 1, "trip_abroad_1_place": "Afghanistan", "trip_abroad_1_days_full": 1}
    case = _work(business_travel=True, travel_abroad=True, travel_three_month_limit_ok=True, **facts)
    assert status(case, "business_travel_expenses", "a") == "unsupported"


@pytest.mark.parametrize(
    ("year", "necessary", "expected"),
    [
        # Switzerland, 6 months at 2,500, one full meal day: 2026 capped at 2,000 (12,000 + 70), 2025 the
        # necessary rent without cap (15,000 + 64).
        (2026, False, "12070"),
        (2025, True, "15064"),
    ],
)
def test_double_household_abroad(year: int, necessary: bool, expected: str) -> None:
    case = _work(
        year,
        double_household=True,
        dhh_own_household=True,
        dhh_abroad=True,
        dhh_state="Schweiz",
        dhh_rent_necessary=necessary,
        dhh_rent_monthly="2500",
        dhh_months=6,
        dhh_meal_days_28=1,
    )
    assert euro(case, "double_household_expenses", "a") == D(expected)


# -- together with the package E3j ---------------------------------------------------------------------------


def _italy(income: str, costs: str = "0") -> dict[str, Any]:
    return _items() | _wages("Italien", income, costs=costs)


def test_negative_foreign_wages_lower_the_rate_in_full_euros() -> None:
    # Costs 11,230 without wages: 10,000 above the lump sum already used. Tariff(30,000): y = 1.2201,
    # (211.19931 + 2,397) x 1.2201 + 1,034.87 = 4,217.13 -> 4,217; 14.0566 % x 40,000 = 5,622.64 -> 5,622.
    case = _abroad(_wages("Italien", "0", costs="11230"))
    assert euro(case, "progression_amount") == -10000
    assert euro(case, "tariff_tax") == 5622
    # More foreign costs than taxable income: no tax.
    assert euro(_abroad(_wages("Italien", "0", costs="50000")), "tariff_tax") == 0


def test_mobility_premium_next_to_exempt_foreign_wages() -> None:
    # Domestic commuting 40 km x 200 x 0.38 = 3,040, from km 21 1,520; above the lump sum 1,810. Foreign costs
    # are no deductible work expenses and foreign wages no taxable income (§ 101 EStG): 14 % x 1,520.
    facts = {
        "hh.mobility_premium_request": True,
        "src.s1.commuting_km": 40,
        "src.s1.commuting_days": 200,
        **_italy("20000", "500"),
    }
    case = salaried(13000, facts=facts)
    assert euro(case, "progression_amount") == 19500
    assert euro(case, "mobility_premium") == D("212.80")


def test_tax_free_wages_after_the_retirement_age_with_foreign_wages_are_refused() -> None:
    pension = {
        "tp.a.birth_date": "1955-03-10",
        "tp.a.active_pension_months": 12,
        "src.s1.active_pension_tax_free": "24000",
    }
    assert status(salaried(30000, facts=pension), "tariff_tax") == "complete"
    assert status(salaried(30000, facts=pension | _italy("20000")), "tariff_tax") == "unsupported"


def test_hardship_relief_of_spouses_with_foreign_wages_without_wage_tax() -> None:
    # Shares of the lump sum: 1,230 x 600 / 30,000 = 24.60 and 1,230 x 200 / 20,000 = 12.30.
    # 575.40 + 187.70 = 763.10 for both together; 820 - 763.10 = 56.90.
    facts = _items("a") | _items("b")
    for taxpayer, income, paid in (("a", "600", "60"), ("b", "200", "20")):
        facts |= _item(
            taxpayer, state="Italien", type="wages", method="credit", income=income, tax_paid=paid,
            wage_tax_withheld=False,
        )  # fmt: skip
    case = couple(30000, 20000, facts=facts)
    assert euro(case, "hardship_relief") == D("56.90")
    assert value(case, "assessment_reason").value.numbers[0] == "1"


@pytest.mark.parametrize("facts", [_wages("Italien", "60000"), _credit("Italien", "20000", "3000")])
def test_savings_bonus_looks_only_at_the_taxable_income(facts: dict[str, Any]) -> None:
    # Taxable income 40,000 is the limit; exempt income and the credit do not change it: 20 % of 400.
    assert euro(_abroad(facts | {"tp.a.savings_funds": "400"}), "employee_savings_bonus") == 80


def test_energy_reduction_only_uses_the_tax_left_after_the_foreign_tax_credit() -> None:
    # Tariff(40,000): y = 2.2201, (384.29931 + 2,397) x 2.2201 + 1,034.87 = 7,209.63 -> 7,209.
    # 7 % of 10,000 and half of the consultant costs of 2,000 = 1,700; after the credit of 6,000 1,209 left.
    energy = {
        "hh.energy_objects": 1,
        "hh.energy_1_completion_year": 2026,
        "hh.energy_1_costs": "10000",
        "hh.energy_1_audit_costs": "2000",
        "hh.energy_1_prior_claims": "0",
        "hh.energy_1_certificate": True,
        "hh.energy_1_conditions_met": True,
    }
    assert euro(single(40000, facts=energy), "energy_reduction") == 1700
    case = _abroad(energy | _credit("Italien", "41266", "6000"))
    assert euro(case, "income_tax_foreign_credit") == 6000
    assert euro(case, "energy_reduction") == 1209
    assert euro(case, "assessed_income_tax") == 0
