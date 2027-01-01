# E2c – official form lines

The page `/fall/:id/formular` shows per official form of 2023 to 2025: line, Kennzahl, field name in our own words and the value
for Mein ELSTER, in the order of the form. opensteuer does not transmit anything, and the page says so.

| Part | File |
|---|---|
| Register: form, line, Kennzahl, key or node | `pakete/app/src/opensteuer_app/catalogue/forms/<year>.yaml` |
| Loader and evaluation | `pakete/app/src/opensteuer_app/forms.py` |
| Conversions with money or several answers | `pakete/steuerkern/src/steuerkern/form_lines.py` (own registry `FORM_LINES`) |
| Endpoint, read only | `GET /assessments/{id}/forms` |
| Page | `web/src/forms/`, `web/src/pages/FormPage.tsx` |

## 1. Sources

All read on 22.12.2026. formulare-bfinv.de only answers with a search mask, so the forms were read in copies of the
official print versions. Every page of a copy carries the official imprint (for example `2025AnlN031NET`); the register
names it per form.

| Forms | Source |
|---|---|
| All annexes except the ones below | Official print forms 2025, [collected file](https://www.buhl.de/steuer/wp-content/uploads/sites/31/2026/06/alle-formulare-2025.pdf) (108 pages, copy by a software publisher) |
| EÜR, AVEÜR, SZ | [BMF letter of 29.08.2025](https://www.bundesfinanzministerium.de/Content/DE/Downloads/BMF_Schreiben/Steuerarten/Einkommensteuer/2025-08-29-anlage-EUER-2025.pdf?__blob=publicationFile&v=3) |
| Anlage 13a | [BMF letter of 18.09.2025](https://www.steuerschroeder.de/blog/wp-content/uploads/2025/09/2025-09-18-standardisierte-gewinnermittlung.pdf), GZ IV D 4 - S 2149/00010/012/054 (copy by a tax adviser) |

Forms of 2024: the official print forms one by one ([copies by a software
publisher](https://www.smartsteuer.de/online/steuerformulare-2023-2022-2021-2020/), with the imprint, for example
`2024AnlN031`) and the [BMF letter on the Anlage EÜR 2024](https://www.ihk-muenchen.de/ihk/documents/Recht-Steuern/Steuerrecht/BMF-Schreiben-2024.pdf).
Their lines were matched with those of 2025 by text and Kennzahl; every line that did not match was read by hand. Anlage 13a
of 2024 was not obtained: its answers are listed without a line. Anlage AV of 2024 asks for the number of children (lines 16 to 20), which 2025 moved to Anlage Kind.

Forms of 2023: from the same publisher, and the [BMF letter on the Anlage EÜR 2023](https://www.ihk-muenchen.de/ihk/documents/Recht-Steuern/Steuerrecht/BMF-Schreiben-2023.pdf).
They were matched with the lines of 2024 in the same way. Anlage 13a of 2023 was not obtained either. Anlage G has one line
for the taxable gains from shares and one for the losses; the details go into a statement of one's own. Anlage EÜR has one
line for the study and the daily lump sum at home. Lines 9 to 13 of Anlage KAP-INV are empty.

Anlage N-Gre and ESt 1 C of 2023 and 2024 come from the form server of the tax administration (formulare-bfinv.de). Anlage
N-Gre exists only in Baden-Württemberg; elsewhere the wages go into line 29 of Anlage N.

Anlage N was compared line by line with a second copy from another publisher: the numbers are the same. The commuting
routes are lines 27 to 50; the other numbers that secondary sources name (see `docs/ABDECKUNG.md`) are wrong.

The numbers are those of the print forms. They were not compared with the screens of Mein ELSTER, which need a login.

Not obtained: Anlage 34a and Anlage 32c for 2025.

**2026, looked up on 01.01.2027.** Published is only the Anlage EÜR with AVEÜR and SZ
([BMF 01.09.2026](https://www.bundesfinanzministerium.de/Content/DE/Downloads/BMF_Schreiben/Steuerarten/Einkommensteuer/2026-09-01-anlage-EUER-2026.pdf?__blob=publicationFile&v=4)).
Its lines are in `catalogue/forms/2026.yaml`: a new line 27 for farms, goods moved to line 29, every later line of the EÜR
one further down; AVEÜR and SZ keep their numbers, the pools move on by one year. The BMF gave the patterns of all other forms
to the states and software makers on 13.08.2026, but formulare-bfinv.de does not offer them yet (`034037_26` and its
neighbours answer that the page is not available; `_25` works). So `complete: false`: `GET /forms` says `available: false`,
the page shows the published forms with lines and groups all other answers by annex without numbers, never with those of 2025.

The official [ELSTER guide for 2026](https://www.elster.de/elsterweb/helpGlobal?themaGlobal=help_est_ufa_10_2026) names many
lines and shows that they moved: in the Anlage N the work expenses start in line 31, the home office days stand in 63 and 64
(2025: 58 and 59), other costs in 69 (64); the annexes R, R-AUS and R-AV/bAV got lines for union fees (27, 37, 34). It names
no Kennzahlen and not every line, so it is no source for the register.

## 2. Register

52 forms or parts of forms. 731 entries have a line number read in the form, 5 have none (section 4). The loader fails for

- a key that the catalogue does not know, or a node or source that does not exist,
- a line and Kennzahl used twice in one form,
- a catalogue entry that is neither mapped nor listed under `not_entered` with a reason.

A new question therefore needs a line or a reason before the tests pass. For a new year, copy the file, read every line
in the new forms, and set `read` and `url` of the sources. Never carry a number over unread.

## 3. Rules for the values

| Rule | Where |
|---|---|
| Whole euros, rounded in the favour of the person: income down, costs and taxes paid up (guide to ESt 1 A 2025). Cents only where the form has a cent field | `round: down`, `up`, `cents` |
| Sums over several employers, pensions or entries; two pensions stand side by side, a third one opens a second annex | `slots`, `overflow` |
| A person has column A or B in a joint form, or an annex of their own | `kz: "300/400"`, `per` |
| An annex of a kind of income is also shown without such a source if one of these amounts is above zero (Anlage N for side-job pay) | `also_with` |
| Codes and inverse questions, for example 2 = no | `codes`, nodes |
| Amounts the engine computes (allowable share, depreciation, sums of the EÜR) come from its nodes | `node`, `pick` |
| Data sent by employers, insurers or pension funds are marked "Nur vergleichen", explained once per form | `edata` |
| The form asks for more detail than opensteuer: the value is shown, the note says where the rest is found | `as: info`, `note` |
| The amount exists, but its split between two lines is not known: no value, a note instead | `as: unknown` or node value `None` |

If a value is missing or refused, only the lines that depend on it show the question or the reason; all others keep their
value. Forms without a value are hidden.

Ticks are stored in the interview state as `form_done` (line id to value). A tick counts only as long as the value is the
same; after a change the page asks to enter the line again.

## 4. Entries without a line number

| Form | Entry | Reason |
|---|---|---|
| Anlage N | Fourth and further routes to work | The form has room for three |
| Anlage KAP | Costs of the participation (§ 32d Abs. 2 Nr. 3) | No line of its own found |
| Anlage S | Costs of volunteer work | No line of its own |
| Anlage L | Third financial year | The form has two |
| Anlage 32c | All | Form not obtained; opensteuer refuses the case |

## 5. What the forms ask and opensteuer neither asks nor refuses

Found while comparing, not built. Names, addresses, tax numbers, bank details, signatures and descriptions of an amount
are left out; the person types them in.

### Amounts that change the tax

| Form | Line | Question |
|---|---|---|
| Vorsorgeaufwand | 10 | Employer share of a flat-taxed mini-job: on application only, never lowers the tax, so opensteuer explains it instead of asking (docs/engine/e3m-insurance.md, 3) |
| R, R-AUS | 27, 28, 29; 37 | Residence in Belgium, tax deferral schemes (§ 15b) in pensions |

### Details without an amount of their own

| Form | Line | Question |
|---|---|---|
| ESt 1 A | 12, 24 | Change of religion in the year (asked through the months of church tax) |
| ESt 1 A | 18, 19 | Dates of marriage and separation, community of property |
| ESt 1 A | 37 | Extra explanations, different legal opinion |
| Kind | 13 to 15 | Why the other parent has no allowance |
| Kind | 24, 25 | Mini-job and work up to 20 hours a week with their hours (opensteuer asks for work above 20 hours) |
| Energetische Maßnahmen | 11 to 20 | The costs per kind of measure (opensteuer asks the sum) |
| N | 14, 26 | First and last month of the service pension, border commuters outside Baden-Württemberg and Bavaria (shown under Anlage N-Gre) |
| N-Gre | 5, 7 to 22, 24 | Occupation, tax-free and added parts of the wages one by one, reduced-rate wages (opensteuer asks the taxable wage) |
| ESt 1 C | 25 to 36, 39, 40, 42, 47, 48, 70 to 81 | Special pay, capital income, tax withheld under § 50a, questions of § 2 AStG (refused or not asked) |
| V-FeWo | 10 to 13 | Usual letting days, agent, own flat nearby |
| L | 59 to 70, 78 to 110 | Areas and animals one by one (opensteuer asks the sum) |
| L | 71 to 77 | Sale and withdrawal of land and rights: the form does not want them if they follow from the profit determination |
| G | 80, 81, 97, 98 | Buyer with ties to the seller, closure over two years, shares received free, seat of the company |
| G, S, L | 11 to 45, 10 to 29, 11 to 35 | Name, tax office and tax number of the partnership or company |
| AV | 6 to 13, 15 to 31 | Other income of the previous year, contract numbers, waiver of the deduction |
| WA-ESt | 25 to 27 | Reportable cross-border arrangements |
| KAP | 5, 6, 9, 11, 14, 15 | Check of the withholding, church tax not withheld, parts of the income in line 7 |

Refused with a reason already: shares or funds one by one (KAP-INV 14 to 29), retained profits (Anlage 34a), the interest
barrier, foreign companies and family foundations, reserves for sales (§§ 6b, 6c), tax deferral schemes in letting, letting of things and rights, Riester lump sums
and arrears of pensions; the special cases of a separate notice (§§ 3a, 5a,
15 Abs. 4, 15b, 34a, 50d Abs. 10), exit tax, flat taxation and open losses abroad (docs/engine/e3q-participations.md).
