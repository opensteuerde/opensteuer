"""Nodes of E1c: loss arising, carryback, carry-forward, Mindestbesteuerung, donation carry-forward.

All cases are synthetic. Amounts are chosen so that the derivation is one line.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from builders import (
    couple,
    employee_year,
    euro,
    salaried,
    status,
    value,
    with_carryforwards,
    with_facts,
)
from steuerkern import calculate
from steuerkern.engine import Status
from steuerkern.model import Claim

D = Decimal


def loss_case(*, carried_back: int | None = 0) -> object:
    """Wages 2,000 and actual work expenses 12,000: income -10,000 (wages node is the gross wage)."""
    return employee_year(2026, 2000, expenses=12000, carried_back=carried_back)


def test_loss_year_has_loss_zero_tax_and_loses_special_expenses() -> None:
    result = calculate(loss_case())  # type: ignore[arg-type]
    assert result.status == Status.COMPLETE
    assert result.loss_arising["a"].betrag == D(10000)  # 2,000 - 12,000
    assert result.values["total_income"].betrag == D(-10000)
    assert result.values["taxable_income"].betrag == D(0)  # negative income: nothing taxable
    assert result.values["assessed_income_tax"].betrag == D(0)
    assert result.values["special_expenses"].betrag > D(0)  # exist, but cannot reduce anything
    assert result.carryforwards[0].amount == D(10000)  # type: ignore[index]  # no carryback: all stays


def test_loss_year_needs_carryback_decision() -> None:
    result = calculate(loss_case(carried_back=None))  # type: ignore[arg-type]
    assert result.status == Status.INCOMPLETE
    assert "tp.a.loss_carried_back" in result.missing
    assert result.carryforwards is None  # closing balance unknown


def test_waiver_claim_replaces_the_fact() -> None:
    assessment = employee_year(2026, 2000, expenses=12000).model_copy(
        update={"claims": (Claim(kind="waive_loss_carryback"),)}
    )
    result = calculate(assessment)
    assert result.status == Status.COMPLETE
    assert result.carryforwards[0].amount == D(10000)  # type: ignore[index]


def test_waiver_with_a_stated_carryback_is_a_contradiction() -> None:
    assessment = employee_year(2026, 2000, expenses=12000, carried_back=100).model_copy(
        update={"claims": (Claim(kind="waive_loss_carryback"),)}
    )
    assert status(assessment, "loss_carried_back", "a") == "unsupported"


def test_carried_back_amount_cannot_exceed_the_loss() -> None:
    assert status(loss_case(carried_back=10001), "loss_carried_back", "a") == "unsupported"  # type: ignore[arg-type]


def test_carried_back_part_reduces_the_closing_balance() -> None:
    result = calculate(loss_case(carried_back=4000))  # type: ignore[arg-type]
    assert result.carryforwards[0].amount == D(6000)  # type: ignore[index]  # 10,000 - 4,000
    assert result.loss_available_for_carryback.betrag == D(10000)  # type: ignore[union-attr]  # below the cap


def test_no_loss_means_no_carried_back_amount() -> None:
    assessment = employee_year(2026, 40000, carried_back=5)
    assert status(assessment, "loss_carried_back", "a") == "unsupported"


def test_carryforward_is_deducted_before_special_expenses_and_keeps_the_33_base() -> None:
    base = employee_year(2026, 40000)
    with_loss = with_carryforwards(base, ("a", "loss_10d", 8000))
    assert euro(with_loss, "total_income") == euro(base, "total_income")  # GdE unchanged
    assert euro(with_loss, "loss_deduction") == D(8000)  # balance below total income: fully deducted
    assert euro(with_loss, "income") == euro(base, "income") - D(8000)
    assert euro(with_loss, "extraordinary_burdens") == euro(base, "extraordinary_burdens")
    result = calculate(with_loss)
    assert result.carryforwards == ()  # used up


def test_carryforward_larger_than_income_stays_partly() -> None:
    assessment = with_carryforwards(employee_year(2026, 11230), ("a", "loss_10d", 50000))
    # total income 11,230 - 1,230 = 10,000: only that can be deducted, 40,000 remain
    assert euro(assessment, "loss_deduction") == D(10000)
    result = calculate(assessment)
    assert result.carryforwards[0].amount == D(40000)  # type: ignore[index]  # 50,000 - 10,000
    assert result.values["taxable_income"].betrag == D(0)


def test_minimum_taxation_in_a_year() -> None:
    # total income 3,000,000 (wage 3,001,230 minus 1,230), balance 5,000,000
    assessment = with_carryforwards(employee_year(2026, 3_001_230), ("a", "loss_10d", 5_000_000))
    assert euro(assessment, "loss_deduction") == D(2_400_000)  # 1,000,000 + 70 % x 2,000,000
    result = calculate(assessment)
    assert result.carryforwards[0].amount == D(2_600_000)  # type: ignore[index]  # 5,000,000 - 2,400,000


def test_minimum_taxation_joint_threshold() -> None:
    # wages 3,001,230 + 1,230 give a joint total income of 3,000,000; joint threshold 2,000,000
    assessment = with_carryforwards(couple(3_001_230, 1230), ("a", "loss_10d", 5_000_000))
    assert euro(assessment, "total_income") == D(3_000_000)  # 3,001,230 + 1,230 - 2 x 1,230
    assert euro(assessment, "loss_deduction") == D(2_700_000)  # 2,000,000 + 70 % x 1,000,000


def test_old_carryforward_does_not_use_the_carryback_received() -> None:
    # carryback received 6,000 is deducted first (priority, Satz 3), then the carry-forward of 7,000
    # from the rest of the total income 10,000: min(7,000, 10,000 - 6,000) = 4,000
    assessment = with_facts(
        with_carryforwards(employee_year(2026, 11230), ("a", "loss_10d", 7000)),
        {"hh.loss_carryback_received": "6000"},
    )
    assert euro(assessment, "loss_carryback_received") == D(6000)
    assert euro(assessment, "loss_carryforward_deduction") == D(4000)
    assert euro(assessment, "loss_deduction") == D(10000)


def test_carryback_received_cannot_exceed_total_income() -> None:
    assessment = with_facts(employee_year(2026, 11230), {"hh.loss_carryback_received": "10001"})
    assert status(assessment, "loss_carryback_received") == "unsupported"


def test_other_pots_pass_through_unchanged() -> None:
    assessment = with_carryforwards(
        employee_year(2026, 40000), ("a", "capital_loss_shares", 123), ("a", "private_sales_23", "4.50")
    )
    result = calculate(assessment)
    pots = {e.pot: e.amount for e in result.carryforwards}  # type: ignore[union-attr]
    assert pots == {"capital_loss_shares": D("123"), "private_sales_23": D("4.50")}


def test_invalid_carryforward_entries_are_not_supported() -> None:
    unknown = with_carryforwards(employee_year(2026, 40000), ("zz", "loss_10d", 5))
    assert status(unknown, "loss_opening", "a") == "unsupported"
    duplicate = with_carryforwards(employee_year(2026, 40000), ("a", "loss_10d", 5), ("a", "loss_10d", 6))
    assert status(duplicate, "loss_opening", "a") == "unsupported"
    negative = with_carryforwards(employee_year(2026, 40000), ("a", "loss_10d", -5))
    assert status(negative, "loss_opening", "a") == "unsupported"


def test_joint_loss_is_netted_and_split_between_the_spouses() -> None:
    # a: wage 2,000, expenses 12,000 -> -10,000; b: wage 21,230 -> 20,000 positive
    assessment = couple(
        2000, 21230, facts={"src.s1.other_work_expenses": "12000", "tp.a.loss_carried_back": "0"}
    )
    assert euro(assessment, "total_income") == D(10000)  # -10,000 + 20,000 offset: no loss
    assert euro(assessment, "loss_arising", "a") == D(0)


def test_joint_net_loss_is_split_by_negative_sums() -> None:
    assessment = couple(
        2000,
        2000,
        facts={
            "src.s1.other_work_expenses": "12000",  # a: -10,000
            "src.s2.other_work_expenses": "6000",  # b: -4,000
            "tp.a.loss_carried_back": "0",
            "tp.b.loss_carried_back": "0",
        },
    )
    assert euro(assessment, "loss_arising", "a") == D(10000)  # -10,000
    assert euro(assessment, "loss_arising", "b") == D(4000)  # -4,000, no offset: both negative
    result = calculate(assessment)
    assert {e.taxpayer_id: e.amount for e in result.carryforwards} == {"a": D(10000), "b": D(4000)}  # type: ignore[union-attr]


def test_joint_netting_with_one_loss_and_a_smaller_gain() -> None:
    assessment = couple(
        2000,
        6230,  # b: 6,230 - 1,230 = 5,000
        facts={
            "src.s1.other_work_expenses": "12000",
            "tp.a.loss_carried_back": "0",
            "tp.b.loss_carried_back": "0",
        },
    )
    # a -10,000 + b 5,000 = -5,000 net loss, split by negative sums: all on a
    assert euro(assessment, "loss_arising", "a") == D(5000)
    assert euro(assessment, "loss_arising", "b") == D(0)


def test_joint_carryforward_of_one_spouse_is_used_fully() -> None:
    assessment = with_carryforwards(couple(40000, 30000), ("b", "loss_10d", 5000))
    assert euro(assessment, "loss_deduction") == D(5000)
    assert euro(assessment, "loss_used", "b") == D(5000)
    assert euro(assessment, "loss_used", "a") == D(0)
    assert euro(assessment, "loss_carryforward_closing", "b") == D(0)


def test_joint_partial_use_with_two_balances_is_not_supported() -> None:
    # joint income 2,000,000-ish is not needed: total income 10,000 < balances 7,000 + 8,000
    assessment = with_carryforwards(couple(6230, 6230), ("a", "loss_10d", 7000), ("b", "loss_10d", 8000))
    assert euro(assessment, "total_income") == D(10000)  # 2 x (6,230 - 1,230)
    assert status(assessment, "loss_used", "a") == "unsupported"


def test_joint_partial_use_with_one_balance_is_fine() -> None:
    assessment = with_carryforwards(couple(6230, 6230), ("a", "loss_10d", 30000))
    assert euro(assessment, "loss_used", "a") == D(10000)  # limited by the total income 10,000
    assert euro(assessment, "loss_carryforward_closing", "a") == D(20000)


def test_separate_assessment_uses_only_own_carryforward() -> None:
    assessment = with_carryforwards(employee_year(2026, 40000, filing="separate"), ("a", "loss_10d", 3000))
    assert euro(assessment, "loss_deduction") == D(3000)


# --- donations (§ 10b Abs. 1 Satz 9 and 10) ---------------------------------------------------------


def donation_case(donations: int, *, wage: int = 41230, opening: int = 0) -> object:
    """Total income wage - 1,230 (default 40,000), so the 20 % cap is 8,000."""
    assessment = employee_year(2026, wage, facts={"hh.donations": str(donations)})
    return with_carryforwards(assessment, ("a", "large_donation", opening)) if opening else assessment


def test_donations_below_the_cap_are_deducted_and_nothing_is_carried() -> None:
    assessment = donation_case(5000)
    assert euro(assessment, "donations_deduction") == D(5000)
    assert euro(assessment, "donation_carryforward_closing", "a") == D(0)


def test_donations_above_the_cap_are_carried_forward() -> None:
    assessment = donation_case(10000)
    assert euro(assessment, "donations_deduction") == D(8000)  # 20 % of 40,000
    assert euro(assessment, "donation_carryforward_closing", "a") == D(2000)  # 10,000 - 8,000
    result = calculate(assessment)
    assert result.carryforwards[0].pot == "large_donation"  # type: ignore[index]
    assert result.carryforwards[0].amount == D(2000)  # type: ignore[index]


def test_opening_donation_carryforward_is_used_within_the_cap() -> None:
    # carry-forward 3,000 + current 4,000 = 7,000 below the cap 8,000
    assessment = donation_case(4000, opening=3000)
    assert euro(assessment, "donations_deduction") == D(7000)
    assert euro(assessment, "donation_carryforward_closing", "a") == D(0)


def test_opening_donation_carryforward_partly_used() -> None:
    # carry-forward 9,000 + current 1,000 = 10,000; cap 8,000; 2,000 remain
    assessment = donation_case(1000, opening=9000)
    assert euro(assessment, "donations_deduction") == D(8000)
    assert euro(assessment, "donation_carryforward_closing", "a") == D(2000)


def test_donation_cap_uses_the_total_income_before_the_loss_deduction() -> None:
    # carry-forward loss 15,000 does not lower the 20 % base: cap stays 8,000
    assessment = with_carryforwards(donation_case(10000), ("a", "loss_10d", 15000))
    assert euro(assessment, "donations_deduction") == D(8000)
    assert euro(assessment, "loss_deduction") == D(15000)


def test_donations_above_the_second_cap_are_partly_carried_forward() -> None:
    # total income 1,000; provisions and the 36 lump sum leave a second base of at most 964 (< 20 % cap
    # is 200): cap 200 applies, 5,000 - 200 = 4,800 go forward
    assessment = employee_year(2026, 2230, facts={"hh.donations": "5000"})
    assert euro(assessment, "donations_deduction") == D(200)
    assert euro(assessment, "donation_carryforward_closing", "a") == D(4800)


def test_joint_donation_excess_cannot_be_allocated() -> None:
    assessment = couple(60000, 40000, facts={"hh.donations": "40000"})
    # joint total income 97,540; cap 19,508; donations 40,000 exceed the cap, the split is unknown
    assert euro(assessment, "donations_deduction") == D("19508")
    assert status(assessment, "donation_carryforward_closing", "a") == "unsupported"


def test_joint_donation_carryforward_of_one_spouse_partly_used() -> None:
    assessment = with_carryforwards(couple(60000, 40000), ("b", "large_donation", 30000))
    # joint total income 97,540, cap 19,508: 19,508 deducted, 10,492 remain with spouse b
    assert euro(assessment, "donations_deduction") == D("19508")
    assert euro(assessment, "donation_carryforward_closing", "b") == D("10492")
    assert euro(assessment, "donation_carryforward_closing", "a") == D(0)


def test_loss_year_donation_goes_completely_into_the_carryforward() -> None:
    # total income -10,000: the cap and the second base are 0 (§ 10b Abs. 1 Satz 9), 100 are carried forward
    assessment = employee_year(2026, 2000, expenses=12000, carried_back=0, facts={"hh.donations": "100"})
    assert euro(assessment, "donations_deduction") == D(0)
    assert euro(assessment, "donation_carryforward_closing", "a") == D(100)


def test_stated_carryback_above_the_cap_is_not_supported() -> None:
    # loss 1,500,000 (wages 2,000, expenses 1,502,000), cap 1,000,000, stated 1,200,000
    assessment = employee_year(2026, 2000, expenses=1_502_000, carried_back=1_200_000)
    assert status(assessment, "loss_carried_back", "a") == "unsupported"
    ok = employee_year(2026, 2000, expenses=1_502_000, carried_back=1_000_000)
    assert euro(ok, "loss_carried_back", "a") == D(1_000_000)


@pytest.mark.parametrize("name", ["loss_carryforward_deduction", "loss_deduction"])
def test_nodes_are_zero_without_carryforward(name: str) -> None:
    assert euro(salaried(40000), name) == D(0)


def test_holdings_stay_unsupported_but_carryforwards_do_not() -> None:
    assert value(with_carryforwards(salaried(40000), ("a", "loss_10d", 1)), "sum_of_income").status == 0
