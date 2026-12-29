"""Readers for crypto files: exact headers, known rows only, reasons for the rest. All data is invented."""

from __future__ import annotations

from typing import Any

import pytest
from opensteuer_app.crypto_readers import (
    READERS,
    TEMPLATE_HEADER,
    Found,
    decode,
    price_coin,
    read_prices,
    read_table,
)
from opensteuer_app.document_worker import Refused

TR_HEADER = READERS[1].headers[0]
KRAKEN_HEADER = READERS[2].headers[1]


def template(*lines: str) -> Found:
    """Lines may leave out empty cells at the end."""
    width = len(TEMPLATE_HEADER)
    rows = [";".join((line.split(";") + [""] * width)[:width]) for line in lines]
    reader, found = read_table("\n".join([";".join(TEMPLATE_HEADER), *rows]))
    assert reader.id == "template"
    return found


def republic(*rows: dict[str, str], header: tuple[str, ...] = TR_HEADER, delimiter: str = ";") -> Found:
    base = {
        "datetime": "2025-03-01T09:15:30.123456Z",
        "date": "2025-03-01",
        "account_type": "DEFAULT",
        "category": "TRADING",
        "type": "BUY",
        "asset_class": "CRYPTO",
        "name": "Bitcoin",
        "symbol": "BTC",
        "shares": "0.01",
        "price": "50000.00",
        "amount": "-500.00",
        "fee": "-1.00",
        "tax": "",
        "currency": "EUR",
    }
    lines = [delimiter.join(header)]
    for number, row in enumerate(rows):
        content = {**base, "transaction_id": f"t{number}", **row}
        lines.append(delimiter.join(content.get(name, "") for name in header))
    reader, found = read_table("\n".join(lines))
    assert reader.id == "trade_republic"
    return found


def kraken(*rows: str) -> Found:
    """Cells of a row in the order of the header; the balance is written by the caller."""
    reader, found = read_table("\n".join([",".join(KRAKEN_HEADER), *rows]))
    assert reader.id == "kraken"
    return found


def reasons(found: Found) -> list[tuple[int, str]]:
    return [(row["row"], row["reason"]) for row in found.rejected]


def short(event: dict[str, Any]) -> tuple[Any, ...]:
    return event["kind"], event["out"], event["in"], event["value"], event["fee"]


# -- own template ----------------------------------------------------------------------------------------


def test_template_reads_every_kind_of_movement() -> None:
    found = template(
        "01.03.2025;09:00;Kauf;Börse;btc;0,5;;;20000;10",
        "02.03.2025;;Verkauf;Börse;BTC;0,1;;;5000,50;",
        "03.03.2025;;Tausch;Börse;BTC;0,1;ETH;2;5000",
        "04.03.2025;;Bezahlt;Börse;BTC;0,01;;;500",
        "05.03.2025;;Verschenkt;Börse;BTC;0,01",
        "06.03.2025;;Staking;Börse;ETH;0,001;;;3",
        "07.03.2025;;Ausgang;Börse;ETH;1",
        "07.03.2025;;Eingang;Stick;ETH;1",
    )
    assert found.rejected == []
    assert [short(event) for event in found.events] == [
        ("buy", None, ["BTC", "0.5"], "20000", "10"),
        ("sell", ["BTC", "0.1"], None, "5000.5", "0"),
        ("swap", ["BTC", "0.1"], ["ETH", "2"], "5000", "0"),
        ("spend", ["BTC", "0.01"], None, "500", "0"),
        ("gift", ["BTC", "0.01"], None, None, "0"),
        ("staking", None, ["ETH", "0.001"], "3", "0"),
        ("transfer_out", ["ETH", "1"], None, None, "0"),
        ("transfer_in", None, ["ETH", "1"], None, "0"),
    ]
    assert found.events[0]["time"] == "2025-03-01T08:00:00+00:00"
    assert found.events[1]["time"] == "2025-03-02"


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ("01.03.2025;;Miete;W;BTC;1;;;5", "kind"),
        ("2025-03-01;;Kauf;W;BTC;1;;;5", "date"),
        ("01.03.2025;;Kauf;W;BTC;1.000;;;5", "dot"),
        ("01.03.2025;;Kauf;W;BTC;eins;;;5", "number"),
        ("01.03.2025;;Kauf;W;BTC;0;;;5", "quantity"),
        ("01.03.2025;;Kauf;W;BTC;1;;;-5", "sign"),
        ("01.03.2025;;Kauf;;BTC;1;;;5", "wallet"),
        ("01.03.2025;;Tausch;W;BTC;1;BTC;1;5", "same_coin"),
        ("01.03.2025;;Kauf;W;BTC;1;ETH;1;5", "second_coin"),
        ("01.03.2025;;Kauf;W;EUR;1;;;5", "money"),
        ("01.03.2025;;Verkauf;W;BTC;1;;;5;;BNB;0,1", "fee_value"),
        ("01.03.2025;;Staking;W;ETH;1;;;5;1", "reward_fee"),
    ],
)
def test_template_names_the_reason_of_a_rejected_row(line: str, reason: str) -> None:
    found = template(line)
    assert (found.events, reasons(found)) == ([], [(2, reason)])


