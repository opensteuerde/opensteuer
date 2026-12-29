"""E3c: widow and special splitting, § 26 checks, separate assessment, allowance transfers, month splits.

Expected values are computed by hand from the statute (§ 32a, § 32 Abs. 6, § 31, § 10 Abs. 1 Nr. 5) and, for
the tariff, equal to the BMF calculator fixtures (splitting 2026: 100,000 -> 21,096; 2025: 100,000 -> 21,382).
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
    single,
    single_parent,
    status,
    value,
    with_facts,
)

D = Decimal

WIDOW = {"tp.a.spouse_death_date": "2025-03-10", "tp.a.joint_conditions_at_death": True}
WIDOW_2025 = {"tp.a.spouse_death_date": "2024-03-10", "tp.a.joint_conditions_at_death": True}
DISSOLVED = {
    "tp.a.marriage_dissolved_date": "2026-05-20",
    "tp.a.joint_conditions_before_dissolution": True,
    "tp.a.former_spouse_remarried": True,
    "tp.a.former_spouse_new_marriage_qualifies": True,
}


# -- widow splitting (§ 32a Abs. 6 Satz 1 Nr. 1) -------------------------------------------------------


def test_widow_splitting_uses_the_splitting_tariff() -> None:
    # taxable 100,000: half 50,000, tax(50,000) = 10,548, doubled = 21,096 (basic tariff: 30,864)
    assert euro(single(100000, facts=WIDOW), "taxable_income") == D(100000)
    assert euro(single(100000, facts=WIDOW), "tariff_tax") == D(21096)
    assert euro(single(100000), "tariff_tax") == D(30864)


def test_widow_splitting_2025() -> None:
    assert euro(single(100000, facts=WIDOW_2025, year=2025), "tariff_tax") == D(21382)


@pytest.mark.parametrize(
    "facts",
    [
        {**WIDOW, "tp.a.joint_conditions_at_death": False},  # conditions of § 26 not met at the death
        {"tp.a.spouse_death_date": "2024-03-10", "tp.a.joint_conditions_at_death": True},  # two years ago
    ],
)
def test_no_widow_splitting_without_its_conditions(facts: dict[str, object]) -> None:
    assert euro(single(100000, facts=facts), "tariff_tax") == D(30864)


def test_widow_who_married_again_or_without_fact_is_not_computed() -> None:
    assert status(single(100000, facts={**WIDOW, "tp.a.married_again": True}), "tariff_tax") == "unsupported"
    missing = single(100000, facts={"tp.a.spouse_death_date": "2025-03-10"})
    result = value(missing, "tariff_tax")
    assert result.status.label == "incomplete"
    assert result.missing == ("tp.a.joint_conditions_at_death",)


def test_widow_splitting_halves_the_solidarity_threshold() -> None:
    # the splitting tariff doubles the exemption limit (§ 3 Abs. 3 SolZG): 21,096 pays nothing, 30,864 pays
    assert euro(single(100000, facts=WIDOW), "solidarity_surcharge") == D(0)
    assert euro(single(100000), "solidarity_surcharge") > D(0)


def test_survivor_in_the_year_of_death_cannot_file_as_single() -> None:
    facts = {"tp.a.spouse_death_date": "2026-03-10", "tp.a.joint_conditions_at_death": True}
    assert status(single(100000, facts=facts), "tariff_tax") == "unsupported"
    separated = {**facts, "tp.a.joint_conditions_at_death": False}
    assert euro(single(100000, facts=separated), "tariff_tax") == D(30864)


# -- special splitting (Nr. 2) ---------------------------------------------------------------------------


def test_special_splitting_in_the_year_of_dissolution() -> None:
    assert euro(single(100000, facts=DISSOLVED), "tariff_tax") == D(21096)


@pytest.mark.parametrize(
    "key",
    [
        "tp.a.joint_conditions_before_dissolution",
        "tp.a.former_spouse_remarried",
        "tp.a.former_spouse_new_marriage_qualifies",
    ],
)
def test_special_splitting_needs_all_three_conditions(key: str) -> None:
    assert euro(single(100000, facts={**DISSOLVED, key: False}), "tariff_tax") == D(30864)


def test_special_splitting_not_in_the_next_year() -> None:
    facts = {**DISSOLVED, "tp.a.marriage_dissolved_date": "2025-05-20"}
    assert euro(single(100000, facts=facts), "tariff_tax") == D(30864)


# -- § 26: choice of the assessment and validation ------------------------------------------------------


def test_joint_assessment_keeps_the_splitting_tariff() -> None:
    assert value(couple(60000, 40000), "splitting_tariff").value is True
    assert value(single(60000, filing="separate"), "splitting_tariff").value is False


@pytest.mark.parametrize("filing", ["joint", "separate"])
def test_spouses_without_the_conditions_of_26_are_rejected(filing: str) -> None:
    facts = {"tp.a.marriage_conditions_in_year": False}
    if filing == "joint":
        assessment = couple(60000, 40000, facts=facts)
    else:
        assessment = single(60000, facts=facts, filing="separate")
    assert status(assessment, "tariff_tax") == "unsupported"


def test_single_assessment_of_spouses_with_the_conditions_is_rejected() -> None:
    assert (
        status(single(60000, facts={"tp.a.marriage_conditions_in_year": True}), "tariff_tax") == "unsupported"
    )


def test_remarriage_in_the_year_of_dissolution_uses_the_new_marriage() -> None:
    facts = {"tp.a.marriage_dissolved_date": "2026-02-01", "tp.a.married_again": True}
    assert value(couple(60000, 40000, facts=facts), "splitting_tariff").value is True


def test_spouses_divorced_in_the_year_keep_the_choice_of_26() -> None:
    # § 26 Abs. 1 Satz 1 Nr. 3 EStG: conditions met at some time in the year are enough; Satz 2: exception.
    facts = {
        "tp.a.marriage_dissolved_date": "2026-02-01",
        "tp.a.joint_conditions_before_dissolution": True,
        "tp.a.former_spouse_remarried": False,
    }
    assert value(couple(60000, 40000, facts=facts), "splitting_tariff").value is True
    assert value(single(60000, facts=facts, filing="separate"), "splitting_tariff").value is False

    remarried = {**facts, "tp.a.former_spouse_remarried": True}
    displaced = {**remarried, "tp.a.former_spouse_new_marriage_qualifies": True}
    not_displaced = {**remarried, "tp.a.former_spouse_new_marriage_qualifies": False}
    assert status(couple(60000, 40000, facts=displaced), "splitting_tariff") == "unsupported"
    assert value(couple(60000, 40000, facts=not_displaced), "splitting_tariff").value is True

    separated = {**facts, "tp.a.joint_conditions_before_dissolution": False}
    assert status(couple(60000, 40000, facts=separated), "splitting_tariff") == "unsupported"


def test_mandatory_assessment_after_marriage_ended_and_remarriage() -> None:
    facts = {"tp.a.spouse_death_date": "2026-02-01", "tp.a.married_again": True}
    reason = value(couple(60000, 40000, facts=facts), "assessment_reason").value
    assert reason.kind == "mandatory"
    assert "6" in reason.numbers
    assert "6" not in value(couple(60000, 40000), "assessment_reason").value.numbers


# -- § 26a: separate assessment ------------------------------------------------------------------------


def _separate(facts: dict[str, object]):  # type: ignore[no-untyped-def]
    return single(60000, facts=facts, filing="separate")


def test_separate_assessment_takes_the_expenses_the_taxpayer_bore() -> None:
    # § 26a Abs. 2 Satz 1: the entered 2,000 EUR craftsmen labour give 20 % = 400
    assert euro(_separate({"hh.craftsmen_labour": "2000"}), "household_reduction") == D(400)


def test_separate_assessment_with_half_each_application() -> None:
    # Satz 2: total 2,001.01 of both spouses, half 1,000.50 (cents rounded down), 20 % = 200.10
    facts = {"hh.craftsmen_labour": "2001.01", "hh.separate_expenses_halved": True}
    assert euro(_separate(facts), "household_reduction") == D("200.10")
    donation = {"hh.donations": "1000", "hh.separate_expenses_halved": True}
    assert euro(_separate(donation), "donations_deduction") == D(500)
    assert euro(_separate({"hh.donations": "1000"}), "donations_deduction") == D(1000)


def test_half_each_does_not_apply_to_other_assessments() -> None:
    facts = {"hh.craftsmen_labour": "2000", "hh.separate_expenses_halved": True}
    assert euro(single(60000, facts=facts), "household_reduction") == D(400)


def test_half_each_applies_the_caps_per_spouse_to_the_half_amount() -> None:
    # costs 20,000, half 10,000, 20 % = 2,000, capped at the craftsmen cap of 1,200 for this spouse
    facts = {
        "hh.craftsmen_labour": "20000",
        "hh.separate_expenses_halved": True,
        "hh.shared_household": False,
    }
    assert euro(_separate(facts), "household_reduction") == D(1200)


def test_half_each_with_support_payments_is_unsupported() -> None:
    facts = {
        "hh.separate_expenses_halved": True,
        "hh.support_persons": 1,
        "hh.support_paid": "3000",
        "hh.support_1_paid": "3000",
        "hh.support_1_months": 12,
        "hh.support_1_conditions_met": True,
    }
    assert status(_separate(facts), "support_deduction") == "unsupported"


def test_single_parent_relief_in_separate_assessment_is_zero() -> None:
    assessment = single_parent(40000)
    separate = assessment.model_copy(update={"filing": "separate"})
    assert euro(separate, "single_parent_relief", "a") == D(0)
    died = with_facts(separate, {"tp.a.spouse_death_date": "2026-04-01"})
    assert status(died, "single_parent_relief", "a") == "unsupported"
    assert euro(single_parent(40000), "single_parent_relief", "a") == D(4260)


# -- allowance transfers (§ 32 Abs. 6 Satz 6 to 11) ------------------------------------------------------


def _child(birth: str = "2015-05-01", relation: str = "own", year: int = 2026, **link: object):
    facts = {
        **child_facts("k1", birth),
        **link_fact("k1", "a", **link),
    }
    return build(children=("k1",), links=(("k1", "a", relation),), facts=facts, year=year)


def test_without_transfer_the_taxpayer_gets_half() -> None:
    assert euro(_child(), "child_allowances_full", "k1") == D(4878)  # 3414 + 1464


def test_transfer_by_maintenance_gives_the_other_parents_allowances() -> None:
    link = {
        "allowance_transfer": "received_maintenance",
        "maintenance_fulfilled_by_me": True,
        "other_parent_maintenance_not_met": True,
    }
    assert euro(_child(**link), "child_allowances_full", "k1") == D(9756)  # (3414 + 1464) * 2
    assert euro(_child(year=2025, **link), "child_allowances_full", "k1") == D(9600)  # (3336 + 1464) * 2
    # Satz 7: 3 months of advance maintenance: 21 unit months: 3414 * 21 / 12 + 1464 * 21 / 12
    assert euro(_child(advance_maintenance_months=3, **link), "child_allowances_full", "k1") == D("8536.50")


@pytest.mark.parametrize("missing", ["maintenance_fulfilled_by_me", "other_parent_maintenance_not_met"])
def test_transfer_by_maintenance_needs_both_conditions(missing: str) -> None:
    link = {
        "allowance_transfer": "received_maintenance",
        "maintenance_fulfilled_by_me": True,
        "other_parent_maintenance_not_met": True,
        missing: False,
    }
    assert euro(_child(**link), "child_allowances_full", "k1") == D(4878)


def test_transfer_by_maintenance_adds_the_child_benefit_of_the_other_parent() -> None:
    link = {
        "allowance_transfer": "received_maintenance",
        "maintenance_fulfilled_by_me": True,
        "other_parent_maintenance_not_met": True,
    }
    assert euro(_child(**link), "child_benefit_credit", "k1") == D(3108)  # 259 * 24 / 2
    assert euro(_child(advance_maintenance_months=3, **link), "child_benefit_credit", "k1") == D("2719.50")
    assert euro(_child(), "child_benefit_credit", "k1") == D(1554)  # 259 * 12 / 2


def test_allowances_given_away_are_lost() -> None:
    assert euro(_child(allowance_transfer="given_maintenance"), "child_allowances_full", "k1") == D(0)
    assert euro(_child(allowance_transfer="given_relative"), "child_allowances_full", "k1") == D(0)


def test_care_allowance_transfer_moves_only_the_care_allowance() -> None:
    assert euro(
        _child(allowance_transfer="received_care", care_transfer_objected=False),
        "child_allowances_full",
        "k1",
    ) == D(6342)
    assert euro(
        _child(allowance_transfer="given_care", care_transfer_objected=False), "child_allowances_full", "k1"
    ) == D(3414)
    objected = {"care_transfer_objected": True}
    assert euro(_child(allowance_transfer="received_care", **objected), "child_allowances_full", "k1") == D(
        4878
    )
    assert euro(_child(allowance_transfer="given_care", **objected), "child_allowances_full", "k1") == D(4878)


def test_care_allowance_transfer_only_for_the_months_as_a_minor() -> None:
    # born 2008-06-15: 6 minor months (January to June), no education months: status 6 months
    child = _child("2008-06-15", allowance_transfer="received_care", care_transfer_objected=False)
    assert euro(child, "child_allowances_full", "k1") == D(3171)  # 3414 * 6 / 12 + 1464 * 12 / 12


def test_transfer_to_a_step_or_grandparent() -> None:
    base = {"transfer_agreed": True, "child_in_household": True, "maintenance_obligation": False}
    full = _child(relation="step_or_grandparent", transfer_from_parents=2, **base)
    assert euro(full, "child_allowances_full", "k1") == D(9756)
    half = _child(relation="step_or_grandparent", transfer_from_parents=1, **base)
    assert euro(half, "child_allowances_full", "k1") == D(4878)
    by_duty = {**base, "child_in_household": False, "maintenance_obligation": True}
    assert euro(
        _child(relation="step_or_grandparent", transfer_from_parents=2, **by_duty),
        "child_allowances_full",
        "k1",
    ) == D(9756)
    neither = {**base, "child_in_household": False}
    assert euro(
        _child(relation="step_or_grandparent", transfer_from_parents=2, **neither),
        "child_allowances_full",
        "k1",
    ) == D(0)
    not_agreed = {**base, "transfer_agreed": False}
    assert euro(
        _child(relation="step_or_grandparent", transfer_from_parents=2, **not_agreed),
        "child_allowances_full",
        "k1",
    ) == D(0)


def test_foster_child_only_related_to_the_taxpayer_gets_the_full_share() -> None:
    assert euro(_child(relation="foster", other_parent_full_share=True), "child_allowances_full", "k1") == D(
        9756
    )
    assert euro(_child(relation="foster"), "child_allowances_full", "k1") == D(4878)


def test_transfer_with_joint_assessment_is_unsupported() -> None:
    facts = {**child_facts("k1", "2015-05-01"), "link.k1.a.allowance_transfer": "given_care"}
    joint = build(
        filing="joint", taxpayers=("a", "b"), children=("k1",), links=(("k1", "a", "own"),), facts=facts
    )
    assert status(joint, "child_allowance_share", "k1") == "unsupported"


def test_transferred_allowances_reach_the_tax() -> None:
    link = {
        "allowance_transfer": "received_maintenance",
        "maintenance_fulfilled_by_me": True,
        "other_parent_maintenance_not_met": True,
    }
    assessment = single_parent(95526, facts=link_fact("k", "a", **link))
    assert euro(assessment, "child_allowances") == D(9756)
    assert euro(single_parent(95526), "child_allowances") == D(4878)


# -- disabled child over 25 (§ 32 Abs. 4 Satz 1 Nr. 3) ---------------------------------------------------


def _adult(**extra: object):
    facts = {**child_facts("k1", "1990-01-01", **extra), **link_fact("k1", "a")}
    return build(children=("k1",), links=(("k1", "a", "own"),), facts=facts)


def test_disabled_adult_child_counts_all_year() -> None:
    both = {"disabled_over_25": True, "disability_before_25": True}
    assert value(_adult(**both), "child_months", "k1").value == 12
    assert euro(_adult(**both), "child_allowances_full", "k1") == D(4878)
    assert value(_adult(disabled_over_25=True, disability_before_25=False), "child_months", "k1").value == 0
    assert value(_adult(), "child_months", "k1").value == 0
    incomplete = value(_adult(disabled_over_25=True), "child_months", "k1")
    assert incomplete.missing == ("child.k1.disability_before_25",)


def test_disabled_adult_child_born_in_the_year_counts_from_the_birth_month() -> None:
    facts = {**child_facts("k1", "2026-04-10", disabled_over_25=True, disability_before_25=True)}
    assert value(build(children=("k1",), facts=facts), "child_months", "k1").value == 9


# -- childcare costs in the year the child turns 14 -------------------------------------------------------


def _care(birth: str, costs: str, **extra: object):
    facts = {**child_facts("k1", birth, childcare_costs=costs, **extra), **link_fact("k1", "a")}
    return build(children=("k1",), links=(("k1", "a", "own"),), facts=facts)


def test_childcare_costs_split_by_months_in_the_year_the_child_turns_14() -> None:
    # turns 14 on 2026-09-01: January to August count (8 months); 1,200 * 8 / 12 = 800; 80 % = 640
    assert euro(_care("2012-09-01", "1200"), "childcare_expenses") == D(640)
    # turns 14 on 2026-06-15: months 1 to 6 start before it: 6 months; 2,400 * 6 / 12 = 1,200; 80 % = 960
    assert euro(_care("2012-06-15", "2400"), "childcare_expenses") == D(960)
    # the cap is not prorated: 12,000 * 8 / 12 = 8,000 -> 6,400 -> 4,800
    assert euro(_care("2012-09-01", "12000"), "childcare_expenses") == D(4800)
    # one year earlier the whole year counts
    assert euro(_care("2013-09-01", "1200"), "childcare_expenses") == D(960)


def test_childcare_costs_of_a_disabled_child_over_14() -> None:
    both = {"disabled_over_25": True, "disability_before_25": True}
    assert euro(_care("2000-03-01", "3000", **both), "childcare_expenses") == D(2400)
    assert euro(_care("2000-03-01", "3000", disability_degree=50), "childcare_expenses") == D(0)
