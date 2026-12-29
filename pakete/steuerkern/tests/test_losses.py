"""Pure loss arithmetic of § 10d EStG (numbers only)."""

from __future__ import annotations

from decimal import Decimal

from steuerkern.geld import Euro
from steuerkern.losses import (
    carryback_split,
    carryforward_deduction,
    carryforward_limit,
    closing_balance,
    joint_loss_shares,
    split_pro_rata,
)

SHARE = Decimal("0.7")  # 70 % (regeln/2026/loss.yaml)
ONE_M = Euro(1_000_000)
TWO_M = Euro(2_000_000)


def e(*values: int | str) -> list[Euro]:
    return [Euro(v) for v in values]


def test_carryback_within_cap_fills_nearest_year_first() -> None:
    # loss 300,000; year -1 can take 200,000 (its total income), the remaining 100,000 goes to year -2
    assert carryback_split(Euro(300_000), ONE_M, e(200_000, 500_000)) == tuple(e(200_000, 100_000))


def test_carryback_cap_applies_to_both_years_together() -> None:
    # loss 3,000,000, cap 1,000,000: 800,000 into year -1, then only 200,000 are left of the cap
    assert carryback_split(Euro(3_000_000), ONE_M, e(800_000, 900_000)) == tuple(e(800_000, 200_000))


def test_carryback_joint_cap_is_double() -> None:
    # loss 5,000,000, joint cap 2,000,000, year -1 has 5,000,000: 2,000,000 are carried back
    assert carryback_split(Euro(5_000_000), TWO_M, e(5_000_000, 5_000_000)) == tuple(e(2_000_000, 0))


def test_carryback_without_income_in_target_years_is_zero() -> None:
    # years with a total income of 0 or below cannot absorb a loss
    assert carryback_split(Euro(1000), ONE_M, e(0, -500)) == tuple(e(0, 0))


def test_carryback_split_across_two_years_leaves_the_rest() -> None:
    # loss 900; year -1 absorbs 400, year -2 absorbs 300, 200 stay as carry-forward (900 - 700)
    assert carryback_split(Euro(900), ONE_M, e(400, 300)) == tuple(e(400, 300))


def test_minimum_taxation_example_single() -> None:
    # total income 3,000,000, balance 5,000,000: 1,000,000 + 70 % of 2,000,000 = 2,400,000
    assert carryforward_deduction(Euro(5_000_000), Euro(3_000_000), ONE_M, SHARE) == Euro(2_400_000)


def test_minimum_taxation_example_joint() -> None:
    # joint total income 3,000,000, threshold 2,000,000: 2,000,000 + 70 % of 1,000,000 = 2,700,000
    assert carryforward_deduction(Euro(5_000_000), Euro(3_000_000), TWO_M, SHARE) == Euro(2_700_000)


def test_carryforward_below_threshold_is_limited_by_the_income() -> None:
    # total income 600,000 is below the threshold: at most 600,000 can be deducted of 1,000,000
    assert carryforward_deduction(Euro(1_000_000), Euro(600_000), ONE_M, SHARE) == Euro(600_000)


def test_carryforward_limit_exactly_at_the_threshold() -> None:
    # the threshold itself is still unrestricted
    assert carryforward_limit(ONE_M, ONE_M, SHARE) == ONE_M


def test_carryforward_balance_smaller_than_limit() -> None:
    # balance 50,000 of a possible 2,400,000
    assert carryforward_deduction(Euro(50_000), Euro(3_000_000), ONE_M, SHARE) == Euro(50_000)


def test_carryforward_is_zero_without_positive_income() -> None:
    assert carryforward_deduction(Euro(500), Euro(-10), ONE_M, SHARE) == Euro(0)
    assert carryforward_deduction(Euro(500), Euro(0), ONE_M, SHARE) == Euro(0)


def test_carryforward_cuts_fractions_of_a_cent() -> None:
    # excess 1.05 EUR * 0.7 = 0.735 -> 0.73 EUR (fractions of a cent are cut off)
    assert carryforward_limit(Euro("1000001.05"), ONE_M, SHARE) == Euro("1000000.73")


def test_closing_balance_formula() -> None:
    # § 10d Abs. 4 Satz 2: opening 100 + arising 50 - carried back 20 - used 30 = 100
    assert closing_balance(Euro(100), Euro(50), Euro(20), Euro(30)) == Euro(100)


def test_split_pro_rata_gives_the_rest_to_the_last() -> None:
    # 100 by 1:2 -> 33.33 (cut) and 66.67 (rest)
    assert split_pro_rata(Euro(100), e(1, 2)) == tuple(Euro(v) for v in ("33.33", "66.67"))


def test_split_pro_rata_without_weights_allocates_nothing() -> None:
    assert split_pro_rata(Euro(100), e(0, 0)) == tuple(e(0, 0))


def test_joint_loss_is_netted_and_split_by_negative_sums() -> None:
    # sums -30,000 and -10,000: loss 40,000 split 3:1
    assert joint_loss_shares(e(-30_000, -10_000)) == tuple(e(30_000, 10_000))
    # sums -30,000 and +10,000: net loss 20,000, only the first spouse has a negative sum
    assert joint_loss_shares(e(-30_000, 10_000)) == tuple(e(20_000, 0))


def test_joint_without_net_loss_has_no_loss() -> None:
    # -10,000 and +30,000 offset each other
    assert joint_loss_shares(e(-10_000, 30_000)) == tuple(e(0, 0))
