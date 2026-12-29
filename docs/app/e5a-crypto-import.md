# E5a: crypto from files

Somebody who traded coins has hundreds of lines and one question: does it cost tax? The person loads the files of the exchanges, answers
what they leave open, sees the result per coin with a reason and takes it over. Opened from "Was hast du privat verkauft?".
The tax rules are in `docs/engine/e5a-crypto.md`.

## Pages

`/fall/:id/krypto/:person`, `?schritt=` names the page. The server holds the state, a page without content gives way to the one before it.

1. **Files:** drop or choose, where to get the file per service, our own table as template, files with what was read, start answers anew.
2. **Questions,** one kind per page and only if the result depends on it: rows not read, airdrops, coins that left, coins that arrived,
   missing purchases, which coins moved, missing euro values.
3. **Result:** one sentence for the year, then per coin bought, sold and gain; every sale names its reason. If the two permitted
   methods differ, both results are shown. "Übernehmen" writes into the existing questions.
4. **Coins still held:** the day from which selling is free, those to wait for first.

## Readers

`crypto_readers.py` lists every reader with header, evidence, source and date of the check. A file is recognised by its exact header, never
by name; one column more or less is an unknown format. Known rows become movements, unknown rows about crypto are listed with a reason
and block the result until the person has decided. Rows about shares or cash are only counted. Names, account numbers and notes are dropped.

| Reader | Evidence | Notes |
|---|---|---|
| Own table | our own (below) | decimal comma; a dot is refused, as it could mean two things |
| Trade Republic | **checked against published test files only** (Portfolio Performance), no official description found | `BUY` and `SELL` of asset class `CRYPTO`. Midnight UTC means that the time is unknown. The way to the file in the app is second-hand |
| Kraken ledger | official: [ledger fields](https://support.kraken.com/articles/360001169383-how-to-interpret-ledger-history-fields) | three header variants; the fee is taken in the coin of its line; the running balance is checked, a jump means missing rows |

Left out: **Bitpanda**, whose header is only known from other tools. Coinbase, Binance and the others: no documented columns. All of them
work through the own table.

Own table, separated by semicolons: `Datum;Uhrzeit;Vorgang;Wallet;Coin;Menge;Coin erhalten;Menge erhalten;Wert in Euro;Gebühr in Euro;Gebühr-Coin;Gebühr-Menge;Notiz`.
`Vorgang` is one of Kauf, Verkauf, Tausch, Bezahlt, Verschenkt, Staking, Lending, Airdrop, Ausgang, Eingang. Date `TT.MM.JJJJ`, time optional and
German. A fee in coins needs its euro value unless it is paid in the coin of the movement. Equal lines are separate movements.

## Safety and storage

- `crypto_worker.py` reads the file in a child process with limits on memory and time; 10 MB, 50,000 rows.
- The file itself is not stored, only its movements, name and SHA-256 (table `crypto_book`, one JSON text per person). The page asks the
  person to keep the file, as the tax office may want it (Rn. 101).
- Every movement has a fingerprint: transaction id, or the content of the row. The same movement in two files counts once; removing a file
  removes what only it contained. Equal trades in files of different kinds (own table and export) are **not** recognised as the same.
- Coins that left one wallet and arrived in another within 72 hours with the same coin and quantity are a move.
- Another year (`POST …/years`) copies the movements; the methods in use stay with their coins. The case file carries the books.

## Values

Typed by the person, else from the file, else the closing price of the day (UTC) from files of the Kraken archive ("OHLCVT", daily) that the
person loads (`XBTEUR_1440.csv`). For a swap the coins received count first. Nothing is fetched from the network and no price is shipped.

## Take-over

`POST …/take` computes everything again. A question may hold more than coins: if a value stands there that did not come from here, the person
says how much of it is something else. The crypto part is remembered, so taking over again never counts twice. A loss is shown with the note
that the engine cannot carry it to other years yet.

## API

`/assessments/{id}/crypto/{person}`: `GET`, `POST /files?name=`, `DELETE /files/{file}`, `POST /answers`, `POST /take`; `GET /crypto/template.csv`.
Every answer is the whole view. Codes: `unknown_format`, `unsupported_type`, `damaged`, `empty`, `too_large`, `too_slow`, `known_file`,
`questions_open`, `others_needed`.
