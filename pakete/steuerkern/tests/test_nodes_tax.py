"""Tax nodes: taxable income, tariff, reductions, surcharges, credits, § 31 comparison, § 46 reasons."""

from __future__ import annotations

from decimal import Decimal

import pytest
from builders import bmf_record, couple, euro, salaried, single, single_parent, status, value
from steuerkern.engine import Engine
from steuerkern.geld import Euro
from steuerkern.nodes.tax import Balance, hardship_relief_amount

D = Decimal


@pytest.mark.parametrize(
    ("side", "expected"),
    [
        ("0", "0"),  # nothing
        ("300", "300"),  # up to 410: all of it is relieved
        ("410", "410"),  # at the threshold
        ("500", "320"),  # 820 - 500
        ("819", "1"),  # 820 - 819
        ("820", "0"),  # at the upper limit
        ("2000", "0"),  # above
    ],
)
def test_hardship_relief_amount(side: str, expected: str) -> None:
    assert hardship_relief_amount(Euro(side), Euro("410"), Euro("820")) == Euro(expected)


@pytest.mark.parametrize("taxable", ["0", "12349", "50000", "116603", "277825"])
def test_tariff_tax_matches_bmf_single(taxable: str) -> None:
    # The wage is chosen so that the taxable income equals the BMF record input.
    record = bmf_record(taxable)
    assert euro(single(taxable), "taxable_income") == D(taxable)
    assert euro(single(taxable), "tariff_tax") == D(str(record["expected"]["income"]))


@pytest.mark.parametrize("taxable", ["35600", "87676", "100000", "149938"])
def test_tariff_tax_matches_bmf_joint(taxable: str) -> None:
    record = bmf_record(taxable, joint=True)
    assessment = couple(int(taxable) + 2532 - 20000, 20000)
    assert euro(assessment, "taxable_income") == D(taxable)
    assert euro(assessment, "tariff_tax") == D(str(record["expected"]["income"]))


@pytest.mark.parametrize("taxable", ["116603", "116604", "116607", "277825"])
def test_solidarity_matches_bmf_single(taxable: str) -> None:
    record = bmf_record(taxable)
    assert euro(single(taxable), "solidarity_surcharge") == D(str(record["expected"]["solidarity"]))


@pytest.mark.parametrize("taxable", ["149938", "233214"])
def test_solidarity_matches_bmf_joint(taxable: str) -> None:
    record = bmf_record(taxable, joint=True)
    assessment = couple(int(taxable) + 2532 - 20000, 20000)
    assert euro(assessment, "solidarity_surcharge") == D(str(record["expected"]["solidarity"]))


def test_taxable_income_is_rounded_down_to_full_euros() -> None:
    # Wage 51266.99 -> income 50000.99 (lump sums are whole euros) -> taxable 50000 (§ 32a Abs. 1 Satz 1).
    assert euro(salaried("51266.99", facts={"src.s1.tax_class": "1"}), "taxable_income") == D(50000)


def test_taxable_income_never_negative() -> None:
    assert euro(salaried(500, facts={"src.s1.tax_class": "1"}), "taxable_income") == D(0)


def test_church_tax_rates_by_state() -> None:
    # Tariff tax of 50,000 = 10,548 (BMF); BW 8 % = 843.84; NW 9 % = 949.32.
    assert euro(single(50000, church=(True, "BW")), "church_tax") == D("843.84")
    assert euro(single(50000, church=(True, "NW")), "church_tax") == D("949.32")


def test_church_tax_zero_without_membership() -> None:
    assert euro(single(50000), "church_tax") == D(0)


def test_church_tax_joint_both_members_same_state() -> None:
    # Joint 100,000: tax 21,096 (BMF); BY 8 % = 1,687.68.
    assert euro(couple(60000, 42532, church=(True, "BY")), "church_tax") == D("1687.68")


def test_church_tax_joint_states_with_different_rates_is_unsupported() -> None:
    assessment = couple(60000, 42532, church=(True, "NW"), facts={"tp.b.state": "BW"})
    assert status(assessment, "church_tax") == "unsupported"


def test_church_tax_unknown_state_is_unsupported() -> None:
    assert status(single(50000, church=(True, "XX")), "church_tax") == "unsupported"


def test_church_tax_member_without_state_is_incomplete() -> None:
    assert status(single(50000, facts={"tp.a.church_member": True}), "church_tax") == "incomplete"


