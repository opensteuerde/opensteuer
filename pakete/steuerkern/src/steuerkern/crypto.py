"""Private sales of crypto assets (§ 23 Abs. 1 Satz 1 Nr. 2 EStG) and rewards (§ 22 Nr. 3 EStG) from single
events.

"Letter" is BMF 06.03.2025, IV C 1 - S 2256/00042/064/043, read on 22.12.2026; "Rn." is its paragraph. The
nodes stand in their own registry `CRYPTO`: their results are proposed for the aggregate facts of
nodes/other_income.py, which apply the exemption limits together with everything else. Spec:
docs/engine/e5a-crypto.md.

Nothing is assumed. What the events leave open and the result depends on becomes an `OpenPoint`, and the sale
concerned has no gain until it is settled.
"""

from __future__ import annotations

from bisect import insort
from calendar import monthrange
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from decimal import Decimal, localcontext
from typing import Literal

from pydantic import Field

from steuerkern.engine import Calc, Registry, node
from steuerkern.geld import Euro, geteilt_durch, kaufmaennisch_cent
from steuerkern.model import Assessment
from steuerkern.nodes._common import ZERO

__all__ = [
    "CRYPTO",
    "CryptoAssessment",
    "CryptoEvent",
    "Holding",
    "Ledger",
    "OpenPoint",
    "Reward",
    "Sale",
    "free_from",
    "run_ledger",
]

CRYPTO = Registry()

Kind = Literal["buy", "receive", "reward", "swap", "sell", "spend", "gift", "unknown_out", "move"]
Method = Literal["average", "fifo"]
MoveOrder = Literal["oldest", "newest"]

NOTHING = Decimal(0)
# Quantities have up to 18 decimals and prices are divided by them; the default of 28 digits is too short.
_DIGITS = 60
_CENTS = kaufmaennisch_cent("§ 23 Abs. 3 Satz 1 EStG (exact to the cent, no rounding rule)")


@dataclass(frozen=True, slots=True)
class CryptoEvent:
    """One movement in one wallet.

    `value` is the amount in euros without fees: the price paid or received, the agreed price of goods
    (Rn. 60), or the market price of a swap or reward (Rn. 58, 47). None means that nobody knows it yet. `fee`
    is in euros. A `receive` is a coin that was not bought here; `acquired` is None until its purchase is
    known. `day` is the calendar day in Germany.
    """

    id: str
    kind: Kind
    moment: datetime
    day: date
    wallet: str
    gives: str | None = None
    given: Decimal = NOTHING
    gets: str | None = None
    got: Decimal = NOTHING
    value: Decimal | None = None
    fee: Decimal = NOTHING
    acquired: date | None = None
    to_wallet: str | None = None


@dataclass(frozen=True, slots=True)
class OpenPoint:
    """What has to be known before the year can be computed.

    `purchase`: more coins left the wallet than ever came in, `quantity` is the gap. `origin`: coins came in
    without a purchase. `value`: the euro value of an event is missing. `purpose`: coins went out, and it is
    not known whether they were given in exchange for something. `move_order`: only a part of the coins was
    moved to another own wallet, and which ones is not regulated.
    """

    code: Literal["purchase", "origin", "value", "purpose", "move_order"]
    event: str
    quantity: Decimal = NOTHING


@dataclass(frozen=True, slots=True)
class Part:
    """Coins of one purchase within a sale."""

    acquired: date | None
    quantity: Decimal
    taxable: bool


@dataclass(frozen=True, slots=True)
class Sale:
    event: str
    kind: str
    day: date
    wallet: str
    asset: str
    quantity: Decimal
    parts: tuple[Part, ...]
    method: str
    taxable_quantity: Decimal
    # Of the coins held for no more than a year; None while something is open.
    proceeds: Euro | None = None
    cost: Euro | None = None
    fee: Euro | None = None
    open: tuple[OpenPoint, ...] = ()

    @property
    def gain(self) -> Euro | None:
        if self.proceeds is None or self.cost is None or self.fee is None:
            return None
        return self.proceeds - self.cost - self.fee


@dataclass(frozen=True, slots=True)
class Reward:
    event: str
    day: date
    wallet: str
    asset: str
    quantity: Decimal
    income: Euro | None


