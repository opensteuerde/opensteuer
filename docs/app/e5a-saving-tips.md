# E5a: Saving tips

`/fall/:id/sparen` shows what could still lower the taxes of a return and what helps next year. The flow leads
there once before the result; the overview shows one suggestion.

## The list

`catalogue/advice.yaml` (rules) and `catalogue/de/advice.yaml` (texts). An entry points to the longer, sourced
one in `tipps/`. A test keeps three things true: the tip was read against the act (`gegen_gesetz_geprueft`) and
is valid in the year, the entry leads to a tile or question the catalogue has, and the text follows
`plain-language.md` and ADR-0006 (possibility, no order, no promise).

- `now`: leads to a tile nobody has chosen, or, once it is chosen, to a `question` that is still open.
- `later`: before the end of the year or for the next return. No amounts.

Which entries fit is decided in the browser (`web/src/savings/advice.ts`) with the conditions of the questions.
A tip put away stays in `interview.advice_hidden` as `<id>@<person or hh>`.

## What a tip is worth

Only the kernel says it: `POST /assessments/{id}/saving` computes the case with changed answers and stores nothing.

| `effect` | How | Shown |
|---|---|---|
| `work` | the lump sum is filled up, then 1,000 euro more | "32 € zurück von 100 €, aber erst nach weiteren 430 €" |
| `income` | 1,000 euro less income (donations are the probe), times `share`, or the fixed `amount` | per 100 euro, or "mindestens 122 €" |
| `own_share` | as `income`, above the part people bear themselves | as `work` |
| `tax` | 100 euro more of the answer itself | per 100 euro |
| none | the kernel cannot know it | the text `depends` |

Per 100 euro the difference of 1,000 euro is divided by ten, because the tax is cut to whole euros. If a limit
gets in the way of the probe, there is no number. Without a complete result there are no numbers at all.

Joint and separate assessment are compared by computing each person alone. Answers that belong to both and
cannot be split without asking (for example prepayments) give no number but a sentence that says so.

The same answer carries what the suggestions need: `rate` (what 100 euro less income bring), `burden` (costs of
§ 33 EStG, the part people bear themselves, the gap), `special` (donations and the like below the lump sum of
§ 10c EStG), and `capital` (what asking for the comparison of § 32d Abs. 6 EStG brings).

## Suggestions

`web/src/suggest/` decides which tip is likely and says why. Everything can be put away for good; the keys go to
`interview.advice_hidden` as well.

- **A reason from an answer.** `catalogue/suggestions.yaml` and `de/suggestions.yaml`: the tip has to fit first,
  the first reason that holds is shown before its text ("Du hast an 60 Tagen zu Hause gearbeitet."). A tip with a
  reason goes up, unless it brings nothing.
- **A reason from a calculation** (`why` in `rules.ts`): bundling costs of illness, an allowance on the payslip,
  the withholding of the bank compared with the own rate.
- **A limit almost reached** (`near`): at least half of the way to the lump sum of § 9a EStG or to the share of
  § 33 Abs. 3 EStG, and more costs would bring something. It says what is missing, rounded up, and where receipts
  can be found. Smallest gap first.
- **The cheaper tax on interest** (`capital@hh`): one tap sets the claim `capital_tariff_check`.

Shown: on the page with the tips all of them, on the overview one (`best`), beside a step of the questions one
(`atStep`: a tile not chosen yet or a question still open, with a reason from answers given before; at the
questions about illness and work the limit). A suggestion never says that something applies, only what was
answered and what to look at, and the lists of ideas say that only costs paid in the year and not refunded count.

Trips to doctors: H 33.1 bis 33.4 EStH „Fahrtkosten, allgemein“ allow the cost of public transport. The car counts
with more only if there was no reasonable connection, so no amount per kilometre is named.

## Nobody has to file because of a calculation

After the last question `DutyNote` says beside a payment whether the return has to be filed (`duty`, see `e5d-filing.md`):
no, yes with the sections, or that the answers do not tell. On the overview the card with the result says it, once.

## Earlier years

`GET /earlier-years[?assessment=]` (`filing_years.py`) takes the days from `regeln/<year>/filing.yaml`: four years
without a duty (§ 169 Abs. 2 Nr. 2 AO with § 46 Abs. 2 Nr. 8 EStG), up to three more with one (§ 170 Abs. 2 Nr. 1
AO), the least late fee per month (§ 152 Abs. 5 AO). What a person says about a year stays in
`interview.filed_years`. `EarlierYears` shows the years still open. An amount is only named for the year that was
calculated, never for another one.

## What is left out on purpose

- Old cases that end by themselves: § 10e, § 7k EStG, Eigenheimzulage.
- Amounts nobody can know from the answers: § 34 Abs. 3, § 35a for shares of an owners' association without the
  statement, § 7g Abs. 1 as a plan for later years.
- Advice that needs a person with a licence: changing the legal form, moving assets within the family, electing
  the matrimonial property regime.
- Flat amounts of regional tax offices without a federal source (account fees, cleaning of work clothes).
- The lump sum for pensioners (102 euro): costs above it are rare, the tip stays without a limit.

## After a tip

The page remembers the balance before a tip in the session storage. When the tip is answered and the case is
complete again, the flow comes back and says once what the result gained. No motion with `prefers-reduced-motion`.
