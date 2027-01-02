# Answer blocks

Batzi answers with things to look at and to use, not only with text: the result, a sum, a comparison, a slider, the open
questions, a deadline. Code: `pakete/app/src/opensteuer_app/assist/blocks.py`, `try_out.py`, and
`web/src/assistant/blocks/`.

## Who decides what

- The server builds every block from the engine, the catalogue and the rule files. A language model only picks which tool
  runs and for which key. Figures, labels, ranges and next questions never come from it.
- The stream has one more event, `{"type": "block", "block": {"kind": …}}`. The kinds are typed on both sides (`blocks.py`,
  `blocks/types.ts`). The page leaves out a kind it does not know and then shows the whole text.
- A text event may bring `short`, the sentence that stands above the blocks. The turn, the history, the voice and clients
  without a stream keep the whole `text`. Blocks go into none of them; `POST /assistant` lists them under `blocks`.
- What the reader may not see of the case (`hidden`, `origin_hidden`, `refusal_hidden`) is in no block either, although a
  block never reaches a model.
- One block per kind and three per answer, the next questions included. The blocks of a model are sent after its text, so
  an answer that fails leaves none behind. The result is left out beside another block: a model reads the overview only to find names.
- The page holds a result back wherever its other pages do: while the wage certificate has gaps or something rules a result
  out (`Settled.tsx`). It then says what is missing and links to it.

| Block | Tool of a model | Built-in question |
|---|---|---|
| `result` | `get_case_overview` | "Wie viel bekomme ich zurück?", "Was ist mein Ergebnis?" |
| `breakdown` | `explain_amount` | "Wie setzt sich mein Ergebnis zusammen?", the same on a "Why?" page |
| `compare` | `what_if` | none: assumed answers need a model |
| `try` | `try_out` | "Was wäre, wenn …", "Was bringt mir …" |
| `questions` | `list_open_questions` | "Was fehlt noch?" |
| `deadline` | `show_deadline` | "Bis wann muss ich abgeben?" |
| `topics` | none | A question with figures of its own or several subjects: one card each with sum, paragraph and form line |
| `followups` | none, added by the server | none |

## Trying a number

Only days, kilometres and amounts, no line of a certificate, no entry of a list, and nothing that depends on a yes the
person has not given. The built-in help knows ten questions by their words (`QUESTIONS`); the search of the help is too
generous to pick a question by it. Kilometres without days change nothing, so the missing one is asked first.

The slider ends where a rule of the year ends the effect (home office days, craftsmen, household help), else at the limit of
the catalogue, else at a round number above twice the stored answer. The field beside it takes all the catalogue allows.
`POST /assistant/try` computes one value with `what_if()` and stores nothing. The page waits until the slider rests and
drops an answer that a newer value has overtaken.

## Open questions in the chat

The page asks them with the `QuestionField`, checks and stores of the questionnaire, in the order of the engine. After each
answer it takes the missing keys from the new result, so a question that comes up is asked and one that is settled is not.
Lines of a certificate, the way to work, trips, the company car and lists stay a link to their page, one per page
(`queue.ts`). At the end `GET /assistant/result` brings the result block.

## Next questions

A fixed list per block and state of the case (`_NEXT_DONE`, `_NEXT_OPEN`). `test_assistant_blocks.py` asks every one of them
and fails if the built-in help has no answer.
