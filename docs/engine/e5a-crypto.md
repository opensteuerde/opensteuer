# E5a: private sales of crypto assets, computed from single movements

`steuerkern/crypto.py` turns purchases, sales, swaps and rewards into the three sums the tax return already asks for
(`private_sales_gains`, `private_sales_losses`, `crypto_services_income`, see `e1b-business-and-calibration.md`, part B, and
`e3p-pensions-other.md`). The exemption limits are applied there, to everything of the year together. Import and pages:
`docs/app/e5a-crypto-import.md`.

Source: BMF 06.03.2025, IV C 1 - S 2256/00042/064/043 ("the letter", open cases of all years by Rn. 106), and §§ 22, 23 EStG,
both read on 22.12.2026.

## Rules

| Rule | Where |
|---|---|
| A sale within one year of the purchase is taxable; the period is `crypto.private_sale_period` in `regeln/<year>/crypto.yaml` | § 23 Abs. 1 Satz 1 Nr. 2 EStG, Rn. 53 |
| The day of the purchase does not count, the period ends with the day of the same number. Bought on 15.03.2024: free from 16.03.2025. Bought on 29.02.2024: free from 01.03.2025 | §§ 187 Abs. 1, 188 Abs. 2, 3 BGB, § 108 Abs. 1 AO |
| No ten years after staking or lending | Rn. 63 |
| A swap is a sale and a new purchase, the period starts again; a gift is no sale | Rn. 54, 55 |
| Every wallet and every coin stands for itself | Rn. 62 |
| Period: the coins bought first are sold first | Rn. 61 |
| Value: average of the position, or that of the coins bought first. One method per position until everything is sold | Rn. 61, 62 |
| Proceeds of a swap: market price of the coins received, else of the coins given. Goods and services: agreed price, else market price | Rn. 58, 60 |
| Purchase fees are cost, fees of a sale or swap are expenses; both count only for the taxable part of the coins | Rn. 57, 59 |
| Staking, lending: income at the market price of the day received, and a purchase at that value | Rn. 47, 48, 48a, 65 |
| Airdrop with something done for it: like a reward. Without: like a gift, the purchase of the giver counts | Rn. 70 to 75 |
| The closing price of a day is good enough if source and time stay the same | Rn. 91 |

`run_ledger` goes through all movements since the first purchase and returns sales and rewards of the year, coins still held with the
day they become free, and `OpenPoint`s. Quantities are exact to 60 digits, each sale is rounded to the cent.

## Nothing is assumed

Missing knowledge matters only if a sale within the year and within the period (or a reward of the year) depends on it. Then the sale has
no gain and the nodes refuse with `crypto_incomplete`:

- `purchase`: more coins left a wallet than ever came in. The gap never costs 0. Every later sale from that wallet stays open too.
- `origin`: coins came in without a known purchase. Not asked if everything in the wallet has been there for more than a year.
- `value`: the euro value of an event is missing.
- `purpose`: coins went out, and nobody has said why.
- `move_order`: a part of the coins moved to another own wallet. Which ones is not regulated; the person says so once.

Coins from another own wallet keep purchase day and cost. After the last coin of a position is sold (not moved or given away), a new
position may use another method. `Ledger.methods` names the method of every position by the event that opened it.

## Not covered

Coins from a hard fork (Rn. 67, 68: cost has to be split), margin and futures, NFTs and other tokens the letter treats apart,
crypto held as business property, naming single coins instead of first in, first out (Rn. 61 allows it with proof), gains on foreign
money used for a purchase or received for a sale, losses carried back (`loss_without_waiver`).
