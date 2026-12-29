"""Withdrawal rule for debt interest (§ 4 Abs. 4a EStG; BMF 02.11.2018, BStBl I S. 1207; Anlage SZ).

See docs/engine/e3k-business-leftovers.md.
"""

from __future__ import annotations

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, kaufmaennisch_cent
from steuerkern.nodes._common import ZERO, fraction_of
from steuerkern.nodes.assets import money

ROUNDING = kaufmaennisch_cent("§ 4 Abs. 4a EStG: no rounding prescribed, commercial rounding to the cent")


@node("interest_add_back", entity="source", citation="§ 4 Abs. 4a EStG")
def interest_add_back(c: Calc) -> Euro:
    """Interest that is not deductible because more was withdrawn than earned and paid in.

    6 percent of the lower of the over-withdrawals added up since 1999 and the surplus of all withdrawals
    over all contributions, at most the interest on other than investment loans above 2,050 EUR. Up to 2,050
    EUR of interest nothing is asked. The profit is the one before this rule, without the expenses that are
    not deductible (Anlage SZ) and with the gain or loss of a sale of the business.
    """
    sid = c.entity_id
    exempt = c.param_amount("business.interest_exempt_from_withdrawal_rule")
    interest = money(c, f"src.{sid}.eur_interest_other")
    if interest <= exempt or c.get("flat_expenses_used"):
        return ZERO
    withdrawals = (
        money(c, f"src.{sid}.eur_withdrawals", None)
        + money(c, f"src.{sid}.eur_private_use")
        + c.get("business_car_private_use")
        + c.get("business_car_vat")
    )
    contributions = money(c, f"src.{sid}.eur_contributions", None)
    profit = c.get("cash_surplus") - c.get("nondeductible_expenses") + c.get("disposal_gain")
    if c.flag(f"src.{sid}.disposal", False):
        profit = profit + c.amount(f"src.{sid}.disposal_transition_result")
    over = withdrawals - contributions - profit + c.amount(f"src.{sid}.eur_over_withdrawals_prior")
    surplus = (
        withdrawals
        + money(c, f"src.{sid}.eur_withdrawals_prior", None)
        - contributions
        - money(c, f"src.{sid}.eur_contributions_prior", None)
    )
    base = max(ZERO, min(over, surplus))
    percent = c.param_number("business.withdrawal_interest_percent")
    return min(fraction_of(base, percent, 100, ROUNDING), interest - exempt)


__all__ = ["interest_add_back"]
