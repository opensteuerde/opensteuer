"""Pure arithmetic of loss deduction under § 10d EStG (numbers only, no engine, no facts).

All functions take and return `Euro` and the statutory figures as arguments; the nodes in
`steuerkern.nodes.losses` read those figures from the rule files. Open legal points are listed in
`docs/engine/e1c-carryforwards.md`.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from steuerkern.geld import Euro, ab_cent, geteilt_durch

__all__ = [
    "carryback_split",
    "carryforward_deduction",
    "carryforward_limit",
    "closing_balance",
    "joint_loss_shares",
    "split_pro_rata",
]

ZERO = Euro(0)


def _positive(amount: Euro) -> Euro:
    return amount if amount > ZERO else ZERO


def split_pro_rata(total: Euro, weights: Sequence[Euro]) -> tuple[Euro, ...]:
    """Splits `total` by the weights; fractions of a cent are cut off and the last share takes the rest.

    All weights zero: nothing is allocated (callers guard against that case).
    """
    weight_sum = ZERO
    for weight in weights:
        weight_sum = weight_sum + weight
    if weight_sum <= ZERO:
        return tuple(ZERO for _ in weights)
    shares: list[Euro] = []
    allocated = ZERO
    for index, weight in enumerate(weights):
        if index == len(weights) - 1:
            share = total - allocated
        else:
            share = Euro.gerundet(
                geteilt_durch(total.betrag * weight.betrag, weight_sum.betrag),
                ab_cent("§ 62d Abs. 2 Satz 2 EStDV (fraction of a cent)"),
            )
        shares.append(share)
        allocated = allocated + share
    return tuple(shares)


def joint_loss_shares(sums: Sequence[Euro]) -> tuple[Euro, ...]:
    """Loss of each spouse in a joint assessment from their sums of income.

    Positive and negative income of the spouses offset each other first. A net loss is split by the ratio
    of the spouses' own negative sums (§ 62d Abs. 2 Satz 2 EStDV applied to the loss year).
    """
    net = ZERO
    for amount in sums:
        net = net + amount
    if net >= ZERO:
        return tuple(ZERO for _ in sums)
    return split_pro_rata(-net, [_positive(-amount) for amount in sums])


def carryback_split(loss: Euro, cap: Euro, capacities: Sequence[Euro]) -> tuple[Euro, ...]:
    """Carryback of `loss` into the preceding years, nearest year first (§ 10d Abs. 1 Satz 1 and 2 EStDV).

    `capacities` are the positive total incomes still available in each target year, `cap` is the one
    cap for all years together. The unused part of the loss stays in the carry-forward.
    """
    remaining_loss = _positive(loss)
    remaining_cap = _positive(cap)
    amounts: list[Euro] = []
    for capacity in capacities:
        amount = min(remaining_loss, remaining_cap, _positive(capacity))
        amounts.append(amount)
        remaining_loss = remaining_loss - amount
        remaining_cap = remaining_cap - amount
    return tuple(amounts)


def carryforward_limit(total_income: Euro, threshold: Euro, share_above: Decimal) -> Euro:
    """Highest carry-forward deduction: all income up to the threshold, `share_above` of the rest."""
    if total_income <= ZERO:
        return ZERO
    if total_income <= threshold:
        return total_income
    return threshold + (total_income - threshold).mal(
        share_above, ab_cent("§ 10d Abs. 2 Satz 1 EStG (fraction of a cent)")
    )


def carryforward_deduction(balance: Euro, total_income: Euro, threshold: Euro, share_above: Decimal) -> Euro:
    """Carry-forward deducted in the year: the balance, but at most the limit (Mindestbesteuerung)."""
    return min(_positive(balance), carryforward_limit(total_income, threshold, share_above))


def closing_balance(opening: Euro, arising: Euro, carried_back: Euro, used: Euro) -> Euro:
    """§ 10d Abs. 4 Satz 2 EStG: opening plus unoffset loss minus carryback minus deducted carry-forward."""
    return opening + arising - carried_back - used