def test_household_reduction_below_caps() -> None:
    # 20 % of 1,000 minijob + 2,000 services + 3,000 craftsmen = 200 + 400 + 600 = 1,200.
    facts = {"hh.household_minijob": "1000", "hh.household_services": "2000", "hh.craftsmen_labour": "3000"}
    assessment = single(50000, facts=facts)
    assert euro(assessment, "household_reduction") == D(1200)
    assert euro(assessment, "assessed_income_tax") == D(9348)  # 10,548 - 1,200


def test_household_reduction_at_caps() -> None:
    # 20 % of 5,000 = 1,000 -> cap 510; 20 % of 30,000 = 6,000 -> 4,000; 20 % of 10,000 = 2,000 -> 1,200.
    facts = {"hh.household_minijob": "5000", "hh.household_services": "30000", "hh.craftsmen_labour": "10000"}
    facts["hh.shared_household"] = False
    assessment = single(50000, facts=facts)
    assert euro(assessment, "household_reduction") == D(5710)  # 510 + 4000 + 1200
    assert euro(assessment, "assessed_income_tax") == D(4838)  # 10,548 - 5,710


def test_household_reduction_limited_by_tax() -> None:
    # Tax of 14,000 taxable = 256 (BMF-calculated tariff); 20 % of 5,000 = 1,000 > 256.
    assessment = single(14000, facts={"hh.household_services": "5000"})
    assert euro(assessment, "household_reduction") == D(256)
    assert euro(assessment, "assessed_income_tax") == D(0)


def test_party_donation_reduction_half_up_to_basis() -> None:
    # 1,000 party donations: 50 % = 500 reduction; 1,000 is below the 3,300 basis so no special expense.
    assessment = single(50000, facts={"hh.party_donations": "1000"})
    assert euro(assessment, "party_donation_reduction") == D(500)
    assert euro(assessment, "assessed_income_tax") == D(10048)  # 10,548 - 500


def test_party_donation_excess_goes_to_special_expenses() -> None:
    # 5,000 party donations: reduction 50 % of 3,300 = 1,650; excess 1,700 deducted under § 10b Abs. 2.
    assessment = salaried(52930, facts={"src.s1.tax_class": "1", "hh.party_donations": "5000"})
    assert euro(assessment, "party_donation_reduction") == D(1650)
    assert euro(assessment, "donations_deduction") == D(1700)
    assert euro(assessment, "taxable_income") == D(
        50000
    )  # wage 52,930 - 1,230 = 51,700; actual 1,700 replaces the 36 lump sum


def test_party_donation_reduction_above_tax_is_unsupported() -> None:
    # Tariff tax of 14,000 is 256; 50 % of 1,000 = 500 exceeds it.
    assessment = single(14000, facts={"hh.party_donations": "1000"})
    assert status(assessment, "party_donation_reduction") == "unsupported"
    assert status(assessment, "assessed_income_tax") == "unsupported"


def test_foreign_tax_is_unsupported() -> None:
    assert status(single(50000, facts={"hh.foreign_tax_paid": "10"}), "assessed_income_tax") == "unsupported"


@pytest.mark.parametrize(
    "facts",
    [
        {"hh.eu_spouse_or_unlimited_by_application": True},
    ],
)
def test_unmodelled_cases_are_unsupported_not_ignored(facts: dict[str, object]) -> None:
    assert status(single(50000, facts=facts), "assessed_income_tax") == "unsupported"
    assert status(single(50000, facts=facts), "balance") == "unsupported"


def test_unmodelled_case_inputs_default_to_off() -> None:
    assert status(
        single(50000, facts={"hh.support_paid": "0", "hh.eu_spouse_or_unlimited_by_application": False}),
        "balance",
    ) != ("unsupported")


def test_balance_signs() -> None:
    # Tax 10,548 minus wage tax 10,000 = +548 payment; with wage tax 11,000 = -452 refund.
    assert value(single(50000, wage_tax="10000"), "balance").value.income_tax == Euro("548")
    assert value(single(50000, wage_tax="11000"), "balance").value.income_tax == Euro("-452")


