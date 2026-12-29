# People, their years, and taking over last year

## People and years

- One entry is one household and one name (`takeover.years_of`): a person, or a couple that files together. Its cases are
  its years. Spouses who file apart are two entries.
- `/personen` lists the entries with their years. `/uebersicht` shows it as soon as there is more than one case and the
  address names none; with a single case it shows that case, and only a link in its head leads to people and years.
- Offered: the year after the newest one, and folded away the earlier ones whose voluntary period is still open.
- Last days (`overview.filing_state`, per year in `GET /catalogue` as `deadlines`) come from `filing.*` of the rule files,
  moved to a working day (§ 108 Abs. 3 AO). Nobody has said yet whether they have to file, so the text always names both
  days: §§ 149, 109 AO for those who have to, § 169 Abs. 2 Satz 1 Nr. 2 AO for the others.
- `PATCH` and `DELETE /assessments/{id}/people` change the names in, or delete, all years. A file loaded with `/import`
  joins the entry with the same name and the same birth dates; without birth dates it stays apart.

## Starting another year

`POST /assessments/{id}/years` with `{year, filing?, person?, partner?, label?}`. `person` is the one of a couple who
files alone now, `partner` the name of somebody who joins. Answers about the household are left out when a couple splits,
because nobody can say whose they are.

`catalogue/lasting.yaml` says per question what happens to the answer:

| Part | Meaning |
|---|---|
| `lasting` | a person, thing or contract; copied as a fact with the origin `previous_year` |
| `opening` | a balance at the start of the year. Last year's value would be wrong; with names, their sum is offered |
| `ends` | says that the thing is gone; it does not come along to a later year |
| `refers_to` | the number of an entry in another list, which follows when that list moves |
| `events` | topics that happened once; they are not chosen in advance |

Everything not listed belongs to its year. In detail:

- All sources come along, not only employers, except what ended. Going back, a thing that began after the new year is
  left out, for example a home bought later or a child born later.
- An answer whose default is the case year itself (year of purchase) is written out, otherwise a laptop of 2025 would be
  deducted in full again in 2026. A collective item (§ 6 Abs. 2a EStG) goes on after the sale.
- Church membership and state are left out for a person whose membership changed within the year.
- Values are checked against the catalogue of the new year; an option that no longer exists is asked again.

A question that is added to the catalogue is asked every year until it is listed there.

## What is only remembered

The column `assessment.previous` (JSON; added to older databases on start) holds last year's amounts and numbers, the
carry-forwards the engine computed for the year after, and whether that year had a result. The engine never sees it.
It is a copy from the moment the year was started: later corrections of last year do not change it.

- An amount stands beside the empty field ("Voriges Jahr: 1.240,00 €") with a button that takes it. On the wage
  certificate there is no button, because its lines are copied from the new paper.
- Carry-forwards are offered in the check list and stored with `PUT /assessments/{id}/carryforwards` on confirmation.
  Without a result of last year the list says that a loss may be missing.
- The export contains it as `labels.previous`; the import checks every key and value.

## The check list and the flow

A case with `interview.from_year` starts with the step `check` ("Stimmt das noch?", `web/src/people/CheckView.tsx`): all
that came along, per person and area, one area at a time changed in place. Confirming answers the tiles of all areas.
After that a step is open if a question that does not last has no answer. Until it was looked at it also keeps the result
from being called final, because an optional amount that was entered last year would otherwise be missed silently.
