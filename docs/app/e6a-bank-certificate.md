# E6a: reading the tax certificate of a bank

On the step about interest and dividends (screen `capital`) a person drops the PDF "Steuerbescheinigung" of a bank,
compares the amounts with the paper and confirms. The questions of the step are filled. Several certificates add up.
Nothing is stored before the confirmation, and the file is never stored.

Covered: the annual certificate for private assets ("Muster I") for 2023 to 2026.

## Sources

The wording of every line is in `catalogue/de/bank-certificate.yaml` and was compared with the official patterns:

- Income up to 2025: BMF 23.05.2022, BStBl I 2022 S. 860
  ([text](https://www.bzst.de/SharedDocs/BMF/EN/Downloads/bmf_schreiben_23_05_2022.pdf)), still to be used for it by
  Rn. 71 of the letter below.
- Income from 2026: BMF 16.05.2025
  ([text](https://www.bundesfinanzministerium.de/Content/DE/Downloads/BMF_Schreiben/Steuerarten/Abgeltungsteuer/2025-05-16-kapitalertragSt-steuerbescheinigung.pdf)).
  The lines for losses of § 20 Abs. 6 Satz 5 and 6 EStG (repealed by the JStG 2024) are gone, and many numbers of the
  Anlage KAP moved.
- The patterns as printed in the EStH 2023 and
  [2024, Anhang 19 I](https://esth.bundesfinanzministerium.de/esth/2024/C-Anhaenge/Anhang-19/I/anlage1.pdf).
- The one sample a bank publishes openly:
  [TARGOBANK](https://www.targobank.de/de/download/Erlaeuterung-zur-Steuerbescheinigung.pdf).

With the placeholders replaced by numbers, all lines of the official patterns (EStH 2023 and 2024, BMF 2025) and all
15 lines of the TARGOBANK sample were read correctly. These files are not in the repository. No other bank publishes a
sample, and no document of a private person was used, so **the layouts of other banks are untested**. The reader does
not depend on a layout, only on the official wording, which banks have to use.

`scripts/sample-bank-certificate.py` makes invented certificates in three layouts (the pattern, a table with the line
numbers in a column, a short one without lines of 0). Tests and screenshots use only these.

## Reading

The PDF is read in the child process of [E4a](e4a-certificate-import.md), here with up to 8 pages and 8,000 words. A
PDF without text goes through text recognition twice, and only what both readings agree on counts. In a scan of the table
layout two lines were unread that way, none was wrong.

1. The heading and "wird bescheinigt" decide whether it is such a certificate, the printed period which year.
2. A line counts only if its whole wording matches. Line breaks, hyphenation, footnote marks and umlauts written in two
   ways do not matter. A different printed line number of the Anlage KAP makes the line unread.
3. Amounts must look like `1.234,56`. Anything else beside a known line is **unread** and stops the takeover.
4. A row with an amount that no line explains is **unknown** and shown word for word. It never disappears.

Refused with the way out: other patterns (II, III, distributing companies), a single payment, several years, no clear
year, accounts held for others (trust, usufruct, communities), missing pages.

## From the lines to the questions

| Line of the certificate | Zeile up to 2025 / from 2026 | Question |
|---|---|---|
| Höhe der Kapitalerträge | 7 / 7 | `cap_other` |
| Gewinn aus Aktienveräußerungen | 8 / 8 | `cap_shares`, taken off `cap_other` |
| Nicht ausgeglichener Verlust ohne Aktien | 12 / 11 | taken off `cap_other` |
| Nicht ausgeglichener Verlust aus Aktien | 13 / 12 | taken off `cap_shares` |
| Bestandsgeschützte Alt-Anteile | 10 / 9 | `old_fund_gains` |
| Kapitalertragsteuer, Solidaritätszuschlag, Kirchensteuer | 37, 38, 39 / 39, 40, 41 | `capital_*_withheld` |
| Noch nicht angerechnete ausländische Steuer | 41 / 43 | `cap_foreign_tax` |

The income is the one before the allowance (Rn. 26), so the used allowance is not needed. "Aside" lines are folded
away with the reason: used allowance, options and futures, credited foreign tax, compensation, memo lines.

Lines **without a question** are named with what to do: the estimated base (Ersatzbemessungsgrundlage), losses from
futures and worthless papers, life insurance with its taxes, old accumulated foreign funds, a negative foreign tax,
and the tables about old funds and partnerships. The lines stay
in sight below the bank after the takeover.

## Checks before the takeover

- The printed year is the year of the case.
- The income is there. The gain from shares is not above the income and does not stand beside a loss from shares.
- The tax is at most the flat rate on the income, the solidarity surcharge is its rate of the tax, the church tax is
  below the tax. All rates come from `regeln/`; 1 EUR plus 1 % is allowed, as banks round every payment.
- If the tax differs from the usual one on the income after allowance, the person is asked to compare. This is not an
  error: netting during the year and exemptions change it.
- The same file, or the same content from the same bank, is refused. A corrected certificate needs the old one to go first.

## Whose certificate

In a joint return the person with the printed name is suggested. Two names mean a joint account: each spouse gets half,
an odd cent goes to the first (Rn. 11: the certificate is made out to both). Church tax goes to the only member of a
church, else half each. Without a joint return, two names are refused, because the shares are not on the paper.

## Adding up and taking back

`bank_book` holds for each case the confirmed lines, the bank, the period, the SHA-256 of the file and what each
certificate added to which question. Names of account holders and the file are not kept.

- Amounts typed in before: the person says whether they come from another bank (added) or this one (replaced).
- Removing takes the amounts away again. An answer changed by hand since then stays and is named.
- If all answers of a certificate are deleted, it is forgotten and can be taken again.
- A sent return is locked. Case files carry the certificates along. A new year starts without them.

## API

All under `/api/assessments/{id}/bank-certificates`.

| Call | Does |
|---|---|
| `GET` | the certificates taken so far |
| `POST /read?person=p1` | body is the PDF; answers with the proposal, or with `blocked` and why |
| `POST` | `{certificate, owner, existing}`: takes the confirmed proposal; `owner` is a person or `both`, `existing` is `add`, `replace` or null |
| `DELETE /{certificate}` | takes it back; `kept` names answers that stay |

422: `unsupported_type`, `not_a_certificate`, `too_large`, `encrypted`, `no_text`, `too_slow`, `unknown_line`. 409: the
codes of `blocked` and `existing_needed`. The server checks everything again on `POST`.

## Left out

- Photos: only PDF. Banks deliver it as a PDF, and small print over several pages reads badly from a photo.
- Tax on life insurance has no question yet.
- Certificates for single payments and for companies.