@dataclass(frozen=True, slots=True)
class Holding:
    wallet: str
    asset: str
    acquired: date | None
    quantity: Decimal
    free_from: date | None


@dataclass(frozen=True, slots=True)
class Ledger:
    sales: tuple[Sale, ...]
    rewards: tuple[Reward, ...]
    holdings: tuple[Holding, ...]
    open: tuple[OpenPoint, ...]
    # The method of every position in use at the end of the year, by the event that opened it (Rn. 62).
    methods: Mapping[str, str]


@dataclass(slots=True)
class _Lot:
    acquired: date | None
    # Purchase day, or the day an unknown purchase was over at the latest: when the coins came in.
    since: date
    moment: datetime
    quantity: Decimal
    cost: Decimal
    # Events whose missing value makes the cost unknown.
    unvalued: frozenset[str] = frozenset()


@dataclass(slots=True)
class _Position:
    """The coins of one kind in one wallet. `pool` is what all of them cost together, for the average."""

    opened_by: str = ""
    sold_out: bool = True
    lots: list[_Lot] = field(default_factory=list)
    quantity: Decimal = NOTHING
    pool: Decimal = NOTHING
    unvalued: frozenset[str] = frozenset()
    # Reasons that end when the position is empty, and those that never end.
    doubts: dict[str, OpenPoint] = field(default_factory=dict)
    gaps: dict[str, OpenPoint] = field(default_factory=dict)

    def add(self, event_id: str, lot: _Lot) -> None:
        if not self.lots and self.sold_out:
            self.opened_by = event_id
        self.sold_out = False
        # Coins from another wallet keep their purchase date and take their place among the others.
        insort(self.lots, lot, key=lambda each: (each.acquired or date.min, each.moment))
        self.quantity += lot.quantity
        self.pool += lot.cost
        self.unvalued |= lot.unvalued


def free_from(acquired: date, years: int) -> date:
    """First day on which a sale is no longer within the period of § 23 Abs. 1 Satz 1 Nr. 2 EStG.

    The day of the purchase does not count (§ 187 Abs. 1 BGB, § 108 Abs. 1 AO); the period ends with the day
    of the same number, and with the last day of the month if there is none (§ 188 Abs. 2 and 3 BGB): bought
    on 29.02.2024, tax-free from 01.03.2025.
    """
    year = acquired.year + years
    last = min(acquired.day, monthrange(year, acquired.month)[1])
    return date(year, acquired.month, last) + timedelta(days=1)


def _share(amount: Decimal, part: Decimal, whole: Decimal) -> Decimal:
    return amount if part == whole else geteilt_durch(amount * part, whole)


def _take(position: _Position, quantity: Decimal, method: str, order: MoveOrder = "oldest") -> list[_Lot]:
    """Removes coins, the first bought first (Rn. 61). Their cost is that of the lots or the average."""
    taken: list[_Lot] = []
    left = quantity
    while left > NOTHING and position.lots:
        at = 0 if order == "oldest" else -1
        lot = position.lots[at]
        part = min(lot.quantity, left)
        cost = _share(lot.cost, part, lot.quantity)
        unvalued = lot.unvalued
        if method == "average":
            taken_cost, unvalued = _share(position.pool, part, position.quantity), position.unvalued
        else:
            taken_cost = cost
        taken.append(_Lot(lot.acquired, lot.since, lot.moment, part, taken_cost, unvalued))
        position.pool -= taken_cost
        position.quantity -= part
        lot.quantity -= part
        lot.cost -= cost
        left -= part
        if lot.quantity == NOTHING:
            position.lots.pop(at)
    if method == "fifo":
        position.unvalued = frozenset().union(*(lot.unvalued for lot in position.lots))
    if not position.lots:
        position.pool, position.unvalued = NOTHING, frozenset()
    return taken


