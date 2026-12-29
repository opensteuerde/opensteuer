"""Readers for files with crypto transactions (docs/app/e5a-crypto-import.md).

A reader is chosen by the exact header of the file, never by its name, and takes only rows it knows. A row
about crypto that is not known is rejected with a reason and listed; rows about anything else are only
counted. Names, account numbers and notes in the files are dropped. Runs in the child process
crypto_worker.py.

A movement is a JSON object: `id` (fingerprint, so that the same row counts once), `kind`, `time` (UTC, or a
bare day if the file names no time), `wallet`, `out` and `in` as [coin, quantity], `value` and `fee` in euros
without sign, `row`. Quantities and amounts are decimal text.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo

from opensteuer_app.document_worker import Refused

MAX_ROWS = 50_000
GERMANY = ZoneInfo("Europe/Berlin")
FIAT = frozenset({"EUR", "USD", "GBP", "CHF", "CAD", "JPY", "AUD"})
_COIN = re.compile(r"^[A-Z0-9][A-Z0-9.$_-]{0,19}$")
_PLAIN = re.compile(r"^-?\d{1,30}(\.\d{1,30})?$")


@dataclass
class Found:
    """What a file contains."""

    events: list[dict[str, Any]] = field(default_factory=list)
    rejected: list[dict[str, Any]] = field(default_factory=list)
    ignored: int = 0
    # Codes of remarks about the whole file.
    notes: list[str] = field(default_factory=list)

    def reject(self, row: int, reason: str, text: str = "") -> None:
        self.rejected.append({"row": row, "reason": reason, "text": text[:80]})


@dataclass(frozen=True)
class Reader:
    """`evidence` says where the header comes from: official documentation, a published test file, or our
    own."""

    id: str
    provider: str
    headers: tuple[tuple[str, ...], ...]
    delimiters: str
    evidence: str
    source: str
    checked_on: str
    read: Callable[[list[dict[str, str]]], Found]


class _Bad(Exception):
    """The row is not as expected; the text is the code of the reason."""


def _number(text: str) -> Decimal:
    if not _PLAIN.match(text):
        raise _Bad("number")
    return Decimal(text)


def _coin(text: str) -> str:
    coin = text.strip().upper()
    if not _COIN.match(coin):
        raise _Bad("coin")
    return coin


def _fingerprint(*parts: object) -> str:
    return hashlib.sha256("|".join(str(part) for part in parts).encode()).hexdigest()[:20]


def _plain(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _event(
    kind: str,
    key: Iterable[object],
    row: int,
    time: str,
    wallet: str,
    *,
    out: tuple[str, Decimal] | None = None,
    into: tuple[str, Decimal] | None = None,
    value: Decimal | None = None,
    fee: Decimal = Decimal(0),
) -> dict[str, Any]:
    for leg in (out, into):
        if leg is not None and leg[1] <= 0:
            raise _Bad("quantity")
    if fee < 0 or (value is not None and value < 0):
        raise _Bad("sign")
    return {
        "id": _fingerprint(wallet, *key),
        "kind": kind,
        "row": row,
        "time": time,
        "wallet": wallet,
        "out": None if out is None else [out[0], _plain(out[1])],
        "in": None if into is None else [into[0], _plain(into[1])],
        "value": None if value is None else _plain(value),
        "fee": _plain(fee),
    }


# -- own template ----------------------------------------------------------------------------------------

TEMPLATE_HEADER = (
    "Datum",
    "Uhrzeit",
    "Vorgang",
    "Wallet",
    "Coin",
    "Menge",
    "Coin erhalten",
    "Menge erhalten",
    "Wert in Euro",
    "Gebühr in Euro",
    "Gebühr-Coin",
    "Gebühr-Menge",
    "Notiz",
)
# Coins that come in, coins that go out, and whether a value in euros belongs to it.
_TEMPLATE_KINDS = {
    "kauf": ("buy", "in"),
    "verkauf": ("sell", "out"),
    "tausch": ("swap", "both"),
    "bezahlt": ("spend", "out"),
    "verschenkt": ("gift", "out"),
    "staking": ("staking", "in"),
    "lending": ("lending", "in"),
    "airdrop": ("airdrop", "in"),
    "ausgang": ("transfer_out", "out"),
    "eingang": ("transfer_in", "in"),
}


def _german(text: str) -> Decimal:
    """`1234,56`. A dot could be a decimal point or separate thousands, so it is refused, not interpreted."""
    if "." in text:
        raise _Bad("dot")
    return _number(text.replace(",", ".").replace(" ", ""))


def _template_time(day: str, clock: str) -> str:
    try:
        parsed = datetime.strptime(day, "%d.%m.%Y")
        if not clock:
            return parsed.date().isoformat()
        pattern = "%H:%M:%S" if clock.count(":") == 2 else "%H:%M"
        at = datetime.strptime(clock, pattern).time()
    except ValueError:
        raise _Bad("date") from None
    return datetime.combine(parsed.date(), at, GERMANY).astimezone(UTC).isoformat()


def _read_template(rows: list[dict[str, str]]) -> Found:
    found = Found()
    seen: Counter[tuple[str, ...]] = Counter()
    for number, row in enumerate(rows, start=2):
        content = tuple(row[name] for name in TEMPLATE_HEADER[:-1])
        if not any(content):
            continue
        # Two equal lines in one file are two transactions; the same line in another file is the same one.
        seen[content] += 1
        try:
            kind, direction = _TEMPLATE_KINDS.get(row["Vorgang"].lower(), ("", ""))
            if not kind:
                raise _Bad("kind")
            first = (_coin(row["Coin"]), _german(row["Menge"]))
            second = None
            if direction == "both":
                second = (_coin(row["Coin erhalten"]), _german(row["Menge erhalten"]))
                if second[0] == first[0]:
                    raise _Bad("same_coin")
            elif row["Coin erhalten"] or row["Menge erhalten"]:
                raise _Bad("second_coin")
            if any(leg is not None and leg[0] in FIAT for leg in (first, second)):
                raise _Bad("money")
            value = _german(row["Wert in Euro"]) if row["Wert in Euro"] else None
            fee = _german(row["Gebühr in Euro"]) if row["Gebühr in Euro"] else Decimal(0)
            time = _template_time(row["Datum"], row["Uhrzeit"])
            wallet = " ".join(row["Wallet"].split())[:60]
            if not wallet:
                raise _Bad("wallet")
            key = (*content, seen[content])
            out, into = (None, first) if direction == "in" else (first, second)
            events = []
            if row["Gebühr-Coin"] or row["Gebühr-Menge"]:
                coin, quantity = _coin(row["Gebühr-Coin"]), _german(row["Gebühr-Menge"])
                if (
                    out is not None
                    and coin == out[0]
                    and not row["Gebühr in Euro"]
                    and kind != "transfer_out"
                ):
                    # Paid in the coin that goes out: more of it leaves for the same price.
                    out = (coin, out[1] + quantity)
                elif into is not None and coin == into[0] and not row["Gebühr in Euro"]:
                    into = (coin, into[1] - quantity)
                else:
                    # Coins given for a service are a sale of their own at their market price (Rn. 60).
                    worth = fee if row["Gebühr in Euro"] else None
                    if worth is None and kind not in ("transfer_out", "transfer_in"):
                        raise _Bad("fee_value")
                    events.append(
                        _event(
                            "coin_fee", (*key, "fee"), number, time, wallet, out=(coin, quantity), value=worth
                        )
                    )
            if kind in ("transfer_out", "transfer_in", "gift"):
                fee, value = Decimal(0), None
            if kind in ("staking", "lending", "airdrop") and fee:
                raise _Bad("reward_fee")
            events.append(_event(kind, key, number, time, wallet, out=out, into=into, value=value, fee=fee))
            found.events += events
        except _Bad as bad:
            found.reject(number, str(bad), " ".join(part for part in content[:6] if part))
    return found


# -- Trade Republic --------------------------------------------------------------------------------------

_TR_COMMON = (
    "datetime",
    "date",
    "account_type",
    "category",
    "type",
    "asset_class",
    "name",
    "symbol",
    "shares",
    "price",
    "amount",
    "fee",
    "tax",
    "currency",
    "original_amount",
    "original_currency",
    "fx_rate",
    "description",
    "transaction_id",
)
_TR_PARTY = ("counterparty_name", "counterparty_iban", "payment_reference")
_TR_WALLET = "Trade Republic"


def _read_trade_republic(rows: list[dict[str, str]]) -> Found:
    found = Found()
    seen: Counter[str] = Counter()
    for number, row in enumerate(rows, start=2):
        if row["asset_class"] != "CRYPTO":
            if "CRYPTO" in row["type"].upper() or "CRYPTO" in row["category"].upper():
                found.reject(number, "kind", row["type"])
            else:
                found.ignored += 1
            continue
        try:
            if row["type"] not in ("BUY", "SELL") or row["category"] != "TRADING":
                raise _Bad("kind")
            if row["currency"] != "EUR":
                raise _Bad("currency")
            if row["tax"] and _number(row["tax"]) != 0:
                raise _Bad("tax")
            buys = row["type"] == "BUY"
            shares, amount = _number(row["shares"]), _number(row["amount"])
            fee = _number(row["fee"]) if row["fee"] else Decimal(0)
            # Money that leaves is negative, and so is a fee; anything else would mean that we misread the
            # file.
            if (shares > 0) != buys or (amount < 0) != buys or fee > 0:
                raise _Bad("sign")
            allowed = Decimal("0.01") + abs(shares) * Decimal("0.000001")
            if abs(abs(shares) * _number(row["price"]) - abs(amount)) > allowed:
                raise _Bad("amount")
            coin = _coin(row["symbol"])
            try:
                time = datetime.fromisoformat(row["datetime"])
                day = date.fromisoformat(row["date"])
            except ValueError:
                raise _Bad("date") from None
            if time.tzinfo is None:
                raise _Bad("date")
            # Older rows have no time; midnight then stands for the whole day.
            bare = row["datetime"].endswith(("T00:00:00.000000Z", "T00:00:00Z", "T00:00:00.000Z"))
            when = day.isoformat() if bare else time.astimezone(UTC).isoformat()
            key = row["transaction_id"]
            if not key:
                content = "|".join(row[name] for name in ("datetime", "type", "symbol", "shares", "amount"))
                seen[content] += 1
                key = f"{content}|{seen[content]}"
            leg = (coin, abs(shares))
            found.events.append(
                _event(
                    "buy" if buys else "sell",
                    (key,),
                    number,
                    when,
                    _TR_WALLET,
                    out=None if buys else leg,
                    into=leg if buys else None,
                    value=abs(amount),
                    fee=-fee,
                )
            )
        except _Bad as bad:
            found.reject(number, str(bad), f"{row['type']} {row['symbol']} {row['date']}")
    return found


# -- Kraken ----------------------------------------------------------------------------------------------

_KRAKEN_WALLET = "Kraken"
# Codes of the ledger that differ from the usual ones.
_KRAKEN_COINS = {
    "XXBT": "BTC",
    "XBT": "BTC",
    "XETH": "ETH",
    "ETH2": "ETH",
    "XLTC": "LTC",
    "XXRP": "XRP",
    "XXLM": "XLM",
    "XXMR": "XMR",
    "XZEC": "ZEC",
    "XETC": "ETC",
    "XREP": "REP",
    "XMLN": "MLN",
    "XXDG": "DOGE",
    "XDG": "DOGE",
    "ZEUR": "EUR",
    "ZUSD": "USD",
    "ZGBP": "GBP",
    "ZCAD": "CAD",
    "ZJPY": "JPY",
    "ZAUD": "AUD",
}
# Staked and lent coins are the same coins in another drawer of the account.
_KRAKEN_DRAWER = re.compile(r"(\d\d)?\.[SMBF]$|\.HOLD$")
_KRAKEN_INTERNAL = {
    ("earn", "allocation"),
    ("earn", "deallocation"),
    ("earn", "autoallocate"),
    ("earn", "autoallocation"),
    ("earn", "migration"),
    ("transfer", "spottostaking"),
    ("transfer", "stakingfromspot"),
    ("transfer", "stakingtospot"),
    ("transfer", "spotfromstaking"),
}
_KRAKEN_REWARDS = {("staking", ""), ("staking", "reward"), ("earn", "reward")}
_KRAKEN_REASONS = {
    "margin": "margin",
    "margin trade": "margin",
    "rollover": "margin",
    "settled": "margin",
    "transfer": "airdrop_or_fork",
}


def kraken_coin(code: str) -> str:
    plain = _KRAKEN_DRAWER.sub("", code.strip().upper())
    return _coin(_KRAKEN_COINS.get(plain, plain))


def _kraken_time(row: dict[str, str]) -> str:
    try:
        return datetime.fromisoformat(row["time"]).replace(tzinfo=UTC).isoformat()
    except ValueError:
        raise _Bad("date") from None


def _kraken_trade(numbers: list[int], legs: list[dict[str, str]]) -> dict[str, Any]:
    """Both lines of a trade as one movement. The fee stands in the currency or coin of its line."""
    if len(legs) != 2:
        raise _Bad("pair")
    amounts = [
        (kraken_coin(leg["asset"]), _number(leg["amount"]), _number(leg["fee"] or "0")) for leg in legs
    ]
    amounts.sort(key=lambda each: each[1])
    (given, minus, fee_out), (got, plus, fee_in) = amounts
    if minus >= 0 or plus <= 0 or min(fee_out, fee_in) < 0:
        raise _Bad("pair")
    time, key = _kraken_time(legs[0]), sorted(leg["txid"] for leg in legs)
    arguments = (key, min(numbers), time, _KRAKEN_WALLET)
    if given in FIAT and got in FIAT:
        raise _Bad("money")
    if given in FIAT:
        value, fee = (-minus, fee_out) if given == "EUR" else (None, Decimal(0))
        return _event("buy", *arguments, into=(got, plus - fee_in), value=value, fee=fee)
    if got in FIAT:
        value, fee = (plus, fee_in) if got == "EUR" else (None, Decimal(0))
        return _event("sell", *arguments, out=(given, fee_out - minus), value=value, fee=fee)
    if given == got:
        raise _Bad("same_coin")
    return _event("swap", *arguments, out=(given, fee_out - minus), into=(got, plus - fee_in))


def _balance_gaps(rows: list[tuple[int, dict[str, str]]]) -> bool:
    """Whether a balance does not follow from the one before: rows are missing in the file."""
    by_account: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for _, row in rows:
        by_account[row["asset"], row.get("wallet", "")].append(row)
    for account in by_account.values():
        # Kraken writes the oldest row first or last; within one second the order of the file counts.
        if account[0]["time"] > account[-1]["time"]:
            account.reverse()
        before = Decimal(0)
        for row in account:
            after = _number(row["balance"])
            if before + _number(row["amount"]) - _number(row["fee"] or "0") != after:
                return True
            before = after
    return False


def _read_kraken(rows: list[dict[str, str]]) -> Found:
    found = Found()
    booked: list[tuple[int, dict[str, str]]] = []
    trades: dict[str, list[tuple[int, dict[str, str]]]] = defaultdict(list)
    foreign = False
    for number, row in enumerate(rows, start=2):
        # A deposit or withdrawal is announced without id and balance before it is booked.
        if not row["txid"] and not row["balance"]:
            found.ignored += 1
            continue
        booked.append((number, row))
        kind, subtype = row["type"].lower(), row["subtype"].lower()
        described = f"{row['type']} {row['subtype']} {row['asset']} {row['time'][:10]}"
        try:
            coin = kraken_coin(row["asset"])
            amount, fee = _number(row["amount"]), _number(row["fee"] or "0")
            if coin == "KFEE":
                # Credit for fees at Kraken, no coin.
                found.ignored += 1
            elif kind in ("trade", "spend", "receive"):
                foreign |= coin in FIAT and coin != "EUR"
                trades[row["refid"]].append((number, row))
            elif (kind, subtype) in _KRAKEN_INTERNAL:
                if fee:
                    raise _Bad("internal_fee")
                found.ignored += 1
            elif (kind, subtype) in _KRAKEN_REWARDS:
                if coin in FIAT:
                    raise _Bad("interest")
                found.events.append(
                    _event(
                        "staking",
                        (row["txid"],),
                        number,
                        _kraken_time(row),
                        _KRAKEN_WALLET,
                        into=(coin, amount - fee),
                    )
                )
            elif kind in ("deposit", "withdrawal") and not subtype:
                if coin in FIAT:
                    found.ignored += 1
                    continue
                if (amount > 0) != (kind == "deposit"):
                    raise _Bad("reversed")
                time = _kraken_time(row)
                if kind == "deposit":
                    found.events.append(
                        _event(
                            "transfer_in",
                            (row["txid"],),
                            number,
                            time,
                            _KRAKEN_WALLET,
                            into=(coin, amount - fee),
                        )
                    )
                    continue
                found.events.append(
                    _event("transfer_out", (row["txid"],), number, time, _KRAKEN_WALLET, out=(coin, -amount))
                )
                if fee:
                    # The network is paid in coins: a service for coins (Rn. 60).
                    found.events.append(
                        _event(
                            "coin_fee", (row["txid"], "fee"), number, time, _KRAKEN_WALLET, out=(coin, fee)
                        )
                    )
            elif "futures" in subtype:
                raise _Bad("margin")
            else:
                raise _Bad(_KRAKEN_REASONS.get(kind, "kind"))
        except _Bad as bad:
            found.reject(number, str(bad), described)
    for reference, legs in trades.items():
        numbers = [number for number, _ in legs]
        try:
            if not reference:
                raise _Bad("pair")
            found.events.append(_kraken_trade(numbers, [leg for _, leg in legs]))
        except _Bad as bad:
            for number, leg in legs:
                found.reject(number, str(bad), f"{leg['type']} {leg['asset']} {leg['time'][:10]}")
    try:
        if _balance_gaps(booked):
            found.notes.append("balance_gap")
    except _Bad:
        found.notes.append("balance_gap")
    if foreign:
        found.notes.append("foreign_money")
    found.rejected.sort(key=lambda each: each["row"])
    return found


_KRAKEN_START = ("txid", "refid", "time", "type", "subtype", "aclass")
_KRAKEN_END = ("amount", "fee", "balance")

READERS = (
    Reader(
        "template",
        "",
        (TEMPLATE_HEADER,),
        ";",
        "own",
        "docs/app/e5a-crypto-import.md",
        "2026-12-22",
        _read_template,
    ),
    Reader(
        "trade_republic",
        "Trade Republic",
        (
            (*_TR_COMMON, "value_date", *_TR_PARTY),
            (*_TR_COMMON, *_TR_PARTY, "mcc_code"),
        ),
        ";,",
        "published_test_file",
        "https://github.com/portfolio-performance/portfolio/tree/master/name.abuchen.portfolio.tests/src/name/abuchen/portfolio/datatransfer/traderepublic",
        "2026-12-22",
        _read_trade_republic,
    ),
    Reader(
        "kraken",
        "Kraken",
        (
            (*_KRAKEN_START, "asset", *_KRAKEN_END),
            (*_KRAKEN_START, "asset", "wallet", *_KRAKEN_END),
            (*_KRAKEN_START, "subclass", "asset", "wallet", *_KRAKEN_END),
        ),
        ",",
        "official",
        "https://support.kraken.com/articles/360001169383-how-to-interpret-ledger-history-fields",
        "2026-12-22",
        _read_kraken,
    ),
)

# -- daily prices ----------------------------------------------------------------------------------------

# The files of the Kraken archive have no header; pair and interval stand in the name only.
_PRICE_NAME = re.compile(r"^([A-Z0-9.]{2,15})EUR_1440\.csv$")
_DAY_SECONDS = 86_400


def price_coin(name: str) -> str | None:
    match = _PRICE_NAME.match(name)
    return kraken_coin(match[1]) if match else None


def read_prices(text: str) -> dict[str, str]:
    """Closing price per day (UTC): timestamp, open, high, low, close, volume, trades."""
    prices: dict[str, str] = {}
    for row in csv.reader(io.StringIO(text)):
        if len(row) != 7 or not row[0].isdigit() or int(row[0]) % _DAY_SECONDS:
            raise Refused("unknown_format")
        try:
            low, high, close = (Decimal(row[at]) for at in (3, 2, 4))
        except InvalidOperation:
            raise Refused("unknown_format") from None
        if not (0 < low <= close <= high):
            raise Refused("unknown_format")
        prices[datetime.fromtimestamp(int(row[0]), UTC).date().isoformat()] = _plain(close)
        if len(prices) > MAX_ROWS:
            raise Refused("too_large")
    if not prices:
        raise Refused("empty")
    return prices


# -- detection -------------------------------------------------------------------------------------------


def decode(data: bytes) -> str:
    """Spreadsheets on Windows write the old character set; a file that fits neither is no table."""
    if b"\0" in data:
        raise Refused("unsupported_type")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            return data.decode("cp1252")
        except UnicodeDecodeError:
            raise Refused("unsupported_type") from None


def read_table(text: str) -> tuple[Reader, Found]:
    """The reader whose header fits exactly, and what it found."""
    for reader in READERS:
        for delimiter in reader.delimiters:
            lines = csv.reader(io.StringIO(text), delimiter=delimiter)
            try:
                header = tuple(cell.strip() for cell in next(lines, ()))
                if header not in reader.headers:
                    continue
                rows = []
                for line in lines:
                    if not line:
                        continue
                    if len(line) != len(header):
                        raise Refused("damaged")
                    rows.append({name: cell.strip() for name, cell in zip(header, line, strict=True)})
                    if len(rows) > MAX_ROWS:
                        raise Refused("too_large")
            except csv.Error:
                raise Refused("damaged") from None
            found = reader.read(rows)
            if not found.events and not found.rejected:
                raise Refused("empty")
            return reader, found
    raise Refused("unknown_format")
