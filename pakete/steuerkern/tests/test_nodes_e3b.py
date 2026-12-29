"""E3b-2: § 33a Abs. 1, § 33b Abs. 4, § 10 Abs. 1 Nr. 7, Abs. 1a Nr. 2 to 4, § 10b Abs. 1a, § 35c."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from builders import couple, euro, salaried, single, single_parent, status, value

D = Decimal


def _person(number: int, paid: str, **fields: Any) -> dict[str, Any]:
    """Facts of supported person `number`; `fields` are the keys after `hh.support_<n>_`."""
    facts: dict[str, Any] = {
        f"hh.support_{number}_paid": paid,
        f"hh.support_{number}_months": 12,
        f"hh.support_{number}_conditions_met": True,
        f"hh.support_{number}_relation": "spouse",
    }
    facts.update({f"hh.support_{number}_{key}": val for key, val in fields.items()})
    return facts


def _support(*persons: dict[str, Any], paid_total: str | None = None, year: int = 2026, joint: bool = False):
    facts: dict[str, Any] = {"hh.support_persons": len(persons)}
    total = D(0)
    for number, person in enumerate(persons, start=1):
        facts.update(person)
        total += D(person[f"hh.support_{number}_paid"])
    facts["hh.support_paid"] = paid_total if paid_total is not None else str(total)
    if joint:
        return couple(30000, 30000, facts=facts, year=year)
    return salaried(50000, facts={"src.s1.wage_tax": "0", "src.s1.tax_class": "1", **facts}, year=year)


# -- § 33a Abs. 1 and 3: maintenance for a supported person ------------------------------------------------


@pytest.mark.parametrize(
    ("persons", "expected"),
    [
        # Cap 2026 = basic allowance 12,348 EUR.
        ([_person(1, "10000")], "10000"),  # costs below the cap
        ([_person(1, "15000")], "12348"),  # costs above the cap
        ([_person(1, "20000", insurance="1500")], "13848"),  # 12,348 + 1,500 basic insurance contributions
        # Own income 3,000: only the part above 624 counts (2,376): 12,348 - 2,376 = 9,972.
        ([_person(1, "12000", own_income="3000")], "9972"),
        ([_person(1, "12000", own_income="3000", training_aid="1000")], "8972"),  # minus training aid
        ([_person(1, "20000", own_income="624")], "12348"),  # exactly the free amount
        ([_person(1, "20000", own_income="500")], "12348"),  # below the free amount
        ([_person(1, "20000", own_income="20000")], "0"),  # own income exceeds the cap
        # Pro rata: 12,348 * 7 / 12 = 7,203 exactly.
        ([_person(1, "9000", months=7)], "7203"),
        # 12,448 * 7 / 12 = 7,261.33, rounded up to the next full euro (§ 33a Abs. 3 Satz 1): 7,262.
        ([_person(1, "9000", months=7, insurance="100")], "7262"),
        # 12,349 * 5 / 12 = 5,145.41, rounded up: 5,146.
        ([_person(1, "9000", months=5, insurance="1")], "5146"),
        ([_person(1, "9000", months=0)], "0"),
        # Pro rata cap 6,174 (6 months), free amount 624 * 6 / 12 = 312: 6,174 - (1,000 - 312) = 5,486.
        ([_person(1, "10000", months=6, own_income="1000")], "5486"),
    ],
)
def test_support_single_person(persons, expected: str) -> None:
    assert euro(_support(*persons), "support_deduction") == D(expected)


@pytest.mark.parametrize(
    ("own", "others", "expected"),
    [
        ("6000", "6000", "6000"),  # all payments (12,000) below the cap: everything deductible
        ("9000", "9000", "6174"),  # cap 12,348 * 9,000 / 18,000
        ("5000", "15000", "3087"),  # cap 12,348 * 5,000 / 20,000
        ("8000", "9999", "5488.30"),  # 12,348 * 8,000 / 17,999 = 5,488.30 (cents cut)
        ("3000", "0", "3000"),  # nobody else pays
    ],
)
def test_support_several_payers_share_by_their_part(own: str, others: str, expected: str) -> None:
    assert euro(_support(_person(1, own, paid_by_others=others)), "support_deduction") == D(expected)


def test_support_two_persons_add_up() -> None:
    # Person 2: 6 months, cap 6,174, own income 1,000 - 312 = 688 -> 5,486, paid 7,000. Person 1: 10,000.
    assessment = _support(_person(1, "10000"), _person(2, "7000", months=6, own_income="1000"))
    assert euro(assessment, "support_deduction") == D("15486")


def test_support_joint_filing_has_one_cap_per_person_not_doubled() -> None:
    assert euro(_support(_person(1, "14000"), joint=True), "support_deduction") == D("12348")
    assert euro(_support(_person(1, "9000"), _person(2, "9000"), joint=True), "support_deduction") == D(
        "18000"
    )


def test_support_2025_uses_the_basic_allowance_of_the_year() -> None:
    assert euro(_support(_person(1, "15000"), year=2025), "support_deduction") == D("12096")
    assert euro(_support(_person(1, "15000", insurance="1000"), year=2025), "support_deduction") == D("13096")


def test_support_without_the_conditions_gives_nothing() -> None:
    assessment = _support(_person(1, "10000", conditions_met=False))
    assert euro(assessment, "support_deduction") == D("0")


def test_support_reduces_the_income_through_the_burdens() -> None:
    plain = salaried(50000, facts={"src.s1.wage_tax": "0", "src.s1.tax_class": "1"})
    assessment = _support(_person(1, "10000"))
    assert euro(assessment, "extraordinary_burdens") == D("10000")
    assert euro(plain, "income") - euro(assessment, "income") == D("10000")


def test_support_without_any_payment_needs_no_person() -> None:
    assert euro(salaried(50000), "support_deduction") == D("0")


@pytest.mark.parametrize(
    "assessment",
    [
        _support(_person(1, "5000", abroad=True)),  # the state is missing
        _support(_person(1, "5000", relation="friend")),  # unknown relation
        _support(_person(1, "5000"), paid_total="4000"),  # total differs from the listed payments
        _support(_person(1, "-5", months=12), paid_total="-5"),  # negative amount
        salaried(50000, facts={"hh.support_paid": "100", "hh.support_persons": 0}),  # payment without person
    ],
)
def test_support_cases_that_are_not_supported(assessment) -> None:
    assert status(assessment, "support_deduction") == "unsupported"
    assert status(assessment, "assessed_income_tax") == "unsupported"


def test_support_payment_without_persons_count_is_incomplete() -> None:
    assessment = salaried(50000, facts={"hh.support_paid": "100"})
    result = value(assessment, "support_deduction")
    assert result.status.label == "incomplete"
    assert "hh.support_persons" in result.missing


def test_support_missing_details_of_a_person_are_incomplete() -> None:
    assessment = salaried(50000, facts={"hh.support_paid": "100", "hh.support_persons": 1})
    result = value(assessment, "support_deduction")
    assert result.status.label == "incomplete"
    assert "hh.support_1_paid" in result.missing


# -- § 33b Abs. 4: survivors lump sum ----------------------------------------------------------------------


def test_survivors_lump_sum_single() -> None:
    assert euro(salaried(50000, facts={"tp.a.survivors_pension": True}), "survivors_lump_sum", "a") == D(
        "370"
    )
    assert euro(salaried(50000), "survivors_lump_sum", "a") == D("0")
    assert euro(salaried(50000, facts={"tp.a.survivors_pension": True}), "extraordinary_burdens") == D("370")


def test_survivors_lump_sum_joint_is_per_spouse() -> None:
    both = couple(30000, 30000, facts={"tp.a.survivors_pension": True, "tp.b.survivors_pension": True})
    one = couple(30000, 30000, facts={"tp.b.survivors_pension": True})
    assert euro(both, "extraordinary_burdens") == D("740")
    assert euro(one, "extraordinary_burdens") == D("370")


# -- § 10 Abs. 1 Nr. 7: own first vocational training -----------------------------------------------------


@pytest.mark.parametrize(
    ("costs", "expected"), [("4000", "4000"), ("6000", "6000"), ("7500", "6000"), ("0", "0")]
)
def test_vocational_training_cap_single(costs: str, expected: str) -> None:
    assessment = salaried(50000, facts={"tp.a.vocational_training_costs": costs})
    assert euro(assessment, "vocational_training_deduction") == D(expected)


def test_vocational_training_cap_applies_per_spouse() -> None:
    facts = {"tp.a.vocational_training_costs": "7000", "tp.b.vocational_training_costs": "5000"}
    assert euro(couple(30000, 30000, facts=facts), "vocational_training_deduction") == D("11000")


def test_vocational_training_replaces_the_lump_sum() -> None:
    small = salaried(50000, facts={"tp.a.vocational_training_costs": "20"})
    large = salaried(50000, facts={"tp.a.vocational_training_costs": "4000"})
    assert euro(small, "special_expenses_lump_sum") == D("36")  # 20 EUR of expenses: the lump sum is higher
    assert euro(large, "special_expenses_lump_sum") == D("0")
    assert euro(large, "special_expenses") - euro(salaried(50000), "special_expenses") == D(
        "3964"
    )  # 4,000 - 36


def test_vocational_training_negative_is_not_supported() -> None:
    assessment = salaried(50000, facts={"tp.a.vocational_training_costs": "-1"})
    assert status(assessment, "vocational_training_deduction") == "unsupported"


# -- § 10 Abs. 1a Nr. 2 to 4 -----------------------------------------------------------------------------


def test_transfer_support_has_no_cap() -> None:
    assert euro(
        salaried(50000, facts={"tp.a.transfer_support_paid": "8000"}), "transfer_support_deduction"
    ) == D("8000")
    joint = couple(
        30000, 30000, facts={"tp.a.transfer_support_paid": "1000", "tp.b.transfer_support_paid": "2000"}
    )
    assert euro(joint, "transfer_support_deduction") == D("3000")


def test_equalisation_payments_add_nr_3_and_nr_4() -> None:
    facts = {"tp.a.equalisation_avoidance_paid": "3000", "tp.a.equalisation_paid_taxed": "2000"}
    assert euro(salaried(50000, facts=facts), "equalisation_deduction") == D("5000")
    joint = couple(30000, 30000, facts={**facts, "tp.b.equalisation_paid_taxed": "700"})
    assert euro(joint, "equalisation_deduction") == D("5700")


def test_lifetime_and_equalisation_payments_are_special_expenses_and_replace_the_lump_sum() -> None:
    facts = {"tp.a.transfer_support_paid": "8000", "tp.a.equalisation_paid_taxed": "1000"}
    assessment = salaried(50000, facts=facts)
    assert euro(assessment, "special_expenses_lump_sum") == D("0")
    assert euro(assessment, "special_expenses") - euro(salaried(50000), "special_expenses") == D(
        "8964"
    )  # 9,000 - 36
    assert euro(
        salaried(50000, facts={"tp.a.transfer_support_paid": "20"}), "special_expenses_lump_sum"
    ) == D("36")


# -- § 10b Abs. 1a: foundation donations --------------------------------------------------------------------


def _foundation(filing: str = "single", **facts: str) -> Any:
    own = {f"hh.foundation_{key}": val for key, val in facts.items()}
    if filing == "joint":
        return couple(3000000, 0, facts=own)
    return salaried(3000000, facts=own)


def test_foundation_donations() -> None:
    # 300,000 this year and 100,000 open from earlier years, 250,000 chosen; ordinary caps do not matter.
    case = _foundation(donations="300000", carried="100000", used_nine_years="200000", deduct="250000")
    assert euro(case, "foundation_donations_deduction") == 250000
    assert euro(case, "donations_deduction") == 0
    assert euro(case, "special_expenses") == 250000
    assert euro(_foundation(), "foundation_donations_deduction") == 0
    assert status(_foundation(donations="5000"), "foundation_donations_deduction") == "incomplete"


def test_foundation_donations_limit_of_ten_years() -> None:
    # Example of the letter of 18.12.2008: 200,000 used before, so 800,000 are left of 1 million.
    facts = {"donations": "1200000", "carried": "100000", "used_nine_years": "200000"}
    assert euro(_foundation(**facts, deduct="800000"), "foundation_donations_deduction") == 800000
    assert status(_foundation(**facts, deduct="800001"), "foundation_donations_deduction") == "unsupported"
    joint = _foundation("joint", **facts, deduct="1300000")
    assert euro(joint, "foundation_donations_deduction") == 1300000
    too_much = _foundation(donations="5000", deduct="5001")
    assert status(too_much, "foundation_donations_deduction") == "unsupported"


# -- § 35c: energy efficiency measures ---------------------------------------------------------------------


def _energy(
    completion: int, costs: str, *, audit: str = "0", prior: str = "0", **fields: Any
) -> dict[str, Any]:
    facts: dict[str, Any] = {
        "hh.energy_objects": 1,
        "hh.energy_1_completion_year": completion,
        "hh.energy_1_costs": costs,
        "hh.energy_1_audit_costs": audit,
        "hh.energy_1_prior_claims": prior,
        "hh.energy_1_certificate": True,
        "hh.energy_1_conditions_met": True,
    }
    facts.update({f"hh.energy_1_{key}": val for key, val in fields.items()})
    return facts


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        (_energy(2026, "30000"), "2100"),  # year of completion: 7 %
        (_energy(2025, "30000"), "2100"),  # following year: 7 %
        (_energy(2024, "30000"), "1800"),  # second following year: 6 %
        (_energy(2023, "30000"), "0"),  # claim period over
        (_energy(2026, "30000", audit="1000"), "2600"),  # plus 50 % of the consultant costs in the first year
        (_energy(2025, "30000", audit="1000"), "2100"),  # consultant costs only in the year of completion
        (_energy(2026, "250000"), "14000"),  # 7 % = 17,500 capped at 14,000
        (_energy(2025, "250000"), "14000"),
        (_energy(2024, "250000"), "12000"),  # 6 % = 15,000 capped at 12,000
        # BMF 21.08.2025, example 10: 1,500 + 15,050, at most 14,000 with the consultant costs.
        (_energy(2026, "215000", audit="3000"), "14000"),
        (_energy(2026, "100000", audit="10000"), "12000"),  # 7,000 + 5,000
        (_energy(2026, "30000", prior="38000"), "2000"),  # 40,000 total cap leaves 2,000 of the 2,100
        (_energy(2026, "30000", prior="40000"), "0"),
        # Share 1/3: 90,000 / 3 = 30,000, 7 % = 2,100; caps 14,000 / 3 = 4,666.66 and 40,000 / 3 = 13,333.33.
        (_energy(2026, "90000", co_owned=True, share_own=1, share_whole=3), "2100"),
        (_energy(2026, "300000", co_owned=True, share_own=1, share_whole=3), "4666.66"),
        (_energy(2026, "300000", prior="12000", co_owned=True, share_own=1, share_whole=3), "1333.33"),
        (_energy(2026, "30000", certificate=False), "0"),  # no certificate of the specialist company
        (_energy(2026, "30000", conditions_met=False), "0"),
        ({}, "0"),  # no object
    ],
)
def test_energy_reduction_amounts_2026(facts: dict[str, Any], expected: str) -> None:
    assert euro(single(300000, facts=facts), "energy_reduction") == D(expected)


def test_energy_reduction_2025() -> None:
    assessment = single(300000, facts=_energy(2025, "30000", audit="1000"), year=2025)
    assert euro(assessment, "energy_reduction") == D("2600")
    assert euro(single(300000, facts=_energy(2023, "30000"), year=2025), "energy_reduction") == D("1800")


def test_energy_reduction_lowers_the_assessed_tax() -> None:
    plain = single(50000)
    assessment = single(50000, facts=_energy(2026, "30000", audit="1000"))
    assert euro(plain, "tariff_tax") == D("10548")
    assert euro(plain, "assessed_income_tax") == D("10548")
    assert euro(assessment, "assessed_income_tax") == D("7948")  # 10,548 - 2,100 - 500


def test_energy_reduction_is_limited_to_the_tax() -> None:
    assessment = single(12500, facts=_energy(2026, "30000"))
    assert euro(assessment, "tariff_tax") == D("21")
    assert euro(assessment, "energy_reduction") == D("21")
    assert euro(assessment, "assessed_income_tax") == D("0")


def test_energy_reduction_comes_after_the_household_reduction() -> None:
    # Tax 21: the household reduction (20 % of 1,000 = 200) takes all of it, nothing is left for § 35c.
    low = single(12500, facts={**_energy(2026, "30000"), "hh.household_services": "1000"})
    assert euro(low, "household_reduction") == D("21")
    assert euro(low, "energy_reduction") == D("0")
    # Tax 10,548: craftsmen 200 first, then 2,100 of § 35c.
    high = single(50000, facts={**_energy(2026, "30000"), "hh.craftsmen_labour": "1000"})
    assert euro(high, "household_reduction") == D("200")
    assert euro(high, "energy_reduction") == D("2100")
    assert euro(high, "assessed_income_tax") == D("8248")  # 10,548 - 200 - 2,100


def test_energy_reduction_of_two_objects_adds_up() -> None:
    facts = {
        **_energy(2026, "10000"),
        "hh.energy_objects": 2,
        "hh.energy_2_completion_year": 2025,
        "hh.energy_2_costs": "20000",
        "hh.energy_2_certificate": True,
        "hh.energy_2_conditions_met": True,
    }
    assert euro(single(300000, facts=facts), "energy_reduction") == D("2100")  # 700 + 1,400


def test_energy_reduction_inside_the_child_allowance_comparison() -> None:
    facts = _energy(2026, "30000")
    plain = single_parent(60000)
    assessment = single_parent(60000, facts=facts)
    assert status(assessment, "assessed_income_tax") == "complete"
    assert euro(plain, "assessed_income_tax") - euro(assessment, "assessed_income_tax") == D("2100")


@pytest.mark.parametrize(
    "facts",
    [
        _energy(2026, "30000", co_owned=True, ownership_changed=True),
        _energy(2026, "30000", co_owned=True, share_own=3, share_whole=2),
        _energy(2027, "30000"),  # completed after the assessment year
        _energy(2026, "-1"),
    ],
)
def test_energy_cases_that_are_not_supported(facts: dict[str, Any]) -> None:
    assert status(single(50000, facts=facts), "energy_reduction") == "unsupported"
    assert status(single(50000, facts=facts), "assessed_income_tax") == "unsupported"


def test_energy_object_without_completion_year_is_incomplete() -> None:
    result = value(single(50000, facts={"hh.energy_objects": 1}), "energy_reduction")
    assert result.status.label == "incomplete"
    assert "hh.energy_1_completion_year" in result.missing
