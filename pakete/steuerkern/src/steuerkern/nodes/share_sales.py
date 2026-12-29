"""Sale of private shares in a company of at least 1 percent (§ 17 EStG).

The gain is business income without trade tax. It is taxed by the partial income method (§ 3 Nr. 40 Satz 1
Buchst. c, § 3c Abs. 2), so the capital gains tax and its allowance do not apply (§ 20 Abs. 8).
See docs/engine/e3q-participations.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, kaufmaennisch_cent
from steuerkern.nodes._common import ZERO, fraction_of, total, whole_number
from steuerkern.nodes.assets import money

MAX_SALES = 20
EVENTS = ("sale", "hidden_contribution", "liquidation", "repayment", "other")
LOSS_SHARES = ("held", "gifted", "bought_below", "mixed")
ROUNDING = kaufmaennisch_cent("§ 17 Abs. 3, § 3 Nr. 40 EStG (no rounding stated)")


@dataclass(frozen=True, slots=True)
class ShareSale:
    """One sale: `gain` before and `partial` after the partial income method, `taxable` after the allowance or
    the loss limit, `exempt` the tax free part (negative for a deductible loss)."""

    gain: Euro
    partial: Euro
    taxable: Euro
    exempt: Euro


def _percent(c: Calc, key: str) -> Decimal:
    value = c.number(key)
    if not 0 < value <= 100:
        raise c.unsupported("share_sale_percent", f"{key} must be above 0 and at most 100", key)
    return value


def _loss_counts(c: Calc, prefix: str) -> bool:
    """§ 17 Abs. 2 Satz 6 EStG: which losses may be deducted."""
    key = f"{prefix}_loss_shares"
    shares = c.text(key)
    if shares not in LOSS_SHARES:
        raise c.unsupported("unknown_choice", f"{key}: unknown value", key)
    if shares == "mixed":
        raise c.unsupported(
            "share_sale_loss_mixed",
            f"{prefix}: the limit of § 17 Abs. 2 Satz 6 EStG applies to a part of the shares only; the "
            "loss has to be split by blocks of shares",
            key,
        )
    if shares == "gifted":
        return c.flag(f"{prefix}_loss_predecessor")
    return shares == "held"


def _share_sale(c: Calc, prefix: str) -> ShareSale:
    event = c.text(f"{prefix}_event")
    if event not in EVENTS:
        raise c.unsupported("unknown_choice", f"{prefix}_event: unknown value", f"{prefix}_event")
    if event == "other":
        raise c.unsupported(
            "share_sale_event",
            f"{prefix}: move abroad (§ 6 AStG), seat moved (§ 17 Abs. 5), reorganisation (§ 13 UmwStG, "
            "§ 17 Abs. 6), § 50i and prices paid as a pension or depending on later profits need a valuation "
            "or data of other years",
            f"{prefix}_event",
        )
    holding = _percent(c, f"{prefix}_holding_percent")
    if holding < c.param_number("business.share_sale_min_holding"):
        raise c.unsupported(
            "share_sale_below_minimum",
            f"{prefix}: with less than 1 percent in all of the last five years § 17 EStG does not apply; the "
            "gain is capital income (§ 20 Abs. 2)",
            f"{prefix}_holding_percent",
        )
    sold = _percent(c, f"{prefix}_sold_percent")
    if sold > holding:
        raise c.unsupported(
            "share_sale_percent",
            f"{prefix}: more sold than the highest holding of the last five years",
            f"{prefix}_sold_percent",
        )
    costs = total(
        (
            money(c, f"{prefix}_costs"),
            money(c, f"{prefix}_acquisition_cost", None),
            money(c, f"{prefix}_extra_costs"),
            money(c, f"{prefix}_later_costs"),
        )
    )
    gain = money(c, f"{prefix}_price", None) - costs
    # § 3 Nr. 40 and § 3c Abs. 2 take the same share of price and costs, so the result can be split at once.
    exempt = fraction_of(gain, c.param_number("capital.partial_income_exempt_share"), 100, ROUNDING)
    partial = gain - exempt
    if gain < ZERO:
        if event == "repayment":
            # Repaid capital first lowers the acquisition costs; only what exceeds them is a gain.
            return ShareSale(ZERO, ZERO, ZERO, ZERO)
        if _loss_counts(c, prefix):
            return ShareSale(gain, partial, partial, exempt)
        return ShareSale(gain, partial, ZERO, ZERO)
    # Abs. 3 with R 17 Abs. 9 EStR: allowance and limit by the sold part of the company, on the taxable part.
    limit = fraction_of(c.param_amount("business.share_sale_allowance_threshold"), sold, 100, ROUNDING)
    allowance = fraction_of(c.param_amount("business.share_sale_allowance"), sold, 100, ROUNDING)
    allowance = max(ZERO, allowance - max(ZERO, partial - limit))
    return ShareSale(gain, partial, partial - min(allowance, partial), exempt)


@node("share_sales", entity="taxpayer", citation="§ 17 EStG, § 3 Nr. 40 Satz 1 Buchst. c, § 3c Abs. 2 EStG")
def share_sales(c: Calc) -> tuple[ShareSale, ...]:
    """Every sale of the taxpayer: 60 % of (price - costs of the sale - acquisition costs with later costs),
    minus the allowance of Abs. 3; losses only within the limits of Abs. 2 Satz 6."""
    tid = c.entity_id
    count = whole_number(c, f"tp.{tid}.share_sales", MAX_SALES)
    return tuple(_share_sale(c, f"tp.{tid}.share_sale_{n}") for n in range(1, count + 1))


@node("share_sale_income", entity="taxpayer", citation="§ 17 Abs. 1 Satz 1 EStG")
def share_sale_income(c: Calc) -> Euro:
    """Taxable result of all sales; business income (part of `business_profit`)."""
    return total(sale.taxable for sale in c.get("share_sales"))


__all__ = ["ShareSale"]