def test_template_fee_in_coins_is_a_payment_of_its_own_or_part_of_the_same_coin() -> None:
    found = template(
        "01.03.2025;;Verkauf;W;BTC;1;;;5000;4;BNB;0,01",
        "02.03.2025;;Verkauf;W;BTC;1;;;5000;;BTC;0,01",
    )
    assert [short(event) for event in found.events] == [
        ("coin_fee", ["BNB", "0.01"], None, "4", "0"),
        ("sell", ["BTC", "1"], None, "5000", "4"),
        ("sell", ["BTC", "1.01"], None, "5000", "0"),
    ]


def test_equal_lines_are_two_movements_and_keep_their_fingerprints() -> None:
    line = "01.03.2025;;Kauf;W;BTC;1;;;5"
    ids = [event["id"] for event in template(line, line).events]
    assert len(set(ids)) == 2
    assert [event["id"] for event in template(line).events] == ids[:1]


# -- Trade Republic --------------------------------------------------------------------------------------


@pytest.mark.parametrize(("header", "delimiter"), [(0, ";"), (1, ",")])
def test_trade_republic_with_both_published_headers(header: int, delimiter: str) -> None:
    found = republic(
        {},
        {"type": "SELL", "shares": "-0.01", "amount": "500.00"},
        {"asset_class": "STOCK", "symbol": "DE0001234567"},
        header=READERS[1].headers[header],
        delimiter=delimiter,
    )
    assert [short(event) for event in found.events] == [
        ("buy", None, ["BTC", "0.01"], "500", "1"),
        ("sell", ["BTC", "0.01"], None, "500", "1"),
    ]
    assert (found.ignored, found.rejected) == (1, [])


def test_trade_republic_midnight_means_that_the_time_is_unknown() -> None:
    found = republic({"datetime": "2025-03-01T00:00:00.000000Z"})
    assert found.events[0]["time"] == "2025-03-01"


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"type": "TRANSFER_IN"}, "kind"),
        ({"category": "CORPORATE_ACTION"}, "kind"),
        ({"currency": "USD"}, "currency"),
        ({"tax": "-3.00"}, "tax"),
        ({"amount": "500.00"}, "sign"),
        ({"amount": "-600.00"}, "amount"),
        ({"datetime": "2025-03-01"}, "date"),
        ({"asset_class": "", "type": "CRYPTO_BONUS"}, "kind"),
    ],
)
def test_trade_republic_rejects_what_it_does_not_know(change: dict[str, str], reason: str) -> None:
    found = republic(change)
    assert (found.events, reasons(found)) == ([], [(2, reason)])


# -- Kraken ----------------------------------------------------------------------------------------------


def test_kraken_joins_the_lines_of_a_trade_and_knows_its_own_codes() -> None:
    found = kraken(
        "a1,r1,2025-01-02 10:00:00,trade,,currency,ZEUR,spot / main,-1000.0000,2.6000,3997.4000",
        "a2,r1,2025-01-02 10:00:00,trade,,currency,XXBT,spot / main,0.0100000000,0.0000000000,0.0100000000",
        "b1,r2,2025-01-03 10:00:00,trade,,currency,XXBT,spot / main,-0.0050000000,0.0000100000,0.0049900000",
        "b2,r2,2025-01-03 10:00:00,trade,,currency,XETH,spot / main,0.2000000000,0.0000000000,0.2000000000",
        "c1,r3,2025-01-04 10:00:00,earn,reward,currency,ETH2.S,spot / main,0.001,0.0001,0.0009",
    )
    assert found.rejected == []
    assert sorted(short(event) for event in found.events) == [
        ("buy", None, ["BTC", "0.01"], "1000", "2.6"),
        ("staking", None, ["ETH", "0.0009"], None, "0"),
        ("swap", ["BTC", "0.00501"], ["ETH", "0.2"], None, "0"),
    ]
    # The first balance of the euros does not start at zero: rows before it are missing.
    assert found.notes == ["balance_gap"]