def test_balance_total_with_surcharges() -> None:
    # Single 116,603: tax 37,837, soli 2,080.95 (BMF). Withheld 37,000 / 2,000 / 0 -> 837 + 80.95.
    assessment = single(116603, wage_tax="37000", facts={"src.s1.solidarity_withheld": "2000"})
    balance = value(assessment, "balance").value
    assert isinstance(balance, Balance)
    assert balance.income_tax == Euro("837")
    assert balance.solidarity == Euro("80.95")
    assert balance.total == Euro("917.95")


def test_missing_wage_tax_is_incomplete_and_named() -> None:
    assessment = salaried(51266, facts={"src.s1.tax_class": "1"})
    result = Engine(assessment).value("balance")
    assert result.status.label == "incomplete"
    assert "src.s1.wage_tax" in result.missing


# --- § 31 comparison -------------------------------------------------------------------------


def test_child_allowance_not_granted_when_benefit_is_better() -> None:
    # Single parent, income 30,000: tax 4,217 vs 2,883 with allowance 4,878 -> saving 1,334 < benefit 1,554.
    assessment = single_parent(35526)
    assert euro(assessment, "child_allowances") == D(0)
    assert euro(assessment, "child_benefit_addition") == D(0)
    assert euro(assessment, "assessed_income_tax") == D(4217)


def test_child_allowance_granted_when_saving_is_better() -> None:
    # Income 90,000: tax 26,664 vs 24,615 -> saving 2,049 > benefit 1,554 -> allowance, benefit added.
    assessment = single_parent(95526)
    assert euro(assessment, "child_allowances") == D(4878)
    assert euro(assessment, "child_benefit_addition") == D(1554)
    assert euro(assessment, "taxable_income") == D(85122)  # 90,000 - 4,878
    assert euro(assessment, "assessed_income_tax") == D(26169)  # 24,615 + 1,554


def test_child_allowance_with_other_parent_full_share() -> None:
    # Share 2: allowance 9,756, benefit 3,108; at income 90,000 the saving is far above the benefit.
    assessment = single_parent(95526, other_parent_full_share=True)
    assert euro(assessment, "child_allowances") == D(9756)
    assert euro(assessment, "child_benefit_addition") == D(3108)


def test_surcharge_context_always_deducts_allowances() -> None:
    # § 51a Abs. 2: with the benefit better, the assessment has no allowance but the surcharge base has.
    assessment = single_parent(35526)
    engine = Engine(assessment)
    assert engine.value("child_allowances", None, "assessment").value == Euro(0)
    assert engine.value("child_allowances", None, "surcharge").value == Euro(4878)
    assert engine.value("child_allowances", None, "without_child_allowance").value == Euro(0)
    assert engine.value("assessed_income_tax", None, "surcharge").value == Euro("2883")


def test_church_tax_uses_surcharge_base_even_when_benefit_wins() -> None:
    # Base 2,883 (tax with allowance, no benefit): NW 9 % = 259.47; assessed tax itself is 4,217.
    assessment = single_parent(35526, church=(True, "NW"))
    assert euro(assessment, "church_tax") == D("259.47")
    assert euro(assessment, "assessed_income_tax") == D(4217)


def test_solidarity_base_excludes_child_benefit_addition() -> None:
    # Tax with allowance 24,615 -> soli 11.9 % of (24,615 - 20,350) = 507.53 (benefit 1,554 not in base).
    assert euro(single_parent(95526), "solidarity_surcharge") == D("507.53")


def test_joint_two_children_first_granted_second_not() -> None:
    # Income 87,676 (BMF joint: 16,900). Child 1: 9,756 -> taxable 77,920 -> 13,764: saving 3,136 > 3,108.
    # Child 2: 68,164 -> 10,792: saving 2,972 < 3,108 -> not granted.
    facts: dict = {}
    for cid, birth in (("k1", "2015-05-01"), ("k2", "2018-05-01")):
        facts.update({f"child.{cid}.birth_date": birth, f"child.{cid}.child_benefit_months": 12})
        facts[f"link.{cid}.a.other_parent_full_share"] = False
    assessment = couple(
        60208, 30000, facts=facts, children=("k1", "k2"), links=(("k1", "a", "own"), ("k2", "a", "own"))
    )
    assert euro(assessment, "income") == D(87676)
    assert euro(assessment, "child_allowances") == D(9756)
    assert euro(assessment, "taxable_income") == D(77920)
    assert euro(assessment, "tariff_tax") == D(13764)
    assert euro(assessment, "child_benefit_addition") == D(3108)
    assert euro(assessment, "assessed_income_tax") == D(16872)  # 13,764 + 3,108
    checks = value(assessment, "child_allowance_test").value
    assert checks["k1"].granted
    assert not checks["k2"].granted
    assert checks["k1"].saving == Euro("3136")
    assert checks["k2"].saving == Euro("2972")


