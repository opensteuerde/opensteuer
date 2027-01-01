# E3i – tax years in the app

The app covers 2023 to 2026. A year needs a full set of rule files and a small file of differences for the questions.

## 1. Catalogue: one base, differences per year

`pakete/app/src/opensteuer_app/catalogue/base.yaml` (structure) and `catalogue/de/base.yaml` (German texts) describe the
latest law. `<year>.yaml` beside each holds only what is different in that year; a year with both files is offered by the
app. A file without differences is `{}`. The operations work on the items of a section (`entries` by `key`, `topics` and
`screens` by `id`, texts by their key):

```yaml
entries:
  remove: ["src.{source}.dhh_service_housing"]
  change:
    "tp.{taxpayer}.example": {max: "12"}   # replaces the named fields only
  add:
    - {key: "tp.{taxpayer}.new", type: amount, section: work, entity: taxpayer, required: false}
```

The loader rejects a difference that hits nothing: an unknown section, operation or item, a change to the value the item
has already, an added item that exists. A new year therefore cannot carry stale differences silently.

Placeholders, filled when a year is loaded: `{year}`, `{previous_year}` and `{param:file.name}` or
`{param:file.name.key}` for a value of `regeln/<year>/`. An amount that is a rule never stands in a text as a number; only
wording that changes with the law belongs into a difference.

Birth dates in the conditions of the questions about adult children (`training_all_year`, `training_from`,
`first_training_done`, `job_seeking_from`) belong to one year: move them with every new base year and add the old ones as a
difference. `test_adult_child_questions_follow_the_year` fails otherwise.

Differences of 2025: no Aktivrente (§ 3 Nr. 21 EStG, from 2026), no exception for service housing abroad (the monthly cap
itself starts in 2026), union fees inside the lump sum, two commuting tiers (0.30, from km 21 0.38), § 32c refused,
contributions to private health insurance in Nr. 28 of the wage certificate. The completeness test accepts a missing entry
only while the parameter that switches the rule is 0 in that year.

Differences of 2024: those of 2025 except the smoothing of § 32c (no assessment year of the smoothing), childcare at two
thirds, every photovoltaic system under the limits before 2025, no 75 percent for electric cars, Nr. 9 to 13 of the wage
certificate beside the gross wage, the line numbers of the previous Anlage SZ. The rules: `docs/engine/e3i-years.md`.

Differences of 2023: those of 2024, and no questions about the advance lump sum of funds (negative base rate of 2022), one
question about the energy lump sum of pensioners if it was paid in 2023, investment deductions of 2017 to 2022.

The `form` texts of `de/base.yaml` carry the line numbers of the forms of 2025. In every other year the loader drops the
numbers (`_FORM_LINES_YEAR` in `catalogue.py`); the exact lines stand in the register of the year.

## 2. Wage certificate

Numbers and names follow the official templates, compared field by field:

| Year | Letter | Difference |
|---|---|---|
| 2023 | [BMF 08.09.2022](https://www.steuerschroeder.de/blog/wp-content/uploads/2022/09/2022-09-08-muster-ausdruck-elektronische-LSt-bescheinigung-2023.pdf) (copy by a tax adviser) | as 2024, and Nr. 33 child benefit paid out by the employer |
| 2024 | [BMF 08.09.2023](https://www.steuerschroeder.de/blog/wp-content/uploads/2023/09/2023-09-08-muster-ausdruck-elektronische-LSt-bescheinigung-2024.pdf) (copy by a tax adviser) | Nr. 3 without Nr. 9 and 10; Nr. 10 taxed at the reduced rate; Nr. 11 to 14 taxes on Nr. 9 and 10; Nr. 15 is short-time pay; Nr. 19 severance not taxed at the reduced rate, contained in Nr. 3; Nr. 28 as in 2025 |
| 2025 | [BMF 20.02.2025](https://www.bundesfinanzministerium.de/Content/DE/Downloads/BMF_Schreiben/Steuerarten/Lohnsteuer/2025-02-20-geaen-ausdruck-elektron-LSt-besch-2025.html), BStBl I 2025 S. 650 | Nr. 28: private health and care insurance or minimum allowance |
| 2026 | [BMF 29.08.2025](https://www.bundesfinanzministerium.de/Content/DE/Downloads/BMF_Schreiben/Steuerarten/Lohnsteuer/2025-08-29-ausdruck-elektr-lstbesch-2026.html), BStBl I 2025 S. 1703 | Nr. 28 not used |

All other fields the app asks for have the same number and name. From 2025 on Nr. 10 is severance and wages
for several years, contained in Nr. 3.

## 3. Choosing the year

`GET /api/catalogue` returns `{years, usual, deadlines}`. `usual` is the year that ended last: 2026 since 1 January 2027. The
start page preselects it and says in one line until when the chosen year can be filed (`overview.filing_state`); for a year
that is not over it says that filing is possible only afterwards. Ends on a weekend or on 1 January move to the next working
day (§ 108 Abs. 3 AO):

| Year | Has to file (§ 149 Abs. 2 AO) | With an adviser (§ 149 Abs. 3 AO) | Voluntary (§ 169 AO) |
|---|---|---|---|
| 2023 | 2 September 2024 | 2 June 2025 | 31 December 2027 |
| 2024 | 31 July 2025 | 30 April 2026 | 2 January 2029 |
| 2025 | 31 July 2026 | 1 March 2027 | 31 December 2029 |
| 2026 | 2 August 2027 | 29 February 2028 | 31 December 2030 |

The page of people and years offers the missing ones with their last days to file (`e4p-persons-and-years.md`).

## 4. Taking over data from another year

See `e4p-persons-and-years.md`.

## 5. Adding a year

1. `regeln/<year>/`: every file of the neighbouring year, each value read in the law as it applied, with citation and source.
2. Newer year: change `base.yaml` to the new law and move the old wording into the differences of the years before.
   Older year: only its difference files.
   `catalogue/forms/<year>.yaml`: the line numbers read in the forms of the year; without the file the page says that the
   forms are missing.
3. The wage certificate template of the year (BMF letter) and the deadlines (§ 149 AO and transitional rules).
4. `catalogue/lasting.yaml`: every new question about something that lasts.
5. Hand-computed cases (`pakete/steuerkern/tests/test_cases_<year>.py`) and a browser walk.

A year without a full set of rules is not offered.
