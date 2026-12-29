# E6a: "Einfach erklärt", the page "Begriffe" and the disclaimer

## What it is

About 65 tax words and result lines, each with at most three short parts: what it is, an example with numbers, what it
means for the user. Nothing of it shows by default except one quiet control.

| Where | Control |
|---|---|
| Line of the calculation (dashboard, `/warum/:node`) | "Einfach erklärt" below the text |
| Question | inside the help that "?" opens |
| Tax word in one of these texts or in an explanation | dotted underline, once per text |
| Page `/begriffe` (footer, assistant), `?wort=<id>` | list, search, three pictures to play with |

The sheet (`web/src/explain/Explainer.tsx`) is one native `<dialog>` for the whole app: from below on a phone, from the
right from 768 px on. Esc closes it, the focus returns, a word inside an explanation opens the next one with a way back.
Without explanations (landing page, server not reachable) all texts stay plain.

## Content

`pakete/app/src/opensteuer_app/catalogue/de/explanations.yaml`, part of the rule package. Fields of a term: `term`, `plain`
(second line of the list), `what`, `example`, `you`, `law`, and optionally `also` (other words it is found by), `words`
(underlined in texts; default the term, `[]` for never), `nodes` (lines), `asks` (question patterns, screens or topics),
`figure`.

Amounts of the law are never typed in. `explanations.py` fills the placeholders for a year and fails loudly on an unknown
name, a negative sum, a fraction of a cent or a rule value that is not checked against the law:

| Placeholder | Meaning |
|---|---|
| `{param:file.name}` | rule value with its unit |
| `{param:file.name.row\|€}`, `\|%` | row of a table; the unit has to be said |
| `{param:tariff.basic}` | also `soli_limit`, `soli_limit_joint`, `soli_rate` |
| `{= 200 * 15 * file.name}` | sum of whole numbers, rule values, `tax(income)`, `split(income)`, `case.<name>.<node>` |
| `{year}`, `{deadline}`, `{voluntary_deadline}` | year and last days to file |

`cases` are invented employees; the engine calculates their lines. Church tax rates and the cap for pension contributions
of 2026 are not checked yet, so no text names them.

`GET /explanations/{year}` returns terms and pictures. The assistant searches the same entries (kind `term`).

## Pictures

| `figure` | Shows | From |
|---|---|---|
| `steps` | wage, deductions, taxable income, tax for three wages | engine |
| `hundred` | how much of 100 € comes back, by income | tariff; a tenth of the saving of 1,000 €, so "etwa" |
| `flat` | expenses for work against the flat amount | rule value |

## Disclaimer

One text in `disclaimer.yaml`, `GET /disclaimer`. Shown at the result, at the hand-in, on the form page, on the cover of the PDF
and as `disclaimer` in saved files. `POST /disclaimer` with the version that was read confirms it once per installation,
stored in `<database>.disclaimer.json`. `DisclaimerGate` asks before the first page with own data; `/` and `/info` stay
open. Not reviewed by a lawyer.
