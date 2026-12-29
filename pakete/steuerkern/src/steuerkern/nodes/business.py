"""Business and self-employment income (Anlage G and S) and the trade tax reduction of § 35 EStG.

The current profit of a source is either a fact (`src.<id>.profit`, typically from kontor or a balance
sheet) or determined by cash accounting (`src.<id>.cash_accounting`, node `cash_profit`), never both.
Partnerships and other businesses with a separate finding are entries of their own
(`nodes/participations.py`), sales of shares of at least 1 percent see `nodes/share_sales.py`.
"""

from __future__ import annotations

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent
from steuerkern.nodes._common import ZERO, fraction_of, total
from steuerkern.nodes.disposal import disposals_of_kind
from steuerkern.nodes.participations import participation_income, participations_of

BUSINESS_KINDS = ("business", "self_employed")
RETAINED_PROFIT_CLAIM = "retained_profit_34a"
# Keys that only mean something with cash accounting.
DETERMINATION_PREFIXES = (
    "eur_",
    "travel_",
    "trip_abroad",
    "business_travel",
    "double_household",
    "dhh_",
    "home_office",
)


def _own_sources(c: Calc, tid: str, kind: str) -> list[str]:
    return c.assessment.sources_of(tid, kind)


@node("business_profit", entity="taxpayer", citation="§ 2 Abs. 1 Satz 1 Nr. 2 und 3, §§ 15, 18 EStG")
def business_profit(c: Calc) -> Euro:
    """Profit (may be negative) of all business (§ 15) and self-employed (§ 18) sources of the taxpayer,
    shares in partnerships, disposal gains, sales of shares (§ 17) and the taxable part of volunteer
    allowances.

    The current profit of a source see `source_profit`. A claim of the reduced rate for retained profits
    (§ 34a EStG, claim `retained_profit_34a`) is not supported.
    """
    if any(claim.kind == RETAINED_PROFIT_CLAIM for claim in c.assessment.claims):
        raise c.unsupported(
            "retained_profits",
            "Reduced rate for retained profits (§ 34a EStG): it needs a balance sheet (§ 4 Abs. 1 or § "
            "5) with withdrawals and contributions and the finding on retained profits of earlier years; "
            "the program does not make balance sheets, and with cash accounting the rate is not allowed",
        )
    sources = [sid for kind in BUSINESS_KINDS for sid in _own_sources(c, c.entity_id, kind)]
    own = total(source_profit(c, sid) for sid in sources)
    disposals = total(gain for kind in BUSINESS_KINDS for gain in disposals_of_kind(c, c.entity_id, kind))
    shares = participation_income(c, c.entity_id, *BUSINESS_KINDS) + c.get("share_sale_income")
    return own + disposals + shares + c.get("volunteer_income")


def source_profit(c: Calc, sid: str) -> Euro:
    """Taxable profit of a source: the profit fact minus the tax free part (§ 3 Nr. 40) plus the expenses
    that are not deductible (§ 3c Abs. 2). Both default to 0."""
    exempt = c.amount(f"src.{sid}.partial_income_exempt", ZERO)
    nondeductible = c.amount(f"src.{sid}.partial_income_nondeductible", ZERO)
    if exempt < ZERO or nondeductible < ZERO:
        raise c.unsupported(
            "negative_amount",
            f"Source {sid}: partial income amounts must not be negative",
            f"src.{sid}.partial_income_{'exempt' if exempt < ZERO else 'nondeductible'}",
        )
    return current_profit(c, sid) - exempt + nondeductible


def current_profit(c: Calc, sid: str) -> Euro:
    """Typed or determined profit of a source; facts of both ways together are refused. In the year of a
    sale or closure the result of the change to a balance sheet (§ 16 Abs. 2 Satz 2 EStG, EStR R 4.6) belongs
    to it (`src.<id>.disposal_transition_result`, 0 with a balance sheet)."""
    transition = ZERO
    if c.flag(f"src.{sid}.disposal", False):
        transition = c.amount(f"src.{sid}.disposal_transition_result")
    typed = f"src.{sid}.profit"
    if c.flag(f"src.{sid}.cash_accounting", False):
        if c.has_fact(typed):
            raise c.unsupported(
                "profit_method_mixed",
                f"Source {sid}: a typed profit and cash accounting cannot be combined",
                f"src.{sid}.cash_accounting",
            )
        return c.get("cash_profit", sid) + transition
    prefixes = tuple(f"src.{sid}.{name}" for name in DETERMINATION_PREFIXES)
    if any(fact.key.startswith(prefixes) for fact in c.assessment.facts):
        raise c.unsupported(
            "profit_method_mixed",
            f"Source {sid}: there are entries for the profit determination but cash accounting is off; "
            "use either the typed profit or the determination",
            f"src.{sid}.cash_accounting",
        )
    return c.amount(typed) + transition


def _commercial_profit(c: Calc, tid: str) -> Euro:
    """Commercial income that carries trade tax, all businesses of the person netted (BMF 03.11.2016)."""
    own = total(source_profit(c, sid) for sid in _own_sources(c, tid, "business"))
    return own + participation_income(c, tid, "business")


