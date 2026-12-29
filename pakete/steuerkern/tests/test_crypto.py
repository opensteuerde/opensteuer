"""Private sales of crypto assets: period, value, fees, rewards, open points (docs/engine/e5a-crypto.md)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from steuerkern.crypto import CRYPTO, CryptoAssessment, CryptoEvent, Ledger, free_from, run_ledger
from steuerkern.engine import Engine
from steuerkern.geld import Euro
from steuerkern.model import Taxpayer

D = Decimal


def event(name: str, kind: str, when: str, wallet: str = "W", **fields: Any) -> CryptoEvent:
    """`when` is a day with an optional hour: `2024-03-01 14`."""
    day, _, hour = when.partition(" ")
    moment = datetime.fromisoformat(day).replace(hour=int(hour or 12), tzinfo=UTC)
    for key in ("given", "got", "value", "fee"):
        if fields.get(key) is not None:
            fields[key] = D(str(fields[key]))
    return CryptoEvent(name, kind, moment, moment.date(), wallet, **fields)  # type: ignore[arg-type]


def buy(name: str, when: str, got: object, value: object, coin: str = "BTC", **more: Any) -> CryptoEvent:
    return event(name, "buy", when, gets=coin, got=got, value=value, **more)


def sell(name: str, when: str, given: object, value: object, coin: str = "BTC", **more: Any) -> CryptoEvent:
    return event(name, "sell", when, gives=coin, given=given, value=value, **more)


def run(*events: CryptoEvent, year: int = 2025, **options: Any) -> Ledger:
    return run_ledger(events, year, 1, **options)


def gains(ledger: Ledger) -> list[Euro | None]:
    return [sale.gain for sale in ledger.sales]


def codes(ledger: Ledger) -> list[str]:
    return [point.code for point in ledger.open]


# -- period ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("bought", "free"),
    [
        ("2024-03-15", "2025-03-16"),
        ("2024-02-29", "2025-03-01"),  # no 29.02.2025: the period ends on 28.02.2025
        ("2023-02-28", "2024-02-29"),  # ends on 28.02.2024, although that year has a 29th
        ("2024-12-31", "2026-01-01"),
        ("2023-03-01", "2024-03-02"),
    ],
)
def test_the_period_ends_with_the_same_day_of_the_next_year(bought: str, free: str) -> None:
    assert free_from(date.fromisoformat(bought), 1) == date.fromisoformat(free)


def test_a_sale_on_the_last_day_is_taxable_and_one_day_later_it_is_not() -> None:
    bought = buy("b", "2024-03-15", 1, 1000)
    assert gains(run(bought, sell("s", "2025-03-15", 1, 1500))) == [Euro(500)]
    free = run(bought, sell("s", "2025-03-16", 1, 1500))
    assert gains(free) == [Euro(0)]
    assert free.sales[0].taxable_quantity == 0


# -- value -----------------------------------------------------------------------------------------------

THREE = (buy("b1", "2025-01-10", 1, 100), buy("b2", "2025-02-10", 1, 200), sell("s", "2025-03-10", 1, 300))


def test_average_is_the_rule_and_first_in_first_out_is_permitted() -> None:
    assert gains(run(*THREE)) == [Euro(150)]
    assert gains(run(*THREE, default_method="fifo")) == [Euro(200)]


def test_the_period_follows_the_first_purchase_with_both_methods() -> None:
    events = (
        buy("old", "2023-01-01", 1, 100),
        buy("new", "2025-01-01", 1, 300),
        sell("s", "2025-02-01", D("1.5"), 600),
    )
    average, fifo = run(*events), run(*events, default_method="fifo")
    # Only the half coin of the second purchase is taxable: a third of the proceeds.
    assert average.sales[0].taxable_quantity == D("0.5")
    assert average.sales[0].proceeds == Euro(200)
    assert gains(average) == [Euro(100)]  # half of the average of 200
    assert gains(fifo) == [Euro(50)]  # half of 300


def test_the_method_stays_until_everything_is_sold() -> None:
    first = (buy("b1", "2025-01-10", 1, 100), sell("s1", "2025-01-20", 1, 100))
    second = (
        buy("b2", "2025-02-10", 1, 100),
        buy("b3", "2025-02-11", 1, 200),
        sell("s2", "2025-03-10", 1, 300),
    )
    ledger = run(*first, *second, methods={"b1": "average", "b2": "fifo"})
    assert [sale.method for sale in ledger.sales] == ["average", "fifo"]
    # Without the complete sale the position of b1 goes on, and so does its method.
    open_position = run(first[0], *second, methods={"b1": "average", "b2": "fifo"})
    assert open_position.sales[0].method == "average"
    assert open_position.methods == {"b1": "average"}


def test_every_wallet_and_every_coin_stands_for_itself() -> None:
    ledger = run(
        buy("b1", "2023-01-10", 1, 100),
        buy("b2", "2025-01-10", 1, 500, wallet="V"),
        buy("b3", "2025-01-10", 1, 50, coin="ETH"),
        sell("s", "2025-02-10", 1, 700, wallet="V"),
    )
    assert gains(ledger) == [Euro(200)]


# -- swaps, fees, services -------------------------------------------------------------------------------


def test_a_swap_sells_one_coin_and_buys_the_other_anew() -> None:
    ledger = run(
        buy("b", "2023-06-01", 1, 100),
        event("x", "swap", "2025-06-01", gives="BTC", given=1, gets="ETH", got=10, value=900, fee=5),
        sell("s", "2025-07-01", 10, 1000, coin="ETH"),
    )
    assert gains(ledger) == [Euro(0), Euro(100)]


def test_fees_raise_the_cost_and_are_split_between_taxable_and_free_coins() -> None:
    ledger = run(
        buy("b1", "2023-01-01", 1, 100, fee=10),
        buy("b2", "2025-01-01", 1, 100, fee=10),
        sell("s", "2025-02-01", 2, 400, fee=8),
    )
    sale = ledger.sales[0]
    assert (sale.proceeds, sale.cost, sale.fee, sale.gain) == (Euro(200), Euro(110), Euro(4), Euro(86))


def test_paying_with_coins_is_a_sale_and_a_gift_is_none() -> None:
    bought = buy("b", "2025-01-01", 2, 200)
    paid = event("p", "spend", "2025-02-01", gives="BTC", given=1, value=150)
    gift = event("g", "gift", "2025-02-02", gives="BTC", given=1)
    assert gains(run(bought, paid, gift)) == [Euro(50)]


# -- rewards ---------------------------------------------------------------------------------------------


def test_a_reward_is_income_and_a_purchase_at_its_market_price() -> None:
    reward = event("r", "reward", "2025-01-01", gets="ETH", got=1, value="300.005")
    ledger = run(reward, sell("s", "2025-02-01", 1, 350, coin="ETH"))
    assert [each.income for each in ledger.rewards] == [Euro("300.01")]
    assert gains(ledger) == [Euro("49.99")]


def test_a_reward_without_value_stays_open() -> None:
    ledger = run(event("r", "reward", "2025-01-01", gets="ETH", got=1))
    assert codes(ledger) == ["value"]
    assert ledger.rewards[0].income is None
    # In another year it does not matter as long as nothing of it is sold.
    assert codes(run(event("r", "reward", "2024-01-01", gets="ETH", got=1))) == []


# -- moves -----------------------------------------------------------------------------------------------


def test_a_move_to_an_own_wallet_keeps_purchase_date_and_cost() -> None:
    ledger = run(
        buy("b", "2024-06-01", 1, 100),
        event("m", "move", "2025-01-01", gives="BTC", given=1, to_wallet="V"),
        sell("s", "2025-05-01", 1, 400, wallet="V"),
        sell("t", "2025-07-01", 1, 400, wallet="V"),
    )
    assert ledger.sales[0].gain == Euro(300)
    assert ledger.sales[0].parts[0].acquired == date(2024, 6, 1)


def test_a_partial_move_needs_the_answer_which_coins_moved() -> None:
    events = (
        buy("b1", "2024-01-01", 1, 100),
        buy("b2", "2025-01-01", 1, 900),
        event("m", "move", "2025-02-01", gives="BTC", given=1, to_wallet="V"),
        sell("s", "2025-03-01", 1, 1000, wallet="V"),
    )
    assert codes(run(*events)) == ["move_order"]
    assert gains(run(*events, move_order="oldest", default_method="fifo")) == [Euro(0)]
    assert gains(run(*events, move_order="newest", default_method="fifo")) == [Euro(100)]


# -- open points -----------------------------------------------------------------------------------------


def test_missing_purchases_are_never_a_cost_of_zero() -> None:
    ledger = run(buy("b", "2025-01-01", 1, 100), sell("s", "2025-02-01", D("1.5"), 900))
    assert gains(ledger) == [None]
    assert [(p.code, p.event, p.quantity) for p in ledger.open] == [("purchase", "s", D("0.5"))]


def test_a_later_sale_after_a_gap_stays_open_too() -> None:
    ledger = run(
        sell("s1", "2024-02-01", 1, 900),
        buy("b", "2025-01-01", 1, 100),
        sell("s2", "2025-02-01", 1, 200),
    )
    assert gains(ledger) == [None]


def test_coins_of_unknown_origin_block_until_their_purchase_is_known() -> None:
    arrived = event("i", "receive", "2025-01-01", gets="BTC", got=1)
    sold = sell("s", "2025-02-01", 1, 500)
    assert codes(run(arrived, sold)) == ["origin"]
    known = event("i", "receive", "2025-01-01", gets="BTC", got=1, value=100, acquired=date(2024, 5, 1))
    assert gains(run(known, sold)) == [Euro(400)]


def test_coins_of_unknown_origin_are_free_a_year_after_they_came_in() -> None:
    arrived = event("i", "receive", "2024-01-31", gets="BTC", got=2)
    free = run(arrived, sell("s", "2025-02-01", 1, 500))
    assert (gains(free), codes(free)) == ([Euro(0)], [])
    assert codes(run(arrived, sell("s", "2025-01-31", 1, 500))) == ["origin"]
    # A younger purchase in the same wallet leaves open which coins were sold.
    assert codes(run(arrived, buy("b", "2025-01-01", 1, 400), sell("s", "2025-02-01", 1, 500))) == ["origin"]


def test_a_missing_price_matters_only_within_the_period() -> None:
    bought = buy("b", "2023-01-01", 1, None)
    assert gains(run(bought, sell("s", "2025-02-01", 1, None))) == [Euro(0)]
    late = run(buy("b", "2025-01-01", 1, None), sell("s", "2025-02-01", 1, None))
    assert codes(late) == ["value", "value"]


def test_coins_that_went_somewhere_need_a_purpose_only_within_the_period() -> None:
    out = event("o", "unknown_out", "2025-02-01", gives="BTC", given=1)
    assert codes(run(buy("b", "2025-01-01", 1, 100), out)) == ["purpose"]
    assert codes(run(buy("b", "2023-01-01", 1, 100), out)) == []


def test_within_one_second_coins_come_in_before_others_go_out() -> None:
    assert gains(run(sell("a", "2025-02-01", 1, 150), buy("z", "2025-02-01", 1, 100))) == [Euro(50)]


def test_holdings_name_the_day_from_which_a_sale_is_free() -> None:
    ledger = run(
        buy("b1", "2024-02-29", 1, 100), buy("b2", "2025-05-05", 2, 300), sell("s", "2025-06-01", 1, 1)
    )
    assert [(h.quantity, h.acquired, h.free_from) for h in ledger.holdings] == [
        (D(2), date(2025, 5, 5), date(2026, 5, 6))
    ]


# -- nodes and invariants --------------------------------------------------------------------------------


@pytest.mark.parametrize("year", [2023, 2024, 2025, 2026])
def test_the_nodes_sum_gains_losses_and_rewards_of_the_year(year: int) -> None:
    events = (
        buy("b", f"{year}-01-01", 3, 300),
        sell("s1", f"{year}-02-01", 1, 250),
        sell("s2", f"{year}-03-01", 1, 60),
        event("r", "reward", f"{year}-04-01", gets="ETH", got=1, value=20),
        sell("s3", f"{year - 1}-02-01", 1, 60),
    )
    case = CryptoAssessment(year=year, filing="single", taxpayers=(Taxpayer(id="a"),), events=events[:4])
    engine = Engine(case, nodes=CRYPTO)
    assert engine.value("crypto_gains", "a").value == Euro(150)
    assert engine.value("crypto_losses", "a").value == Euro(40)
    assert engine.value("crypto_rewards", "a").value == Euro(20)
    blocked = Engine(case.model_copy(update={"events": events}), nodes=CRYPTO).value("crypto_gains", "a")
    assert blocked.refusal is not None and blocked.refusal.code == "crypto_incomplete"


_quantities = st.decimals("0.000001", "1000", places=6)
_amounts = st.decimals("0.01", "100000", places=2)


@settings(max_examples=60, deadline=None)
@given(st.lists(st.tuples(_quantities, _amounts), min_size=1, max_size=8), st.data())
def test_selling_everything_in_pieces_costs_what_was_paid(
    bought: list[tuple[Decimal, Decimal]], data: st.DataObject
) -> None:
    events = [buy(f"b{n}", f"2025-01-{n + 1:02}", q, v) for n, (q, v) in enumerate(bought)]
    left, pieces = sum((q for q, _ in bought), D(0)), []
    while left > 0 and len(pieces) < 5:
        pieces.append(data.draw(st.decimals("0.000001", left, places=6)))
        left -= pieces[-1]
    if left:
        pieces.append(left)
    events += [sell(f"s{n}", f"2025-02-{n + 1:02}", q, 1) for n, q in enumerate(pieces)]
    for method in ("average", "fifo"):
        ledger = run(*events, default_method=method)
        cost = sum((s.cost.betrag for s in ledger.sales if s.cost is not None), D(0))
        assert abs(cost - sum((v for _, v in bought), D(0))) <= D("0.005") * len(pieces)
        assert ledger.holdings == () and ledger.open == ()
