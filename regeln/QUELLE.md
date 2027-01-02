# Regelwerk: Aufbau und Fundstellen

Lizenz: CC0-1.0 (Zahlen aus Gesetzen). Aufbau: `regeln/<jahr>/`.

- `<jahr>/`: Werte eines Jahres. Ein Jahr ohne Verzeichnis gilt als nicht vorhanden; dafür wird nicht gerechnet
  (Jahressperre, `steuerkern.regeln.RegelJahrFehlt`). Nie gilt still das Vorjahr.
- `<jahr>/tarif-est.yaml`: Einkommensteuertarif § 32a EStG (Zonen mit Grenzen und Formelkoeffizienten, Rundung,
  Splitting-Fundstelle) und Solidaritätszuschlag (Satz, Freigrenze einzeln und zusammen, Milderungssatz).
- `schema/<name>.schema.json`: JSON-Schema je Dateiname; `scripts/pruefe-schemas.py` und der Lader prüfen jede Datei.
- Alle Zahlen sind Zeichenketten mit Dezimalpunkt und werden als `Decimal` geladen, nie als `float`.
- Jeder Block trägt `fundstelle` und `geprueft`. `geprueft: true` heißt: der Wert wurde gegen die Primärquelle
  gelesen. `false` heißt: nur aus Sekundärquelle oder Kenntnis übernommen; die BMF-Fixtures (MIT,
  `THIRD_PARTY.md`) bestätigen die Rechenergebnisse, ersetzen aber nicht die Lektüre der Quelle.

## Stand der Prüfung (16.12.2026)