def run_ledger(
    events: Iterable[CryptoEvent],
    year: int,
    period_years: int,
    methods: Mapping[str, str] | None = None,
    default_method: Method = "average",
    move_order: MoveOrder | None = None,
) -> Ledger:
    """Goes through all events since the first purchase; sales and rewards of `year` come out.

    The view is per wallet and coin (Rn. 62). The holding period follows the first purchase first; the value
    is the average of all coins of the position or, as the permitted simplification, that of the first ones
    (Rn. 61).
    `methods` names it for the positions that already have one, by the event that opened them.
    """
    chosen = methods or {}
    positions: dict[tuple[str, str], _Position] = defaultdict(_Position)
    sales: list[Sale] = []
    rewards: list[Reward] = []
    in_use: dict[str, str] = {}

    def leave(event: CryptoEvent) -> tuple[_Position, list[_Lot], str]:
        """Coins leave a wallet; the gap to what is known to be there is noted."""
        position = positions[event.wallet, event.gives or ""]
        method = chosen.get(position.opened_by, default_method)
        if event.day.year <= year and position.lots:
            in_use[position.opened_by] = method
        gap = event.given - position.quantity
        if gap > NOTHING:
            position.gaps[event.id] = OpenPoint("purchase", event.id, gap)
        order: MoveOrder = "oldest"
        if event.kind == "move":
            order = move_order or "oldest"
            days = {lot.acquired for lot in position.lots}
            if move_order is None and len(days) > 1 and event.given < position.quantity:
                position.doubts[event.id] = OpenPoint("move_order", event.id)
        return position, _take(position, event.given, method, order), method

    def close(position: _Position, event: CryptoEvent) -> None:
        if not position.lots:
            position.doubts = {}
            # Only a sale ends the choice of the method, not a move or a gift (Rn. 62).
            position.sold_out = event.kind in ("sell", "swap", "spend")

    def give_away(event: CryptoEvent) -> None:
        position = positions[event.wallet, event.gives or ""]
        doubts = dict(position.doubts)
        if {point.code for point in doubts.values()} == {"origin"} and all(
            event.day >= free_from(lot.since, period_years) for lot in position.lots
        ):
            # Coins that have been here for more than a year are free whenever they were bought.
            doubts = {}
        position, lots, method = leave(event)
        if event.day.year == year and event.kind != "gift":
            points = {**doubts, **position.gaps}
            sales.append(_sale(event, lots, list(points.values()), period_years, method))
        close(position, event)

    def move(event: CryptoEvent) -> None:
        position, lots, _ = leave(event)
        target = positions[event.to_wallet or "", event.gives or ""]
        target.doubts.update(position.doubts)
        target.gaps.update(position.gaps)
        for lot in lots:
            target.add(event.id, lot)
        close(position, event)

    with localcontext() as context:
        context.prec = _DIGITS
        # Within one second coins come in before others go out; apart from that the order of the file counts.
        for event in sorted(events, key=lambda each: (each.moment, each.gives is not None)):
            if event.kind == "move":
                move(event)
                continue
            if event.gives is not None:
                give_away(event)
            if event.gets is not None:
                position = positions[event.wallet, event.gets]
                if event.kind == "receive" and event.acquired is None:
                    position.doubts[event.id] = OpenPoint("origin", event.id, event.got)
                # The fee of a swap belongs to the sale (Rn. 59), that of a purchase to the cost.
                fee = event.fee if event.kind != "swap" else NOTHING
                acquired = event.acquired if event.kind == "receive" else event.day
                position.add(
                    event.id,
                    _Lot(
                        acquired=acquired,
                        since=acquired or event.day,
                        moment=event.moment,
                        quantity=event.got,
                        cost=(event.value or NOTHING) + fee,
                        unvalued=frozenset({event.id} if event.value is None else ()),
                    ),
                )
                if event.kind == "reward" and event.day.year == year:
                    income = None if event.value is None else Euro.gerundet(event.value, _CENTS)
                    rewards.append(Reward(event.id, event.day, event.wallet, event.gets, event.got, income))
    holdings = tuple(
        Holding(
            wallet,
            asset,
            lot.acquired,
            lot.quantity,
            None if lot.acquired is None else free_from(lot.acquired, period_years),
        )
        for (wallet, asset), position in sorted(positions.items())
        for lot in position.lots
    )
    points = {(p.code, p.event): p for sale in sales for p in sale.open}
    points |= {("value", r.event): OpenPoint("value", r.event) for r in rewards if r.income is None}
    return Ledger(tuple(sales), tuple(rewards), holdings, tuple(points.values()), in_use)


