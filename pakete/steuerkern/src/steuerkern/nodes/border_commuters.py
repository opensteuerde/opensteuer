"""Border commuters to Switzerland, France and Austria: wages taxed in Germany only. Not a node module.

Spec: docs/engine/e3r-foreign-church.md."""

from __future__ import annotations

from decimal import Decimal

from steuerkern.engine import Calc
from steuerkern.geld import Euro, ab_cent, prozent
from steuerkern.nodes._common import ZERO, days_in_year, table, ticked, whole_number

BORDER_STATES = ("schweiz", "frankreich", "oesterreich")
# France and Austria: home or work outside the border zone, employer is the state (it keeps the right to tax).
OBSTACLES = ("too_far", "public_employer")


def _not_met(c: Calc, key: str) -> Exception:
    return c.unsupported(
        "border_conditions_not_met",
        "The conditions of the border commuter rule are not met: the normal rules for foreign wages apply",
        key,
    )


def _check_conditions(c: Calc, prefix: str, state: str) -> None:
    """Days without a return home (Switzerland: Art. 15a Abs. 2 DBA with §§ 7 to 9 KonsVerCHEV; France: Art.
    13 Abs. 5 DBA; Austria: Art. 15 Abs. 6 DBA) and, except for Switzerland, the border zone."""
    if state != "schweiz" and ticked(c, prefix + "border_obstacles", OBSTACLES):
        raise _not_met(c, prefix + "border_obstacles")
    key = prefix + "border_days_away"
    away = whole_number(c, key, days_in_year(c.year), required=True)
    limit = int(table(c, "foreign.border_days_away_max")[state])
    if away > limit:
        raise _not_met(c, key)
    if c.flag(prefix + "border_full_time"):
        return
    worked = whole_number(c, prefix + "border_work_days", days_in_year(c.year), required=True)
    if state == "schweiz":
        # § 9 Abs. 2 KonsVerCHEV shortens the limit by the days of the contract; how a job of a few months or
        # with hours on five days counts is not settled, so only what passes the strict limit is computed.
        if Decimal(away) * int(c.param_number("foreign.swiss_border_reference_days")) > limit * worked:
            raise c.unsupported(
                "border_part_time_unclear",
                "Part-time or part-year work in Switzerland with more nights away than the shortened limit",
                key,
            )
        return
    share = Decimal(worked) * prozent(c.param_number("foreign.border_days_away_share"))
    if state == "oesterreich" and c.param_number("foreign.border_share_rounded_up") == 1:
        share = share.to_integral_value(rounding="ROUND_CEILING")  # agreement of 18/19.12.2023, from 2024
    if away > share:
        raise _not_met(c, key)


def border_withholding(c: Calc, prefix: str, state: str, method: str, wages: Euro) -> Euro:
    """Tax of the work state that is credited like wage tax (Art. 15a Abs. 3 DBA Switzerland: § 36 EStG).

    `prefix` starts the facts of the item. The conditions of the treaty are asked, never assumed.
    """
    _check_conditions(c, prefix, state)
    if method == "exempt":
        raise c.unsupported(
            "border_method_wrong",
            "The wages of a border commuter are taxed in Germany, they are not exempt",
            prefix + "method",
        )
    paid = c.amount(prefix + "tax_paid")
    if paid < ZERO:
        raise c.unsupported("negative_amount", f"{prefix}tax_paid must not be negative", prefix + "tax_paid")
    if state != "schweiz":
        if paid > ZERO:
            raise c.unsupported(
                "border_tax_not_creditable",
                "France and Austria may not tax a border commuter: such a tax is refunded there",
                prefix + "tax_paid",
            )
        return ZERO
    gross = c.amount(prefix + "border_gross", wages)
    if gross < wages:
        raise c.unsupported(
            "border_gross_too_low",
            f"{prefix}border_gross is the gross wage and cannot be below the taxable wage",
            prefix + "border_gross",
        )
    rate = prozent(c.param_number("foreign.swiss_border_withholding_max"))
    return min(paid, gross.mal(rate, ab_cent("Art. 15a Abs. 1 Satz 3 DBA Switzerland (cents kept)")))
