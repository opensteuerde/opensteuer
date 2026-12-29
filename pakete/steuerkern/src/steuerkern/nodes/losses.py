"""Loss deduction under § 10d EStG: loss arising, carryback received, carry-forward used, closing balance.

`total_income` stays the Gesamtbetrag der Einkuenfte before any loss deduction. The node `loss_deduction`
is subtracted from it in `income` (before special expenses, extraordinary burdens and other deductions;
§ 10d Abs. 1 Satz 1, Abs. 2 Satz 1). Pots other than `loss_10d` and `large_donation` have no income in
E1a and are carried forward unchanged by `calculate` (see docs/engine/e1c-carryforwards.md).
"""

from __future__ import annotations

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, prozent
from steuerkern.losses import (
    carryforward_deduction,
    closing_balance,
    joint_loss_shares,
)
from steuerkern.nodes._common import ZERO, is_joint, total
from steuerkern.nodes.special_expenses import donation_state, donations_of_year

LOSS_POT = "loss_10d"
DONATION_POT = "large_donation"


def pot_balances(c: Calc, pot: str) -> dict[str, Euro]:
    """Opening balance of one pot per taxpayer; unknown taxpayers, duplicates, negatives: NotSupported."""
    ids = set(c.assessment.taxpayer_ids())
    balances: dict[str, Euro] = {tid: ZERO for tid in c.assessment.taxpayer_ids()}
    seen: set[tuple[str, str]] = set()
    for entry in c.assessment.carryforwards:
        if entry.taxpayer_id not in ids:
            raise c.unsupported(
                "carryforward_invalid", f"Carry-forward for unknown taxpayer {entry.taxpayer_id}"
            )
        if (entry.taxpayer_id, entry.pot) in seen:
            raise c.unsupported(
                "carryforward_invalid",
                f"Two carry-forward entries for {entry.taxpayer_id} and pot {entry.pot}",
            )
        seen.add((entry.taxpayer_id, entry.pot))
        if entry.amount < 0:
            raise c.unsupported("carryforward_invalid", "A carry-forward balance cannot be negative")
        if entry.pot == pot:
            balances[entry.taxpayer_id] = Euro(entry.amount)
    return balances


def _sums(c: Calc) -> list[Euro]:
    return [
        c.get("employment_income", tid)
        + c.get("business_profit", tid)
        + c.get("agriculture_income", tid)
        + c.get("other_income", tid)
        + c.get("rental_income", tid)
        + c.get("capital_tariff_income", tid)
        for tid in c.assessment.taxpayer_ids()
    ]


@node("loss_arising", entity="taxpayer", citation="§ 10d Abs. 4 Satz 2 EStG, § 62d EStDV")
def loss_arising(c: Calc) -> Euro:
    """Negative income of the taxpayer that was not offset in the year (the sum of income below 0).

    Separate treatment per taxpayer. For spouses assessed jointly the incomes offset each other first
    and a net loss is split by the ratio of the spouses' own negative sums. The reliefs of § 24a and
    § 24b only reduce positive income and do not increase a loss (open point, see the spec).
    """
    sums = _sums(c)
    ids = c.assessment.taxpayer_ids()
    index = ids.index(c.entity_id)
    if is_joint(c):
        return joint_loss_shares(sums)[index]
    return -sums[index] if sums[index] < ZERO else ZERO


@node("loss_opening", entity="taxpayer", citation="§ 10d Abs. 4 Satz 2 EStG")
def loss_opening(c: Calc) -> Euro:
    """Loss carry-forward at the start of the year (determined for the end of the previous year)."""
    return pot_balances(c, LOSS_POT)[c.entity_id]


@node("loss_carried_back", entity="taxpayer", citation="§ 10d Abs. 1 Satz 1, 2 und 6 EStG")
def loss_carried_back(c: Calc) -> Euro:
    """Part of the loss of this year that is carried back (fact `tp.<id>.loss_carried_back`).

    Carryback is mandatory unless the claim `waive_loss_carryback` is set (Satz 6, all or nothing). A loss
    needs the fact or the claim; without one the node is incomplete. The claim is one per assessment, so
    spouses assessed jointly waive together (open point, see the spec).
    """
    loss = c.get("loss_arising", c.entity_id)
    key = f"tp.{c.entity_id}.loss_carried_back"
    waived = c.assessment.claim("waive_loss_carryback") is not None
    if loss == ZERO:
        if c.has_fact(key) and c.amount(key) != ZERO:
            raise c.unsupported(
                "loss_carried_back_invalid", "A carryback is stated, but no loss arises in the year", key
            )
        return ZERO
    if waived:
        if c.has_fact(key) and c.amount(key) != ZERO:
            raise c.unsupported(
                "loss_carried_back_invalid", "A carryback is stated although the carryback is waived", key
            )
        return ZERO
    carried = c.amount(key)
    if carried < ZERO or carried > loss:
        raise c.unsupported(
            "loss_carried_back_invalid",
            "The carried back amount must be between 0 and the loss of the year",
            key,
        )
    stated = total(c.amount(f"tp.{tid}.loss_carried_back", ZERO) for tid in c.assessment.taxpayer_ids())
    if stated > c.get("loss_available_for_carryback"):
        raise c.unsupported(
            "loss_carried_back_invalid",
            "The carried back amount exceeds the carryback cap or the loss of the year",
            key,
        )
    return carried


