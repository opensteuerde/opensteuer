"""Other income (Anlage SO): recurring-benefit style services (§ 22 Nr. 3) and private sales (§ 23).

Both are aggregates per taxpayer. Holding periods are decided by the input: only sales inside the period
of § 23 Abs. 1 (including crypto assets) go into `private_sales_gains` and `private_sales_losses`.
Loss carry-forwards are the pots `other_services_22_3` and `private_sales_23`. A loss of the year is
carried back first (§ 10d Abs. 1, same kind of income, see § 22 Nr. 3 Satz 4 and § 23 Abs. 3 Satz 8);
the carryback is not computed, so a loss needs the claim `waive_loss_carryback` (carried forward in full)
and is NotSupported without it. See docs/engine/e1b-business-and-calibration.md, part B.
"""

from __future__ import annotations

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro
from steuerkern.nodes._common import ZERO
from steuerkern.nodes.assets import money
from steuerkern.nodes.losses import pot_balances

SERVICES_POT = "other_services_22_3"
SALES_POT = "private_sales_23"


def _waived(c: Calc) -> bool:
    return c.assessment.claim("waive_loss_carryback") is not None


def _require_waiver(c: Calc, what: str, fact: str) -> None:
    if not _waived(c):
        raise c.unsupported(
            "loss_without_waiver",
            f"A loss from {what} needs the claim waive_loss_carryback: the carryback is not computed",
            fact,
        )


def _services(c: Calc) -> Euro:
    """Net result: the amount entered after costs plus staking, lending and airdrops with their costs."""
    tid = c.entity_id
    crypto = money(c, f"tp.{tid}.crypto_services_income") - money(c, f"tp.{tid}.crypto_services_costs")
    return c.amount(f"tp.{tid}.services_22_3", ZERO) + crypto


def _sales_net(c: Calc) -> Euro:
    gains = c.amount(f"tp.{c.entity_id}.private_sales_gains", ZERO)
    losses = c.amount(f"tp.{c.entity_id}.private_sales_losses", ZERO)
    if gains < ZERO or losses < ZERO:
        raise c.unsupported(
            "negative_amount",
            "private_sales_gains and private_sales_losses must not be negative",
            f"tp.{c.entity_id}.private_sales_{'gains' if gains < ZERO else 'losses'}",
        )
    return gains - losses + c.get("rental_sale_gains")


@node("services_income", entity="taxpayer", citation="§ 22 Nr. 3 EStG")
def services_income(c: Calc) -> Euro:
    """Income from services (§ 22 Nr. 3) of the year: the net result, or 0 below the Freigrenze.

    A net result below 256 EUR (`other-income.other_services_limit`) is not taxable, from the limit on in
    full (Freigrenze). Losses are not offset with other income (Satz 3); they go to the pot
    `other_services_22_3` and reduce the same kind of income of later years (Satz 4). An opening pot
    together with a positive result is NotSupported: how the limit works on the result after the
    carry-forward is not settled.
    """
    result = _services(c)
    opening = pot_balances(c, SERVICES_POT)[c.entity_id]
    if result < ZERO:
        _require_waiver(c, "services (§ 22 Nr. 3)", f"tp.{c.entity_id}.services_22_3")
        return ZERO
    if result > ZERO and opening > ZERO:
        raise c.unsupported(
            "services_loss_carryforward",
            "A carry-forward of § 22 Nr. 3 losses together with income of the year is not supported",
            f"tp.{c.entity_id}.services_22_3",
        )
    return result if result >= c.param_amount("other-income.other_services_limit") else ZERO


@node("private_sales_income", entity="taxpayer", citation="§ 23 Abs. 3 EStG")
def private_sales_income(c: Calc) -> Euro:
    """Income from private sales (§ 23) of the year, per taxpayer.

    Gains and losses of the year offset each other (Satz 7: losses only against gains of the year). If the
    net gain is below the Freigrenze (`other-income.private_sales_limit`, 1,000 EUR from 2024), nothing is
    taxable (Satz 5, all or nothing; judged on the result of the year before an opening carry-forward,
    open point). Above it, the pot `private_sales_23` is used against the gain (Satz 8, § 10d).
    A net loss goes to the pot (needs the waiver claim, see the module text).
    """
    net = _sales_net(c)
    if net < ZERO:
        _require_waiver(c, "private sales (§ 23)", f"tp.{c.entity_id}.private_sales_losses")
        return ZERO
    if net < c.param_amount("other-income.private_sales_limit"):
        return ZERO
    return net - min(pot_balances(c, SALES_POT)[c.entity_id], net)


@node("services_closing", entity="taxpayer", citation="§ 22 Nr. 3 Satz 4 EStG")
def services_closing(c: Calc) -> Euro:
    """Pot `other_services_22_3` at the end of the year."""
    c.get("services_income")  # raises for a loss without the waiver claim
    return pot_balances(c, SERVICES_POT)[c.entity_id] + max(ZERO, -_services(c))


@node("private_sales_closing", entity="taxpayer", citation="§ 23 Abs. 3 Satz 8 EStG")
def private_sales_closing(c: Calc) -> Euro:
    """Pot `private_sales_23` at the end of the year."""
    c.get("private_sales_income")
    opening = pot_balances(c, SALES_POT)[c.entity_id]
    net = _sales_net(c)
    if net < ZERO:
        return opening - net
    if net < c.param_amount("other-income.private_sales_limit"):
        return opening
    return opening - min(opening, net)


@node("other_income", entity="taxpayer", citation="§ 2 Abs. 1 Satz 1 Nr. 7, 8 EStG")
def other_income(c: Calc) -> Euro:
    """Sonstige Einkuenfte: pensions (§ 22 Nr. 1, 5), recurring payments received (Nr. 1, 1a), services
    (Nr. 3) and private sales (§ 23)."""
    pensions = c.get("pension_income") + c.get("recurring_income")
    return pensions + c.get("services_income") + c.get("private_sales_income")
