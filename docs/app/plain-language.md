# Plain language

Owner feedback 22.12.2026: it gets better, but parts are still hard to understand; anybody has to manage a tax return
with this app. So every question must be answerable by a person who has never filed one, has no idea of tax law and
reads on a phone. The checks below run in `pakete/app/tests/test_plain_language.py`.

## What the user sees

The step shows `question` in full, `hint` below it, then the field. `help` and `where_to_find` open with "?". `label` is
only a short name for lists, errors, the calculation, and for the printed lines of the wage tax certificate.

## How each text is written

| Text | Rule |
|---|---|
| `question` | One whole question, du-form, at most 95 characters. Asks for something the person did, has or can read off a paper. Never asks for a legal classification. |
| `hint` | One line, at most 100 characters: an example, where to look, or the usual answer ("Meist Nein."). Expected wherever a lay person would hesitate; left out where the question is obvious (kilometres, a date). |
| `help` | At most three short sentences, each at most 20 words: what counts, what does not, what to do when unsure. No reasons, no law, no calculation the app does anyway. |
| `help_business` | Replaces `help` for a business, where the answer differs (input tax). Texts for employees never mention a business of their own. |
| `label` | A name of at most 40 characters, without tax terms. |
| `where_to_find` | Names the paper and the place on it. |
| Screen title | What the step is about in everyday words, best as a question. |
| Tile | Label and hint name things people did or own, with examples; no terms. |

- Say it the way one would across a kitchen table: "Wie weit ist es zur Arbeit?", not "Entfernungskilometer".
- Terms from the list in the test do not appear in question, hint, label, title or tile. If the word is printed on the paper the
  person has to look at, it stands in quotation marks: Steht dort „Versorgungsbezüge“?
- No double negatives. "Ja" always means that something was the case.
- Numbers of the law only as `{param:file.name}` and only if they help to answer.
- The meaning must stay exactly the same: what counts, what does not, gross or net, per month or per year, total or
  own share. Read the node that uses the fact before changing the wording. A condition the engine relies on may move
  from the question to hint or help, but never disappear. A rare condition is better split off by a clear hint than
  packed into the question.
- If a layperson cannot know the answer, the text says who does ("Frag deine Hausverwaltung danach").

## Rare questions

`rare: true` in `catalogue/base.yaml` folds a question away under "Selten: …", where only its label is shown. Use it for
optional questions that apply to roughly less than one in ten people who chose the tile. At most three or four
questions stay open on a step. The label must then be enough to recognise the case. Questions a condition makes
required are always shown open. Never fold away a question whose omission makes the result wrong in the user's favour
for ordinary cases (reimbursements by the employer, for example).
