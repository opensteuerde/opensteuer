# E5d: the way to the tax office

From the finished calculation to the notice, page `/fall/:id/abgeben` (`web/src/filing/`), API `filing.py`,
`submission.py`, `guide_pdf.py`. Nothing is sent from here; the user files in Mein ELSTER or on paper.

## Screens

| `?schritt=` | Screen |
|---|---|
| none | Choice between Mein ELSTER and paper, or, after sending, what was sent and what comes next |
| `pruefen` | The second look: what it is about, one value at a time (`&zahl=<key>`), or the list of what was compared |
| `konto`, `formular`, `werte`, `senden` | Mein ELSTER: account, which form and annexes, one form at a time with copy and tick, check and send |
| `ausfuellen`, `belege`, `post` | Paper: forms of the year, signature and enclosures, tax office and post |
| `bescheid`, `vergleich` | Figures of the notice, comparison |
| `weg` | The choice again after answers were changed |

Without a complete result, or before the official forms of a year exist, the page says so and stops there.
The way is resumed where something is open: the choice offers Mein ELSTER with the lines already ticked. On wide screens
the forms of the case stand beside the page.

## Who has to file

One answer for every screen, the PDF and the assistants: `filing_duty.duty(engine)`, in the API as `duty` of the overview and
of `GET /assessments/{id}/filing`. The law is the node `filing_duty` of the core (§ 25 Abs. 3 EStG, § 56 EStDV, § 46 Abs. 2
EStG), read at gesetze-im-internet.de on 01.01.2027.

| `state` | Meaning | Shown |
|---|---|---|
| `must` | `reasons` has the sections | The day of § 149 Abs. 2 AO and why |
| `need_not` | The only state that may be told as "you need not file" | The end of the four years |
| `unknown` | `missing`: answers still needed; `doubt`: `abroad`, `separate`, `no_wage_tax`, `refused` | "If you have to file", with the earlier day |

- Without taxed wages: total income above the basic allowance, for spouses assessed jointly above twice the allowance.
- A loss under § 10d EStG carried into the year obliges everybody.
- Left open on purpose: wages without any wage tax above the allowance (BFH 07.03.2023, VI B 4/22: § 46 needs tax that was
  withheld), spouses without taxed wages who file separately (§ 56 names neither case), no home in Germany.
- Not asked, so not known: a request by the tax office, the split of the training allowance of a child (§ 46 Abs. 2 Nr. 4a
  Buchst. d) and a bonus paid by a third party (Nr. 5, § 39c Abs. 3).

## The second look

No calculation notices a number that was typed or read wrong. So before the choice, `review.py` names a few values and the
page shows them one at a time: the value, the line on the paper, where it came from, the other year if there is one.

- **Which ones:** unusual values first (at most 12 in all), then estimates, the values that decide most (wage, tax, pension,
  profit, rent), values of the assistant from 100 € and any value from 1,000 €, at most 8. The rest that is estimated or from
  the assistant is counted and linked. Only answers the calculation has read are considered.
- **Unusual:** wage and wage tax do not fit, surcharge or church tax above the tax withheld, contributions far from the
  wage, more days than working days, a one-way distance above 100 km, about ten times or a tenth of the other year, far off
  the other year, the same wage at two employers. The limits choose a question and never change an amount.
- **Confirmed:** `interview.checked` maps the key to the value that was compared. It counts only while the value is the
  same, so a later change asks for that value alone. It travels with the case file; older cases simply have none.
- **Estimates** are left as estimates, never called right. **Sums** of several entries are changed where the entries are.
- **Skipped:** `interview.check_skipped`. The choice and the last page keep naming what was not compared.
- `interview.read` holds what was read from a wage tax certificate. Bank, crypto and trips are known from their own books.

## Who has to file online

Node `electronic_filing`: always with a cash accounting (§ 60 Abs. 4 EStDV) or average rates of a farm (§ 13a Abs. 3
Satz 4 EStG); otherwise with income from farms, business or self-employment, unless one of the cases of § 46 Abs. 2 Nr. 2
to 8 EStG applies (§ 25 Abs. 4 EStG). Then paper is not offered; the waiver for hardship is explained in one sentence.

## Documents

`regeln/<year>/documents.yaml` says what goes with the return and what is kept ready: the condition is a form of the case or
fields with a value in it, each rule with citation and source. German names are in `filing_guide/de.yaml`. Rules that
rest on the official instructions are `checked: true` for 2025 only; the instructions for 2023 and 2024 were not read.

## PDF

`GET /assessments/{id}/filing.pdf?route=online|paper`. Set with Typst (Apache-2.0, a wheel without other programs), tagged
as PDF/UA-1, font embedded. The template gets the values as data, never as markup. The lines come from `build_forms`
unchanged; `test_filing.py` reads the text of the pages and fails on any number the forms API does not give.
Short forms stay on one page, and a form that goes on repeats its name. Lines marked "Nur vergleichen" are explained
once; what the app never asks for (name, tax number, IBAN) is named at the main form.
It is no copy of the official form and has no barcode or form keys.

## After sending

- `PUT …/submission` stores day, way, the main figures and the lines of the calculation. The answers are locked then (409)
  until `POST …/submission/reopen`. The stored result stays the one that was sent; sending again replaces it.
- `PUT …/notice` stores the figures of the notice. The comparison is mechanical (ADR-0006): differences from one euro
  on, the paragraph of each figure, no opinion and no reason for an objection.
- Last day for an objection: date of the notice plus four days, moved to a working day, plus one month, moved again
  (§ 122 Abs. 2 Nr. 1, § 122a Abs. 4, § 355 Abs. 1, § 108 Abs. 3 AO). Only nationwide holidays count, so the day may be
  early, never late. No day is given for notices before 2025. The four days of a receipt that is later are named, not asked.
- Both are part of the case file (`labels.submission`).

## Checked at the source on 22.12.2026

- Mein ELSTER: names of the form list, account with identity card or letter (elster.de help). Buttons for checking and
  sending are behind the login and therefore described, not quoted.
- Waiting time: "two weeks to five months" is what the tax offices of North Rhine-Westphalia state
  (<https://www.finanzamt.nrw.de/faq>).
- That the shift of § 108 Abs. 3 AO also applies to the four days rests on secondary sources; the AEAO was not read.

## Left out

Sending straight from here, the return for a deceased person, holidays of single states, church tax notices of their own
in Bavaria as a second notice, reading the notice from a file.