def _sale(event: CryptoEvent, lots: list[_Lot], doubts: list[OpenPoint], years: int, method: str) -> Sale:
    """Proceeds, cost and fees of the coins held for no more than a year (Rn. 57, 58)."""
    parts = tuple(
        Part(
            lot.acquired,
            lot.quantity,
            lot.acquired is not None and event.day < free_from(lot.acquired, years),
        )
        for lot in lots
    )
    taxable = sum((part.quantity for part in parts if part.taxable), NOTHING)
    sale = Sale(
        event.id, event.kind, event.day, event.wallet, event.gives or "", event.given, parts, method, taxable
    )
    if doubts:
        return replace(sale, open=tuple(doubts))
    if taxable == NOTHING:
        # Nothing to compute: neither the value nor the purpose matters any more.
        return replace(sale, proceeds=ZERO, cost=ZERO, fee=ZERO)
    points = []
    if event.kind == "unknown_out":
        points.append(OpenPoint("purpose", event.id))
    elif event.value is None:
        points.append(OpenPoint("value", event.id))
    counted = [lot for lot, part in zip(lots, parts, strict=True) if part.taxable]
    points += [OpenPoint("value", each) for each in sorted(frozenset().union(*(c.unvalued for c in counted)))]
    if points or event.value is None:
        return replace(sale, open=tuple(points))
    return replace(
        sale,
        proceeds=Euro.gerundet(_share(event.value, taxable, event.given), _CENTS),
        cost=Euro.gerundet(sum((lot.cost for lot in counted), NOTHING), _CENTS),
        fee=Euro.gerundet(_share(event.fee, taxable, event.given), _CENTS),
    )


class CryptoAssessment(Assessment):
    """An assessment together with the crypto events of one of its taxpayers."""

    events: tuple[CryptoEvent, ...] = ()
    methods: dict[str, str] = Field(default_factory=dict)
    default_method: Method = "average"
    move_order: MoveOrder | None = None


@node(
    "crypto_ledger",
    entity="taxpayer",
    citation="§ 23 Abs. 1 Satz 1 Nr. 2, Abs. 3 Satz 1 EStG; § 108 Abs. 1 AO; BMF 06.03.2025, Rn. 53 to 63",
    target=CRYPTO,
)
def crypto_ledger(c: Calc) -> Ledger:
    """Sales and rewards of the year, coins still held and what is still open."""
    case = c.assessment
    if not isinstance(case, CryptoAssessment):
        raise TypeError("The crypto nodes need a CryptoAssessment")
    years = int(c.param_number("crypto.private_sale_period"))
    return run_ledger(case.events, c.year, years, case.methods, case.default_method, case.move_order)


def _settled(c: Calc) -> Ledger:
    ledger: Ledger = c.get("crypto_ledger")
    if ledger.open:
        raise c.unsupported(
            "crypto_incomplete", "Purchases, values or the use of some coins are not known yet"
        )
    return ledger


@node("crypto_gains", entity="taxpayer", citation="§ 23 Abs. 3 Satz 1 EStG", target=CRYPTO)
def crypto_gains(c: Calc) -> Euro:
    """Sum of the sales with a gain, for `private_sales_gains`."""
    return sum((s.gain for s in _settled(c).sales if s.gain is not None and s.gain > ZERO), ZERO)


@node("crypto_losses", entity="taxpayer", citation="§ 23 Abs. 3 Satz 1, 7 EStG", target=CRYPTO)
def crypto_losses(c: Calc) -> Euro:
    """Sum of the sales with a loss without its sign, for `private_sales_losses`."""
    return -sum((s.gain for s in _settled(c).sales if s.gain is not None and s.gain < ZERO), ZERO)


@node(
    "crypto_rewards",
    entity="taxpayer",
    citation="§ 22 Nr. 3 EStG; BMF 06.03.2025, Rn. 47 to 48a, 65, 70 to 73",
    target=CRYPTO,
)
def crypto_rewards(c: Calc) -> Euro:
    """Market price of the coins received for staking, lending or an airdrop, for `crypto_services_income`."""
    return sum((r.income for r in _settled(c).rewards if r.income is not None), ZERO)
