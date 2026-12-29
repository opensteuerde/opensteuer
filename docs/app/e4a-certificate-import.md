# E4a: reading the wage tax certificate

`POST /api/documents/wage-certificate?year=2025` takes the raw bytes of a PDF, JPEG or PNG and answers with proposals.
The web app shows every one of them for confirmation; the server stores nothing.

```json
{"year": 2025, "employer": "Muster GmbH",
 "employer_address": "Beispielweg 1, 12345 Musterstadt", "employee_address": "Beispielstraße 2, 12345 Musterstadt",
 "values": [{"suffix": "gross_wage", "line": "3", "label": "Bruttoarbeitslohn (Nr. 3)", "value": "51266.00"}],
 "unread": ["Nr. 5: Einbehaltener Solidaritätszuschlag von 3."],
 "unseen": ["22b", "23b"],
 "not_covered": [{"line": "10", "text": "Abfindung oder Lohn für mehrere Jahre. ... Betrag: 9.000,00 €"}]}
```

The native app and the browser edition read photos on the device and send the words of two readings to `POST /api/documents/wage-certificate/words`;
the answer is the same ([e6](e6-native-app.md)).

- `suffix` is the last part of `src.{source}.<suffix>`; `value` is what `PUT /facts` takes: a text, or `true` for a
  yes/no question. `label` is the catalogue label (it may contain soft hyphens).
- `line` is the printed number. It is empty for boxes without a number (tax class, allowance) and extra lines, and
  `22a, 22b` if two lines were added.
- `year` is the year printed on the certificate, or null if it is unclear. It can differ from the query. The lines are
  then read with the layout of the printed year.
- `employer_address` and `employee_address` are null unless they are certain: a street with a house number directly above
  a postcode with a town, both readings of a picture agreeing. That of the employer stands in its labelled box. That of
  the employee has no label, so it counts only if the employer's is known and it is the only other one on the page.
  Used for the way to work ([e4b](e4b-commute-helper.md)).
- `unread` are short German lines: something is printed there, but it is not certain. The dialog names each of them.
- `unseen` are the numbers of lines few people have that were not found or not certain on a picture. The dialog folds them into
  one entry. As long as there is one, no empty box counts as 0 and the step stays open.
- An empty box is neither a value nor unread. Only lines 17 and 18 (the way to work) are proposed as 0 when they are empty and nothing is unread or unseen, because the interview would ask for them later.
- Errors are 422 with one code as `detail`: `unsupported_type` (also a broken file), `too_slow`, `too_large`, `encrypted`
  (password needed), `no_text`, `not_a_certificate`.

## Lines

Compared field by field with the official templates:

- 2025: [BMF 20.02.2025](https://www.bundesfinanzministerium.de/Content/DE/Downloads/BMF_Schreiben/Steuerarten/Lohnsteuer/2025-02-20-geaen-ausdruck-elektron-LSt-besch-2025.html), BStBl I 2025 S. 650
- 2026: [BMF 29.08.2025](https://www.bundesfinanzministerium.de/Content/DE/Downloads/BMF_Schreiben/Steuerarten/Lohnsteuer/2025-08-29-ausdruck-elektr-lstbesch-2026.html), BStBl I 2025 S. 1703

| Nr. | Goes to |
|---|---|
| 3, 4, 5, 6 | `gross_wage`, `wage_tax`, `solidarity_withheld`, `church_tax_withheld` |
| 8, 9, 29, 32 | `service_pension_gross`, `_multi_year`, `_base`, `_special`; 9 and 32 also `service_pension_one_off` |
| 30 | `service_pension_start_year` (only Nr. 8 filled) or `service_pension_one_off_start_year` (only Nr. 9), else unread |
| 31 | `service_pension_gap_months`: twelve minus the months from the first to the last |
| 15 | `benefit_employer` |
| 17, 18, 21 | `commuting_tax_free_reimbursement`, `commuting_flat_taxed_reimbursement`, `dhh_reimbursement` |
| 22 a+b, 23 a+b | `pension_employer`, `pension_employee` (sum) |
| 24 a, b, c | `employer_subsidy_statutory`, `_private`, `_care`, and `employer_subsidy` = true |
| 25, 26, 27 | `health_employee`, `care_employee`, `unemployment_employee` |
| tax class, annual allowance | `tax_class` (class 4 with a factor below 1: `4f`), `allowance_on_card` |
| `SteuerfreibetragAktivrente`, 2026 | `active_pension_tax_free` ([BMF FAQ Aktivrente](https://www.bundesfinanzministerium.de/Content/DE/FAQ/FAQ-zur-Aktivrente.html): extra line with this name) |
| 2, 7, 10, 15a, 16 a/b, 20, 28 (2025), 34, other extra lines, boxes for additions and private insurance | `not_covered`, with the amount |
| 1 | only the year |
| 11 to 14, 19, 33, 28 (2026) | not used; a print there is unread |

Nr. 10 does not say whether it is severance or wages for several years. Nr. 20 is only a part of the travel reimbursement
the app asks for. Both are therefore named, not proposed. `health_sick_pay` is not printed on a certificate. The number of
child allowances and the church tax feature are not returned.

Certificates of other years return `year` and an unread note, but no amounts. Up to 2024 Nr. 3 was printed "ohne 9. und 10.",
so the same number means something else.

## Never a silently wrong number

- A line counts if number and label agree. If they contradict each other, both lines are unread.
- An amount goes to the one line at its height. Between two lines it goes to none.
- An amount needs euro and cent: `51.266,00`, `51266,00`, `51 266,00`, `51.266 00`, `51 266 00`, `51.266,--`. A
  whole number, a sign, a foreign character or a wide gap between groups of thousands makes it unread.
- Amounts that cannot both be right are unread: 4, 8, 9, 10, 23 and 25 above 3; 5 or 6 above 4; 15a above 15; 32 above 8;
  26 above 25; 27 above 23; employee share 23 above employer share 22 (§§ 168, 172a SGB VI: the employer pays half or more).
- Two different certificates in one file: the first is read, and the answer says so. A cancelled one is marked.

## Files and pictures

`document_worker.py` opens the file in a child process with limits on memory, processor time and wall time: 10 MB,
3 pages, 50 megapixels. Input and output go through stdin and stdout, so nothing is written to disk. Nothing of the file is logged.
One document is processed at a time.

- PDF: the visible text layer with positions (pypdfium2: BSD-3-Clause/Apache-2.0), including form fields. An invisible
  text layer of a scanner is ignored, because nobody has checked it.
- Photos, and PDFs without text: Pillow (MIT-CMU) applies the rotation noted by the phone, levels the lines, evens out shadows and
  removes upright table rules, which are easily read as a 1. The local `tesseract` then reads two sizes with two
  segmentation modes. An amount counts only if both readings agree and are confident. Lines
  that were not recognised, and empty boxes that are usually filled (3 to 6, 22a, 23a, 25 to 27), are listed as unread; what is uncertain on the other lines is only counted (`unseen`).
- Without `tesseract` the answer is `no_text`. Install `tesseract-ocr` and `tesseract-ocr-deu`.

Known limits: a picture turned by 90 degrees without the note of the phone is refused, and a single letter in Nr. 2 or a faint
amount in a rarely used line that both readings miss does not show up. A person has to compare the result with the paper.

## Measured

22.12.2026, tesseract 5 with `deu`, invented certificates with random amounts in four notations, rendered and distorted
by a script (not real scans or phone pictures). "Read" are the amounts with a question:

| Input | Files | Read correctly | Reported or missed | Wrong | Time |
|---|---|---|---|---|---|
| PDF with text | 100 | 947 of 947 | 0 | 0 | 0.2 s |
| scan, 200 dpi, up to 1 degree slanted | 50 | 399 of 480 (83 %) | 81 | 0 | 6 s |
| photo with perspective, shadow, blur, noise | 40 | 213 of 385 (55 %) | 172 | 0 | 7 s |

Afterwards the notes on half-read sums and on empty usual boxes were added; the photos with an unreported miss then had none.

The browser edition reads with the same Tesseract and the same model as WebAssembly, and with a threshold for each place of
the picture instead of one for the page. 24.12.2026, the real chain of the build in Node (`web/browser/read-words.mjs`),
pictures of `scripts/native-compare.py`, right / refused / wrong amounts:

| Picture | Chosen with these (20) | Never seen before (40) |
|---|---|---|
| straight | 15 / 8 / 0 | 28 / 16 / 0 |
| tilted 1 to 3 degrees | 20 / 4 / 0 | 31 / 12 / 0 |
| with a shadow | 6 / 14 / 0 | 35 / 13 / 0 |
| at an angle | 9 / 14 / 0 | 24 / 21 / 0 |
| small (1,700 pixels) | 16 / 8 / 0 | 11 / 34 / 0 |
| phone: angle, shadow and slightly out of focus | 3 / 20 / 0 | 12 / 29 / 0 |
| dark | 0 / 23 / 0 | 2 / 43 / 0 |
| turned by 5 to 15 degrees | 4 / 17 / 0 | 7 / 44 / 0 |
| blurred | 0 / 22 / 0 | 0 / 48 / 0 |
| all of it at once, small | 0 / 21 / 0 | 0 / 46 / 0 |
| **all** | 73 / 151 / 0 | 150 / 306 / 0 |

The second set (`--first 1000`) was measured once, after everything was decided. No wrong amount among 150 proposed ones
does not mean that there will never be one, so the person confirms every value. The pictures are computed, not photographed.
What works is a sharp, bright photo from straight above, best a scan; then about two thirds of the amounts are filled in and
the rest is asked. A blurred photo, one in a dim room or one turned by more than a few degrees is mostly or completely
refused. Cutting out the sheet, larger pictures and smoothing were tried on the first set and did not help overall.

The levelling was made faster for this (cells instead of pixels, `_SLOPE_CELL`); in seven comparisons the prepared
pictures stayed the same, so the numbers of the server above still hold.

`python scripts/sample-certificate.py out.pdf [--year 2026]` writes a certificate with invented data for tests.