def test_children_are_tested_in_birth_order_not_id_order() -> None:
    # Same as above with ids swapped: the older child (id "z") is tested first and is granted.
    facts: dict = {}
    for cid, birth in (("z", "2015-05-01"), ("a1", "2018-05-01")):
        facts.update({f"child.{cid}.birth_date": birth, f"child.{cid}.child_benefit_months": 12})
        facts[f"link.{cid}.a.other_parent_full_share"] = False
    assessment = couple(
        60208, 30000, facts=facts, children=("a1", "z"), links=(("a1", "a", "own"), ("z", "a", "own"))
    )
    checks = value(assessment, "child_allowance_test").value
    assert checks["z"].granted
    assert not checks["a1"].granted


# --- § 46 Abs. 2 -----------------------------------------------------------------------------


def _reason(assessment):
    result = value(assessment, "assessment_reason").value
    return result.kind, result.numbers


def test_reason_application_for_plain_employee() -> None:
    assert _reason(single(30000)) == ("application", ())


def test_reason_class_six_is_nr_2() -> None:
    assert _reason(single(30000, tax_class="6")) == ("mandatory", ("2",))


def test_reason_two_sources_need_flag_and_give_nr_2() -> None:
    facts = {"src.s2.gross_wage": "5000", "src.s2.tax_class": "1", "src.s2.wage_tax": "0"}
    assessment = single(
        30000, facts={**facts, "tp.a.concurrent_employment": True}, sources=(("s1", "a"), ("s2", "a"))
    )
    assert _reason(assessment) == ("mandatory", ("2",))
    not_concurrent = single(
        30000, facts={**facts, "tp.a.concurrent_employment": False}, sources=(("s1", "a"), ("s2", "a"))
    )
    assert _reason(not_concurrent) == ("application", ())


def test_reason_two_sources_without_flag_is_incomplete() -> None:
    facts = {"src.s2.gross_wage": "5000", "src.s2.tax_class": "1", "src.s2.wage_tax": "0"}
    assessment = single(30000, facts=facts, sources=(("s1", "a"), ("s2", "a")))
    assert status(assessment, "assessment_reason") == "incomplete"


@pytest.mark.parametrize(
    ("wage", "expected"),
    [
        (13614, ("application", ())),  # wages 13,614 are not above the threshold 13,614
        (13615, ("mandatory", ("3",))),  # 1 EUR above
    ],
)
def test_reason_refund_nr_3_threshold(wage: int, expected: tuple) -> None:
    assessment = salaried(
        wage, facts={"src.s1.tax_class": "1", "src.s1.wage_tax": "0", "tp.a.health_refunds": "500"}
    )
    assert _reason(assessment) == expected


def test_reason_refund_up_to_410_is_no_reason() -> None:
    assessment = salaried(
        30000, facts={"src.s1.tax_class": "1", "src.s1.wage_tax": "0", "tp.a.health_refunds": "410"}
    )
    assert _reason(assessment) == ("application", ())


@pytest.mark.parametrize(
    ("classes", "expected"),
    [
        (("3", "5"), ("mandatory", ("3a",))),  # class V
        (("6", "3"), ("mandatory", ("2", "3a"))),  # class VI is also Nr. 2
        (("4f", "4f"), ("mandatory", ("3a",))),  # IV with factor
        (("4", "4"), ("application", ())),  # plain IV/IV
    ],
)
def test_reason_joint_classes_nr_3a(classes: tuple[str, str], expected: tuple) -> None:
    assert _reason(couple(40000, 30000, classes=classes)) == expected


def test_reason_allowance_on_card_nr_4() -> None:
    assessment = single(30000, facts={"src.s1.allowance_on_card": True})
    assert _reason(assessment) == ("mandatory", ("4",))


def test_reason_allowance_on_card_below_threshold() -> None:
    assessment = salaried(10000, facts={"src.s1.tax_class": "1", "src.s1.allowance_on_card": True})
    assert _reason(assessment) == ("application", ())
