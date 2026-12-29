# Refusal reasons

When the engine refuses a case, the person reads in German what is not possible, why, and what to do next. The
English text of the engine stays with developers and in the log.

## Engine

`raise c.unsupported(code, detail, fact)` (years: `NotSupported(code, detail, fact)`) creates a `Refusal`:

| Field | Meaning |
|---|---|
| `code` | Stable, English, a string literal at the call, e.g. `exit_tax`. Places with the same meaning share it |
| `detail` | English, for developers and the log. Names keys, entity ids and citations, never a value of the person |
| `fact` | Concrete key of the answer that caused it (`src.s1.eur_asset_2_method`), if the engine knows it. It also carries the entity and the number of the entry |
| `entity` | Set by the engine: the person, child or source of the node |

`TaxResult.refusals` lists them, `TaxResult.unsupported` only the English details. A refusal travels unchanged through
all nodes that need the refused value.

## Texts

`pakete/app/src/opensteuer_app/catalogue/de/refusals.yaml`, valid for all years, so without amounts, rates or age
limits. Per code:

- `kind`: `entries` (the answers contradict each other or are invalid, the person can correct them) or `not_covered`
  (opensteuer has no rule for the case yet).
- `title`: what is not possible. `text`: why, one to three short sentences. `action`: what to do.

`fallback` is shown for a code without a text, and an error goes to the log. The tests do not let that happen for a
code of the engine: `pakete/app/tests/test_refusals.py` compares both sets and checks that literal fact keys belong
to a question.

**New refusal:** reuse a code if its text fits word for word, otherwise add a code with its text. Pass the fact key
whenever a single answer is the cause.

## API

`GET /assessments/{id}/result` has the list `unsupported`, each step of `/derivation/{node}` has `refusal` (or null):
`code`, `kind`, `title`, `text`, `action`, `key` (only if the catalogue has a question for it), `entity`, `item`. The
English detail is logged with the code (logger `opensteuer_app.refusals`, level INFO) and is not part of the answer.

## Web

One component (`web/src/components/Refusals.tsx`) shows label, title, what it is about (employer or child, entry,
field), text, action and the link "Zur Angabe".

| Place | Shows |
|---|---|
| Numbers panel beside a question | first reason, link to the others |
| Header on a phone | short state, leads to the result step |
| Result step, dashboard | all reasons, correctable ones first |
| "Warum" | the reason of that value |

- If every reason is correctable, the heading is "Bitte prüfe deine Angaben", in the case list "Angaben prüfen".
  Otherwise it says that the case cannot be computed yet.
- The link opens the step with the field in focus. It is left out when no step asks for the key.
- Tiles without a rule (`unsupported: true` in the catalogue) appear in the same form.

Causes without a question, so without a link: carry-forwards, claims and holdings, and refusals that come from a
combination of several amounts.
