# E5a: Saving tips

`/fall/:id/sparen` shows what could still lower the taxes of a return and what helps next year. The flow leads
there once before the result; the overview shows the first three.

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

## After a tip

The page remembers the balance before a tip in the session storage. When the tip is answered and the case is
complete again, the flow comes back and says once what the result gained. No motion with `prefers-reduced-motion`.