def _positive_income(c: Calc, tid: str) -> Euro:
    """Sum of the positive kinds of income of one person: gains and losses are netted inside a kind, never
    between kinds or with the spouse (BMF 03.11.2016 on § 35, Rn. 16)."""
    kinds = [
        _commercial_profit(c, tid)
        + total(disposals_of_kind(c, tid, "business"))
        + c.get("share_sale_income", tid),
        total(source_profit(c, sid) for sid in _own_sources(c, tid, "self_employed"))
        + participation_income(c, tid, "self_employed")
        + total(disposals_of_kind(c, tid, "self_employed"))
        + c.get("volunteer_income", tid),
        c.get("agriculture_income", tid),
        c.get("employment_income", tid),
        c.get("other_income", tid),
        c.get("rental_income", tid),
        c.get("capital_tariff_income", tid),
    ]
    return total(max(ZERO, amount) for amount in kinds)


def trade_tax_reduction_amount(c: Calc, tariff_tax: Euro) -> Euro:
    """§ 35 Abs. 1 EStG: 4 x trade tax base amount per business, at most the trade tax payable (Satz 5),
    all together at most the share of the tariff tax that falls on the commercial income (Satz 2).

    Satz 2: sum of the positive commercial income / sum of all positive income x tax. `tariff_tax` is the
    tariff tax after the credits of foreign tax (Satz 4: § 32d Abs. 6 Satz 2, § 34c Abs. 1 and 6); § 34g and
    § 35a come later (Satz 1). Income is netted per person and kind of income, and
    only positive sums count; base amounts of a person whose commercial income is not positive are left out
    (BMF 03.11.2016, BStBl I S. 1187, Rn. 10 and 16). Disposal gains and losses, also those of § 17, count in
    the denominator only (Rn. 14 and 16).
    Facts per business source: `src.<id>.trade_tax_base_amount` (Gewerbesteuer-Messbetrag) and
    `src.<id>.trade_tax_payable` (trade tax actually payable). Both are required if the profit
    is positive, else 0 is assumed. For a partnership they are the shares from the finding; the maximum of
    partnerships below it is capped there already (Rn. 25 and 26).
    """
    factor = c.param_number("reductions.trade_tax_factor")
    gross = ZERO
    for source in c.assessment.sources:
        if source.kind in ("self_employed", "agriculture") and (
            c.has_fact(f"src.{source.id}.trade_tax_base_amount")
            or c.has_fact(f"src.{source.id}.trade_tax_payable")
        ):
            raise c.unsupported(
                "trade_tax_without_trade",
                f"Source {source.id} is self-employed or a farm: no trade tax, § 35 EStG does not apply",
                f"src.{source.id}.trade_tax_base_amount",
            )
        if source.kind != "business":
            continue
        profit = source_profit(c, source.id)
        key_base = f"src.{source.id}.trade_tax_base_amount"
        key_tax = f"src.{source.id}.trade_tax_payable"
        if profit > ZERO:
            base, payable = c.amount(key_base), c.amount(key_tax)
        else:
            base, payable = c.amount(key_base, ZERO), c.amount(key_tax, ZERO)
        if base < ZERO or payable < ZERO:
            raise c.unsupported(
                "negative_amount",
                f"Source {source.id}: trade tax amounts must not be negative",
                key_base if base < ZERO else key_tax,
            )
        if _commercial_profit(c, source.taxpayer_id) > ZERO:
            gross = gross + min(base.mal(factor, ab_cent("§ 35 Abs. 1 Satz 1 EStG (exact)")), payable)
    ids = c.assessment.taxpayer_ids()
    for tid in ids:
        for entry in participations_of(c, tid, "business"):
            if _commercial_profit(c, tid) > ZERO:
                own = entry.trade_tax_base.mal(factor, ab_cent("§ 35 Abs. 1 Satz 1 EStG (exact)"))
                gross = gross + min(own, entry.trade_tax_payable) + entry.trade_tax_indirect
    if gross == ZERO:
        return ZERO
    commercial = total(max(ZERO, _commercial_profit(c, tid)) for tid in ids)
    positives = max(commercial, total(_positive_income(c, tid) for tid in ids))
    limit = fraction_of(
        tariff_tax, commercial.betrag, positives.betrag, ab_cent("§ 35 Abs. 1 Satz 2 EStG (cents kept)")
    )
    return min(gross, limit)


@node("trade_tax_reduction", citation="§ 35 EStG")
def trade_tax_reduction(c: Calc) -> Euro:
    """Reduction of the tariff tax for trade tax (factor 4 x base amount, capped, see the helper), taken after
    the credits of foreign tax (Satz 1 and 4)."""
    credits = c.get("capital_foreign_tax_credit") + c.get("income_tax_foreign_credit")
    return trade_tax_reduction_amount(c, c.get("tariff_tax") - credits)


__all__ = ["BUSINESS_KINDS", "business_profit", "trade_tax_reduction", "trade_tax_reduction_amount"]