| Jahr | Tarif § 32a EStG | Soli (Freigrenze, Satz, Milderung) |
|---|---|---|
| 2021 | `false`: Zweites Familienentlastungsgesetz (BGBl. 2020 I S. 2616), gelesen über buzer.de | `false`: Gesetz zur Rückführung des Solidaritätszuschlags 1995 (BGBl. 2019 I S. 2115), nur über Sekundärquellen |
| 2022 | `false`: Steuerentlastungsgesetz 2022 (BGBl. 2022 I S. 749), gelesen über buzer.de | `false`: wie 2021 |
| 2023 | `true`: Inflationsausgleichsgesetz Art. 2 (BGBl. 2022 I S. 2230), Wortlaut im amtlichen EStH 2023 | `true`: Freigrenze und Milderung im [Programmablaufplan des BMF 2023](https://www.bundesfinanzministerium.de/Datenportal/Daten/frei-nutzbare-produkte/Anwendungen/Programmablaufplan-2023/Programmablaufplan-2023-Anlage1.pdf?__blob=publicationFile&v=1) (Stand 19.06.2023) |
| 2024 | `true`: BGBl. 2024 I Nr. 386, Art. 1 (PDF recht.bund.de) | `true`: Vorwerte in BGBl. 2024 I Nr. 449 Art. 3; Satz und Milderung § 4 SolzG (gesetze-im-internet.de) |
| 2025 | `true`: BGBl. 2024 I Nr. 449, Art. 1 Nr. 2 (PDF recht.bund.de) | `true`: BGBl. 2024 I Nr. 449 Art. 3; § 4 SolzG |
| 2026 | `true`: BGBl. 2024 I Nr. 449, Art. 2 Nr. 2 und gesetze-im-internet.de/estg/__32a.html | `true`: BGBl. 2024 I Nr. 449 Art. 4 und gesetze-im-internet.de/solzg_1995/__3.html, `__4.html` |

**Tarif und Soli 2021 und 2022 sind gegen das BMF-Orakel (Fixtures) bestätigt, der Amtstext ist noch nicht gelesen.**
Die Bundesgesetzblätter vor 2023 sind auf recht.bund.de nicht abrufbar (die Seite führt nur Nummern ab 2023), und
bgbl.de liefert ohne JavaScript keinen Text; auch BGBl. 2022 I Nr. 49 (Inflationsausgleichsgesetz) fand sich dort
nicht. Deshalb bleiben diese Werte auf `false`, bis der amtliche Wortlaut gelesen ist.

## Rechenregeln, die der Kern aus den Quellen umsetzt

- zvE und Steuerbetrag werden auf volle Euro abgerundet (§ 32a Abs. 1 Satz 1 und 6 EStG).
- Splitting: Zweifaches der Steuer auf die Hälfte des gemeinsamen zvE (§ 32a Abs. 5 und 6 EStG). Abs. 6
  (Witwensplitting, aufgelöste Ehe) ist nur als Tarifart abgedeckt (`splittingtarif`); ob die Voraussetzungen
  vorliegen, prüft später die Engine.
- Soli nur, wenn die Bemessungsgrundlage die Freigrenze übersteigt (§ 3 Abs. 3 Nr. 1 SolzG 1995 für die Fälle des § 32a Abs. 5 und 6 EStG, sonst Nr. 2); 5,5 %, höchstens
  11,9 % des Unterschiedsbetrags zur Freigrenze, Bruchteile eines Cents bleiben außer Ansatz (§ 4 SolzG 1995).

## Parameter files from 2026 (E1a)

Files in `regeln/2026/`, validated by `regeln/schema/parameters.schema.json`. Values were read on
gesetze-im-internet.de (current text, 16 Dec 2026) unless stated. The Steueränderungsgesetz 2025 is already in the
text read (single commuting rate of 0.38 EUR from the first km).

| File | Covers |
|---|---|
| `employment.yaml` | Employee lump sum, commuting allowance, home office, § 46 EStG thresholds, § 70 EStDV hardship relief |
| `provisions.yaml` | § 10 EStG pension contribution cap, 2026 social security ceilings and rates, other-provisions caps |
| `special-expenses.yaml` | § 10c lump sum, childcare, school fees, donations, maintenance |
| `children.yaml` | Child allowance, BEA, child benefit, age limits, single-parent relief |
| `burdens.yaml` | §§ 33, 33a, 33b: reasonable burden, support, training, disability and care lump sums |
| `reductions.yaml` | § 35a household reductions, § 34g party donations |
| `loss.yaml` | § 10d: carryback cap, carry-forward threshold and 70 % share (all `checked: true`) |
| `church-tax.yaml` | Church tax rates by state |
| `guide.yaml` | Limits that only the public site names: simple proof for donations (§ 50 para. 4 EStDV), hours, months and weeks for meals on business trips (§ 9 para. 4a EStG), charge for a late return (§ 152 AO). The engine does not use them (all `checked: true`) |

Keys with `checked: false`:

| Key | Why |
|---|---|
| `church_tax_rates` (all states) | No state church tax law or church resolution read; rates 8 % (BW, BY) and 9 % (others) come from an EKD overview excerpt and secondary calculator sites. Kappung values unverified and not stored. |

Notes on `checked: true` values that are derived, not literally stated in the law:

- `mandatory_assessment_wage_threshold_single` (13,614) and `_joint` (25,998): sum of basic allowance, employee lump sum and special-expenses lump sum (§ 46 Abs. 2 Nr. 3, 4 EStG).
- `home_office_max_days` (210): 1,260 / 6; the law states only the euro cap.
- `support_max` (12,348): the law refers to the basic allowance in § 32a.
- `child_allowance_per_parent`, `child_benefit_per_month`: the statute page shows no year; the 2026 values were identified by value (3,414 / 259), see notes in the file.
- The WebFetch reader condensed statute pages; the values should be re-read once against the full official text before release.

## Parameter files for 2025 (E1b)

`regeln/2025/` has the same topics as 2026. Where the shape differs between the years, the nodes read the
shape from the rules: `employment.commuting_allowance_tiers` is a table `first km -> rate`
(2025: 1 -> 0.30, 21 -> 0.38; 2026: 1 -> 0.38). Differing values: child allowance 3,336 (2026: 3,414), child benefit 255
(259), `support_max` 12,096 (12,348), pension contributions max 29,344 (30,826) with ceilings 96,600 / 118,800 (101,400 /
124,800), mandatory-assessment thresholds 13,362 / 25,494 (13,614 / 25,998), party donation caps § 34g 825 and § 10b
Abs. 2 1,650 (doubled from 2026). The tariff and soli of 2025 are in `tarif-est.yaml` (checked). The values were first
written from knowledge of the law; the section below records how they were checked against the official wording.

## Verification of 2025 rule files (16.12.2026)

An independent check read the official wording and set `checked: true` for every entry of `regeln/2025/` except two.
Each `note` states the proof. Sources used:

- BGBl. 2024 I Nr. 449 (Steuerfortentwicklungsgesetz, PDF on recht.bund.de): `children.child_allowance_per_parent`
  (3,336), `children.child_benefit_per_month` (255), `children.care_education_allowance_per_parent` (1,464, untouched),
  `burdens.support_max` (12,096 via § 32a Abs. 1 Satz 2 Nr. 1).
- BGBl. 2025 I Nr. 363 (Steueränderungsgesetz 2025, effective 01.01.2026): proves the 2025 two-tier commuting allowance
  (`employment.commuting_allowance_tiers`; 0.30 was raised to 0.38 only from 2026) and the two corrections below.
- SVBezGrV 2025 (BGBl. 2024 I Nr. 365) and RVBeitrSBek 2025 (BGBl. 2024 I Nr. 368): all four `provisions` ceilings and
  rates; `pension_contributions_max` (29,344) re-derived from them with the § 10 Abs. 3 wording.
- Current gesetze-im-internet.de text plus the amending-law history (buzer.de list, § 52 EStG) showing no change
  effective between VZ 2025 and today: all other entries in burdens, capital (incl. § 20 InvStG), children, employment,
  income (§ 24a table, 2025 row 13.2 % / 627), other-income, pensions (§ 22 tables compared row by row), provisions,
  reductions, special-expenses.

Corrected values:

- `reductions.party_donation_reduction_cap`: 1,650 -> 825 (single; 1,650 joint), § 34g Satz 2, BGBl. 2025 I Nr. 363 Art. 2 Nr. 7.
- `special-expenses.party_donations_cap`: 3,300 -> 1,650 (single; 3,300 joint), § 10b Abs. 2, BGBl. 2025 I Nr. 363 Art. 2 Nr. 5.

Still `checked: false`:

| Key | Why |
|---|---|
| `church-tax.church_tax_rates` | State law; no official state source was read. |
| `provisions.health_sick_pay_reduction_rounding` | Administrative practice, no statutory rule exists to read. |
| `capital.advance_lump_sum_base_rate_previous_year` (2025) | Only a third-party copy of the BMF letter of 05.01.2024 was read. |

## E3b-2 additions (21.12.2026)

New keys in `special-expenses.yaml` (`vocational_training_cap`) and `reductions.yaml` (`energy_*`) for 2025 and
2026, all `checked: true`: the current text of § 10 and § 35c EStG on gesetze-im-internet.de was read, and the
buzer.de amendment lists show no change of these amounts effective after 01.01.2025 (§ 10) and since 2020 (§ 35c).
`burdens.support_max`, `support_own_income_allowance` and `survivors_lump_sum` were already checked and are now read
by the nodes `support_deduction` and `survivors_lump_sum`. Details: `docs/engine/e3b-deductions.md`.

## E3f: rental income (21.12.2026)

New file `rental.yaml` for 2025 and 2026, all `checked: true`: §§ 3 Nr. 72, 6 Abs. 1 Nr. 1a, 7, 7b, 21, 23, 52
EStG and § 82b EStDV read on gesetze-im-internet.de; the buzer.de amendment comparisons show no change of these
values effective for 2025 (the change of § 7b Abs. 5 of 24.12.2025 carries no number). The old 15 kWp limit of
§ 3 Nr. 72 was read in the comparison for the JStG 2024. Details: `docs/engine/e3f-rental.md`.

## E3e additions (21.12.2026)

New keys in `capital.yaml` and the new topic `extraordinary.yaml` for 2025 and 2026. Statute texts read on
gesetze-im-internet.de; base rate 2025 from the BMF letter of 10.01.2025. Details:
`docs/engine/e3e-extraordinary-and-capital.md`.

## E3j additions (22.12.2026)

New keys in `church-tax.yaml` for 2025 and 2026: the lowest automatic cap, the table of the special church fee and
`rules_<state>`. `checked: true` only where the act and the resolution were read in an official publication; the
others carry the reason in `note`. Values and refused cases: `docs/engine/e3j-small-gaps.md`.

New keys in `employment.yaml`: `mobility_premium_*`, `savings_bonus_*`, `active_pension_monthly`,
`standard_retirement_age_months*`, all read on gesetze-im-internet.de (§§ 3, 101, 105 EStG, § 13 5. VermBG, §§ 35,
235 SGB VI).

`employment.moving_*`: BMF letter of 28.12.2023 in the official wage tax handbook 2026 and § 10 BUKG.
`capital.insurance_*`, `capital.old_fund_allowance`: §§ 20, 52 EStG, § 56 InvStG.
`special-expenses.foundation_donations_max`: § 10b Abs. 1a EStG. All read on 22.12.2026, `checked: true`.

## E3h: foreign income and country groups (22.12.2026)

New files `foreign.yaml`, `country-groups.yaml` and `travel-abroad.yaml` for 2025 and 2026, all `checked: true`. The
tables were extracted from the original BMF PDFs (country groups: 02.12.2025 and 23.11.2026; travel rates: 02.12.2024 and
05.12.2025) and every row was compared by a second script. §§ 1 and 9 EStG were read on gesetze-im-internet.de, the
versions compared on buzer.de: the 2,000 EUR cap for accommodation abroad applies from 2026. Details:
`docs/engine/e3h-foreign.md`.

## Unchecked parameters (22.12.2026)

The field `checked` in the files decides; the older lists above describe their own date. Checked now for 2025 and 2026:
`employment.computer_useful_life_years` (BMF letter of 22.02.2022, Rz. 1, and H 9.12 of the official Lohnsteuer-Handbuch),
`employment.work_phone_share` and `work_phone_monthly_cap` (R 9.1 Abs. 5 Satz 4 LStR in the official
Lohnsteuer-Handbuch), `filing.adviser_months` (§ 149 Abs. 3 AO; the transitional rule Art. 97 § 36 EGAO ends with 2024).

Still `checked: false`:

| Key | Years | Why |
|---|---|---|
| `church-tax.church_tax_rates`, `rules_be`, `rules_nw`, `rules_bw`, `rules_by`, `rules_he`, `rules_rp`, `rules_sl` | 2025, 2026 | No official text of the resolutions found, only publishers' reprints. |
| `church-tax.rules_ni` | 2025 | As above; 2026 has no entry. |
| `church-tax.move_abroad_rule` | 2025, 2026 | Official text read for NW, BB and SN only; BE, BW, MV, NI, RP, SL (cut off) and ST only in reprints. |
| `church-tax.move_abroad_months` | 2025, 2026 | Official text read for BB only; BE (version of 31.12.2018) and ST in reprints. |
| `capital.advance_lump_sum_base_rate_previous_year` (2.29) | 2025 | The BMF letter of 05.01.2024 (BStBl I 2024 S. 154) is no longer online; the letter of 10.01.2025 refers to it without the rate. |
| `provisions.health_sick_pay_reduction_rounding` | 2025, 2026 | Practice of the tax offices, no text to read. |

Checked on 01.01.2027: `provisions.pension_contributions_max` 2026 (the 24.7 percent stand in the announcement BGBl. 2025 I
Nr. 291) and `employment.account_fee_flat` 2025 and 2026 (official ELSTER guides of both years, Anlage N).

`foreign.swiss_border_withholding_max`, `border_days_away_max` and `states_with_rent_credited` stay `checked: false`: the
treaties were read in a reprint (NWB), not in an official publication.

## Parameter files for 2024 (E3i-2, 22.12.2026)

Entries with `checked: true` were read in an official text in the version that applied to 2024. The entries listed below were
read only in part, in a reprint or in a version of another date. The `note` of each entry says where:

- EStG: the statute text printed in the official income tax handbook 2024 (EStH), compared with the amendment versions on
  buzer.de. Retroactive changes for 2024 are contained: basic allowance and child allowance (BGBl. 2024 I Nr. 386, Nr. 449),
  pension tables (Wachstumschancengesetz, BGBl. 2024 I Nr. 108).
- Social security ceilings: SVBezGrV 2024. Base rate of the previous year: BMF letter of 04.01.2023 (2.55 %).
- Allowances abroad: BMF letter of 21.11.2023, every row. Country groups: BMF letter of 18.12.2023.
- Maintenance: minimum of the MinUhV 2024; what the payer can afford: BMF letter of 06.04.2022.
- Deadlines: Art. 97 § 36 EGAO.

Still `checked: false`:

| Key | Why |
|---|---|
| `church-tax.church_tax_rates`, `lowest_automatic_cap` | No primary source of the year was found for all states. |
| `church-tax.rules_bb`, `rules_be`, `rules_mv`, `rules_hh`, `rules_sh` | Only the cap was read, in a later version. No fee table: couples with one member are refused. |
| `church-tax.rules_bw`, `rules_by`, `rules_nw`, `rules_ni` | Read in part or in a reprint. HE, RP and SL have no entry and are refused where a rule is needed. |
| `provisions.health_sick_pay_reduction_rounding` | Administrative practice, as in 2025. |
| `foreign.states_with_rent_credited` | Treaties read in a reprint (NWB) and in the current version only. |
| `church-tax.move_abroad_rule` | Official text of the year read for NW, BB and SN only; BE (reprint of the version of 31.12.2018), BW, MV, NI, RP, SL and ST in reprints. |
| `church-tax.move_abroad_months` | Official text read for BB only; BE, SL and ST in reprints. |

Border commuters: KonsVerCHEV and KonsVerFRAV (gesetze-im-internet.de), BMF letter of 26.07.2022, for Austria the
consultation agreement of 18/19.12.2023 (BMF-AV 155/2023), which applies from 2024.

## Parameter files for 2023 (E3i-2, 22.12.2026)

Entries with `checked: true` were read in the version that applied to 2023, with the same kinds of sources as 2024: the EStG as printed in the EStH 2023, the
ceilings of the SVBezGrV 2023, BMF letters of the year (allowances abroad 23.11.2022, country groups 11.11.2020, base rate
07.01.2022: -0.05 %).

- The EStH 2023 was printed before the Wachstumschancengesetz (BGBl. 2024 I Nr. 108). What this act changed with effect from
  2023 was read in the EStH 2024: the tables of §§ 19, 22 and 24a, § 7 Abs. 5a and the second window of § 7b.
- The values that expired with 2023 were read, too: loss carryback up to 10 million EUR, carryforward 60 percent, limit of
  600 EUR for private sales, filing deadlines of Art. 97 § 36 EGAO, minimum maintenance 437/502/588 EUR.

- Border commuters to Austria: consultation agreement of April 2019 (BMF-AV 68/2019), with the daily return home and without
  rounding up.

Still `checked: false`: the same keys as for 2024.

Corrected for 2025: `employment.mandatory_assessment_refund_threshold` 410 -> 0 (the threshold applies from 2026, § 52
Abs. 36 Satz 3 EStG).

## Belege und Fristen nach der Abgabe (22.12.2026)

`<jahr>/documents.yaml` hat ein eigenes Schema und wird nur von der App gelesen. Regeln, die auf den amtlichen Anleitungen
beruhen, sind nur für 2025 `checked: true`; die Anleitungen für 2023 und 2024 sind nicht gelesen. Die Fristen in
`<jahr>/filing.yaml` (Bekanntgabe, Einspruch) hängen am Datum des Bescheids, nicht am Steuerjahr.

## Review of 2026 at the turn of the year (01.01.2027)

The amounts, rates and limits of `regeln/2026/` that stand in the EStG, the SolzG and the social security announcements were
compared with the official text again, the country groups with the BMF letter of 23.11.2026. No number was wrong. Not read
again: travel allowances abroad, agriculture, laundry, treaties and the church resolutions. What came into force in the second half of 2026 and concerns 2026:

- Jahressteuergesetz 2026 (BGBl. 2026 I Nr. 408, 21.12.2026). § 32 Abs. 6 Satz 4 and § 33a Abs. 2 Satz 2: a child in
  the EU or the EEA gets the full amounts in all open cases. The engine did that before because of ECJ C-328/20.
  § 23 Abs. 1 Satz 1 Nr. 1 Satz 4: no tax on the sale of the own home as part of a divorce; the hint says so, the
  person enters no gain. § 7g: permanent establishments in the EU or the EEA count as well.
- Altersvorsorgereformgesetz (BGBl. 2026 I Nr. 156): §§ 10a and 84 to 86 change for 2027 only. The statute page shows the
  wording of 2027, the values of 2026 in `retirement-savings.yaml` were read before that.
- § 35c, interest (§ 238 AO), § 3b, § 6f: changed by the Jahressteuergesetz for later years only.
- Einkommensteuerreformgesetz 2027: only a bill on this day. The tariff of 2026 stays in force until it is passed.

## Values the built-in help names (2027-01-01)

`<year>/procedure.yaml` holds values that only the help and the public server name, the engine does not use them: payment, late
fee and interest (AO), the turnover limits for a small business (§ 19 UStG), furniture of a second household (letter of the
ministry of 25.11.2020), staff parties and benefits in kind (EStG). All read in the source each one names.