@node("loss_available_for_carryback", citation="§ 10d Abs. 1 Satz 1 EStG")
def loss_available_for_carryback(c: Calc) -> Euro:
    """Loss of the year that can be carried back at most: the loss, capped (1,000,000; 2,000,000 joint)."""
    cap = c.param_amount("loss.carryback_cap_joint" if is_joint(c) else "loss.carryback_cap")
    loss = total(c.get("loss_arising", tid) for tid in c.assessment.taxpayer_ids())
    return min(loss, cap)


@node("loss_carryback_received", citation="§ 10d Abs. 1 Satz 1, 2 EStG")
def loss_carryback_received(c: Calc) -> Euro:
    """Loss of a following year deducted from this year's total income (fact `hh.loss_carryback_received`).

    The amount comes from the calculation of that following year (see `calculate_years`). It cannot exceed
    the positive total income of the year.
    """
    received = c.amount("hh.loss_carryback_received", ZERO)
    gde = c.get("total_income")
    if received < ZERO or received > max(ZERO, gde):
        raise c.unsupported(
            "loss_carryback_received_invalid",
            "A carryback received must be between 0 and the total income of the year",
            "hh.loss_carryback_received",
        )
    return received


def _threshold(c: Calc) -> Euro:
    key = "loss.carryforward_threshold_joint" if is_joint(c) else "loss.carryforward_threshold"
    return c.param_amount(key)


@node("loss_carryforward_deduction", citation="§ 10d Abs. 2 EStG")
def loss_carryforward_deduction(c: Calc) -> Euro:
    """Carry-forward deducted: the balance, up to the total income after the carryback received.

    Up to 1,000,000 EUR (2,000,000 joint) without limit, above that 70 % of the excess (Mindestbesteuerung).
    The carryback has priority (Satz 3), so its amount is subtracted first.
    """
    balance = total(c.get("loss_opening", tid) for tid in c.assessment.taxpayer_ids())
    base = c.get("total_income") - c.get("loss_carryback_received")
    share = prozent(c.param_number("loss.carryforward_share_above"))
    return carryforward_deduction(balance, base, _threshold(c), share)


@node("loss_deduction", citation="§ 10d Abs. 1, 2 EStG")
def loss_deduction(c: Calc) -> Euro:
    """Carryback received plus carry-forward used; deducted from the total income before special expenses."""
    return c.get("loss_carryback_received") + c.get("loss_carryforward_deduction")


@node("loss_used", entity="taxpayer", citation="§ 10d Abs. 2 EStG, § 62d EStDV")
def loss_used(c: Calc) -> Euro:
    """Share of the carry-forward deduction that belongs to the taxpayer.

    Without a limit every balance is used up. In a joint assessment a partly used carry-forward of both
    spouses needs an allocation rule that the law does not give (NotSupported). A single holder uses it all.
    """
    deduction = c.get("loss_carryforward_deduction")
    opening = c.get("loss_opening", c.entity_id)
    others = [tid for tid in c.assessment.taxpayer_ids() if tid != c.entity_id]
    balance_all = opening + total(c.get("loss_opening", tid) for tid in others)
    if deduction == balance_all:
        return opening
    holders = [t for t in c.assessment.taxpayer_ids() if c.get("loss_opening", t) > ZERO]
    if len(holders) > 1:
        raise c.unsupported(
            "couple_loss_split",
            "The carry-forwards of both spouses are only partly deductible; the allocation is not supported",
        )
    return deduction if opening > ZERO else ZERO


@node("loss_carryforward_closing", entity="taxpayer", citation="§ 10d Abs. 4 Satz 2 EStG")
def loss_carryforward_closing(c: Calc) -> Euro:
    """Remaining loss carry-forward at the end of the year (to be determined separately, Abs. 4 Satz 1)."""
    return closing_balance(
        c.get("loss_opening", c.entity_id),
        c.get("loss_arising", c.entity_id),
        c.get("loss_carried_back", c.entity_id),
        c.get("loss_used", c.entity_id),
    )


@node("donation_opening", entity="taxpayer", citation="§ 10b Abs. 1 Satz 9 EStG")
def donation_opening(c: Calc) -> Euro:
    """Donation carry-forward at the start of the year."""
    return pot_balances(c, DONATION_POT)[c.entity_id]


@node("donation_carryforward_closing", entity="taxpayer", citation="§ 10b Abs. 1 Satz 9 und 10 EStG")
def donation_carryforward_closing(c: Calc) -> Euro:
    """Donations (carry-forward and this year) that exceed the cap of the year, carried into the next year.

    For spouses assessed jointly the cap is joint but the carry-forward is per spouse. If part of it stays
    and the split between the spouses is unknown (current donations, or both spouses hold a balance), the
    node raises NotSupported.
    """
    pool, deducted = donation_state(c)
    remaining = pool - deducted
    if remaining == ZERO:
        return ZERO
    if not is_joint(c):
        return remaining
    holders = [t for t in c.assessment.taxpayer_ids() if c.get("donation_opening", t) > ZERO]
    if donations_of_year(c) > ZERO or len(holders) != 1:
        raise c.unsupported(
            "couple_donation_split",
            "Excess donations of spouses assessed jointly cannot be allocated to one spouse",
            "hh.donations",
        )
    return remaining if c.entity_id in holders else ZERO