def test_kraken_deposits_withdrawals_and_what_stays_inside() -> None:
    found = kraken(
        ",r0,2025-01-01 10:00:00,deposit,,currency,XXBT,spot / main,1.0,0,",
        "a1,r0,2025-01-01 10:01:00,deposit,,currency,XXBT,spot / main,1.0,0,1.0",
        "a2,r1,2025-01-02 10:00:00,transfer,spottostaking,currency,XXBT,spot / main,-0.5,0,0.5",
        "a3,r2,2025-01-03 10:00:00,withdrawal,,currency,XXBT,spot / main,-0.4,0.0002,0.0998",
        "a4,r3,2025-01-04 10:00:00,transfer,,currency,FLR,spot / main,5,0,5",
        "a5,r4,2025-01-05 10:00:00,margin,,currency,ZEUR,spot / main,0,0,0",
        "a6,r5,2025-01-06 10:00:00,trade,,currency,XXBT,spot / main,-0.05,0,0.0498",
    )
    assert [short(event) for event in found.events] == [
        ("transfer_in", None, ["BTC", "1"], None, "0"),
        ("transfer_out", ["BTC", "0.4"], None, None, "0"),
        ("coin_fee", ["BTC", "0.0002"], None, None, "0"),
    ]
    assert reasons(found) == [(6, "airdrop_or_fork"), (7, "margin"), (8, "pair")]
    assert (found.ignored, found.notes) == (2, [])


def test_kraken_newest_row_first_is_no_gap_and_foreign_money_is_noted() -> None:
    found = kraken(
        "a2,r2,2025-01-03 10:00:00,trade,,currency,XXBT,spot / main,-0.5,0,0.5",
        "a3,r2,2025-01-03 10:00:00,trade,,currency,ZUSD,spot / main,40000,10,39990",
        "a1,r0,2025-01-01 10:01:00,deposit,,currency,XXBT,spot / main,1.0,0,1.0",
    )
    assert found.notes == ["foreign_money"]
    assert ("sell", ["BTC", "0.5"], None, None, "0") in [short(event) for event in found.events]


# -- detection and prices --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("", "unknown_format"),
        ("a;b;c\n1;2;3", "unknown_format"),
        (";".join(TEMPLATE_HEADER), "empty"),
        (";".join(TEMPLATE_HEADER) + "\n1;2", "damaged"),
        # One column more than in the published file: nobody knows what else has changed.
        (";".join((*TR_HEADER, "new")) + "\n", "unknown_format"),
    ],
)
def test_other_tables_are_refused(text: str, code: str) -> None:
    with pytest.raises(Refused, match=code):
        read_table(text)


def test_character_sets_of_spreadsheets() -> None:
    assert decode("\ufeffGebühr".encode()) == decode("Gebühr".encode("cp1252")) == "Gebühr"
    with pytest.raises(Refused, match="unsupported_type"):
        decode(b"PK\x03\x04\0\0")


def test_daily_closing_prices_of_the_archive() -> None:
    assert (price_coin("XBTEUR_1440.csv"), price_coin("ETHEUR_1440.csv")) == ("BTC", "ETH")
    assert price_coin("XBTUSD_1440.csv") is price_coin("XBTEUR_60.csv") is None
    assert read_prices("1735689600,90000,91000,89000,90500.5,12.5,300") == {"2025-01-01": "90500.5"}
    for wrong in ("1735689601,1,1,1,1,1,1", "1735689600,1,2,3,9,1,1", "1735689600,1,1,1", "x"):
        with pytest.raises(Refused, match="unknown_format"):
            read_prices(wrong)


def test_every_reader_names_its_evidence() -> None:
    assert {reader.id: reader.evidence for reader in READERS} == {
        "template": "own",
        "trade_republic": "published_test_file",
        "kraken": "official",
    }
    assert all(reader.source and reader.checked_on for reader in READERS)
