"""Helpers shared by the node modules. Not a node module itself."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from typing import Any

from steuerkern.engine import Calc
from steuerkern.geld import Euro, Rundung, ab_cent, geteilt_durch, prozent

ZERO = Euro(0)
MONTHS_PER_YEAR = 12
# Statutory doubling for spouses assessed jointly (§ 10 Abs. 3 Satz 2, § 10c Satz 2 EStG).
JOINT_FACTOR = 2


# Contexts in which the tax is assessed (child allowances as granted) and the matching surcharge bases
# (all child allowances, § 51a Abs. 2 EStG). The capital variants serve the Günstigerprüfung (§ 32d Abs. 6).
ASSESSMENT_CONTEXTS = ("assessment", "capital_flat", "capital_tariff")
SURCHARGE_CONTEXTS = ("surcharge", "capital_flat_surcharge", "capital_tariff_surcharge")
_SURCHARGE_OF = dict(zip(ASSESSMENT_CONTEXTS, SURCHARGE_CONTEXTS, strict=True))


def surcharge_context(c: Calc) -> str:
    """The surcharge context that belongs to the current context (same capital variant)."""
    return _SURCHARGE_OF.get(c.context, c.context)


def capital_mode(c: Calc) -> str:
    """ "flat" or "tariff": how capital income is taxed in the current context.

    The variant contexts fix it; in all others the result of the Günstigerprüfung (node
    `capital_tax_option`) decides.
    """
    if c.context in ("capital_flat", "capital_flat_surcharge"):
        return "flat"
    if c.context in ("capital_tariff", "capital_tariff_surcharge"):
        return "tariff"
    return str(c.get("capital_tax_option"))


def church_members(c: Calc) -> list[str]:
    """Members who owe church tax: it needs a home in the state, so not a person who lives abroad all year."""
    return [
        tid
        for tid in c.assessment.taxpayer_ids()
        if c.flag(f"tp.{tid}.church_member") and not c.flag(f"tp.{tid}.lives_abroad", False)
    ]


def church_rate_of_state(c: Calc, state: str) -> Decimal:
    rates = table(c, "church-tax.church_tax_rates")
    if state not in rates:
        raise c.unsupported("unknown_choice", "No church tax rate for this state")
    return prozent(rates[state])


def church_rate(c: Calc, tid: str) -> Decimal:
    """Church tax rate (as a factor) of a taxpayer in the current state; 0 without membership."""
    if not c.flag(f"tp.{tid}.church_member"):
        return Decimal(0)
    return church_rate_of_state(c, c.text(f"tp.{tid}.state"))


def total(amounts: Iterable[Euro]) -> Euro:
    result = ZERO
    for amount in amounts:
        result = result + amount
    return result


def fraction_of(
    amount: Euro, numerator: Decimal | int, denominator: int | Decimal, rounding: Rundung
) -> Euro:
    """`amount * numerator / denominator`, multiplying first so that exact results stay exact."""
    return Euro.gerundet(geteilt_durch(amount.betrag * numerator, denominator), rounding)


def joint_scaled(c: Calc, amount: Euro) -> Euro:
    """A per-person statutory amount, doubled for joint assessment."""
    return amount + amount if is_joint(c) else amount


def is_joint(c: Calc) -> bool:
    return c.assessment.filing == "joint"


def uses_splitting(c: Calc) -> bool:
    """Splitting tariff: joint assessment (§ 32a Abs. 5) or widow or special splitting (§ 32a Abs. 6)."""
    return bool(c.get("splitting_tariff"))


def expenses_halved(c: Calc) -> bool:
    """Separate assessment where the spouses jointly applied for half each (§ 26a Abs. 2 Satz 2 EStG)."""
    return c.assessment.filing == "separate" and c.flag("hh.separate_expenses_halved", False)


def shared_amount(c: Calc, key: str) -> Euro:
    """A household amount (special expenses, burdens, § 35a costs) as it counts for this assessment.

    Separate assessment (§ 26a Abs. 2 EStG): the amount is the share the taxpayer bore (Satz 1); with the
    joint application of Satz 2 it is the total of both spouses and each takes half (cents rounded down).
    The caps are then applied per spouse to the half amount (BFH 28.11.2019, III R 11/18).
    """
    amount = c.amount(key, ZERO)
    if expenses_halved(c):
        return fraction_of(amount, 1, 2, ab_cent("§ 26a Abs. 2 Satz 2 EStG (half, cents rounded down)"))
    return amount


def whole_number(c: Calc, key: str, upper: int, *, required: bool = False, default: int = 0) -> int:
    """A whole number between 0 and `upper` (months, days, km); anything else is not supported.

    Optional by default (missing means 0); with `required` a missing fact makes the node incomplete.
    """
    value = c.number(key) if required else c.number(key, Decimal(default))
    if value != value.to_integral_value() or not 0 <= value <= upper:
        raise c.unsupported("number_out_of_range", f"{key} must be a whole number between 0 and {upper}", key)
    return int(value)


def days_in_year(year: int) -> int:
    """Calendar days of the year (365 or 366), derived from the calendar."""
    return (date(year + 1, 1, 1) - date(year, 1, 1)).days


def months_fact(c: Calc, key: str, *, required: bool = False) -> int:
    return whole_number(c, key, MONTHS_PER_YEAR, required=required)


def table(c: Calc, key: str) -> dict[str, Any]:
    value = c.param(key)
    if not isinstance(value, dict):
        raise TypeError(f"Parameter {key} is not a table")
    return value


def children_with_claim(c: Calc) -> list[str]:
    """Children linked to a taxpayer of this assessment that count in at least one month (child_months > 0).

    "Allowance or benefit" (§ 24b Abs. 1, § 33 Abs. 3, § 33b Abs. 5, § 33a Abs. 2) is read as: the child
    has months of § 32 Abs. 3/4 status. Whether the child benefit is actually paid does not matter for
    these rules; entitlement to either allowance or benefit follows the same status.
    """
    linked = {link.child_id for link in c.assessment.child_links}
    return [cid for cid in c.assessment.child_ids() if cid in linked and c.get("child_months", cid) > 0]


def series(c: Calc, key: str) -> tuple[Decimal, ...]:
    value = c.param(key)
    if not isinstance(value, tuple):
        raise TypeError(f"Parameter {key} is not a list")
    return value


def party_reduction_basis(c: Calc) -> Euro:
    """Party donations that earn the § 34g reduction: cap / rate (1,650 / 50 % = 3,300), doubled if joint."""
    cap = c.param_amount("reductions.party_donation_reduction_cap")
    rate = prozent(c.param_number("reductions.party_donation_reduction_rate"))
    basis = Euro.gerundet(geteilt_durch(cap.betrag, rate), ab_cent("§ 34g Satz 1 Nr. 1, Satz 2 EStG (exact)"))
    return joint_scaled(c, basis)


def ticked(c: Calc, key: str, known: tuple[str, ...]) -> tuple[str, ...]:
    """What was ticked in a check list: codes joined by commas, or "none" for nothing of it."""
    text = c.text(key)
    if text == "none":
        return ()
    codes = tuple(text.split(","))
    if not set(codes) <= set(known):
        raise c.unsupported("unknown_choice", f"{key}: unknown value", key)
    return codes
