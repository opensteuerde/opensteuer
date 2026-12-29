# E2d – guided flow, tips, assistant

Replaces the "one catalogue field = one step" interview. Goal: as few steps as possible, as many as necessary, without
ever producing a silently wrong number.

## 1. Topics decide what is asked

New catalogue field `topic: <id>` on every question that is not needed in every case, and a top-level `topics:` list:
`{id, group, entity, icon, implies?}` with German texts (`label`, `hint`: one short line) in `de/base.yaml`.
Groups are screens: `job`, `family`, `home`, `health`, `provision`, `money`, `capital`, `rental`, `farm`,
`business`, `special`, `abroad`. At most 8 tiles per screen. Some groups and tiles appear only when something opens them
(`requires`): another tile (`rental`, `agriculture`, `capital_other`, `employment`, `abroad`), an answer about a source
(`cash_accounting`, `average_rate`), a `child`, or a member of a `church`. Rare subjects sit behind such a tile and never
lengthen a common screen.

- A group screen is a multiple-choice question ("Was trifft 2026 auf deine Arbeit zu?") with tiles; with none chosen the main button reads "Nichts davon".
- Only questions of chosen topics are asked. Questions without a topic are always asked (birth date, church, certificate).
- Choices live in `assessment.interview.topics[<entity id or "hh">][<topic id>] = true | false`. A tile that was never
  shown is undefined, not false. The case is only "ready" once each applicable group screen was answered.
- A stored fact outside a chosen topic selects that topic (imported and older cases). Deselecting a topic that has facts
  (or that opens another group) asks first, then deletes those facts through the existing API. Never keep hidden values that change the result.
- `reuses: <topic>`: a business tile that asks the entries of a job topic (home office, trips, second home) about the
  business.
- `required` can be a condition on another answer of the same entity or, for a repeated entry, of the same entry:
  `{when, equals | differs | present | above | before | since, also?, optional?, outer?}`. The question is hidden while
  it does not hold. `outer` lets a repeated entry depend on an answer about the whole (the method of a farm).
- `only_with` ties questions to the person instead of a tile: `child`, `second_job`, `church`, `one_church_member` (a couple
  with exactly one, asked without a tile because the result needs it), `retirement_age` (tax-free wages, § 3 Nr. 21 EStG),
  `not_joint` (splits between parents who do not file jointly).
- Cases the engine cannot compute are topics too (`unsupported: true`, with the reason). Choosing one says so at once and
  marks the result. This replaces the separate start check as the first thing the user sees.
- Test: every catalogue entry has a topic or is on the explicit always-asked list; every topic has at least one entry or
  is `unsupported`; choosing no topic asks only always-asked questions.

## 2. Steps group what belongs together

New catalogue field `screen: <id>`: entries with the same screen and entity are asked on one step (max. 5 visible fields),
for example commuting = distance + days + own car. The wage tax certificate is one or two steps laid out in the order of
the paper form. Yes/no questions advance on tap. A count question ("how many devices?") becomes an "add another" list;
going on without an entry stores 0 where the engine needs the number. With `typed_count` the number is typed in instead (the
financial years of a farm, where one or two is the only right answer). An entry may take several steps, which stay together.

If the engine needs an optional question once a step is saved (the reference amount of an older pension), the step stays,
points to the field and says why. Questions no step covers are asked at the end.

Budget, asserted by a test that counts steps: single employee with one certificate and commuting: at most 12 steps from
an empty case to a complete result; with nothing special at most 11,
one of them the question about the company car; one rented flat and nothing else at most 16.

The right column shows the calculation as it stands. Amounts appear once nothing required is missing; while steps are
still open the result is called "Zwischenstand".

A step is stored in one request (`POST /assessments/{id}/changes`) and the next one is shown at once; the calculation
follows in the background. The flow waits for it only where it decides what comes next: at the end, and on a step with an
optional question the engine may turn out to need.

### One question at a time

Inside a step only one question is on screen, large and with one short line of explanation (`FieldsView.tsx`).

- The answer shrinks to a line above (`AnsweredLine.tsx`), and a tap on the line opens the question again.
- Yes or no, one of a few choices and "none of these" go on with the tap. Everything else goes on with the button or Enter.
- The step is saved after its last question, in one request as before. Lists, rare questions and side actions appear with the last question.
- A step seen before, or opened for one question, only asks what is required and missing.
- Helpers (distance, days, calendar) stay folded away below the question they fill in.
- The first page (`pages/Start.tsx`) works the same way with the same parts. The case is created with its last button.
- The wage certificate stays whole, because it is copied line by line. Picture walls and tiles stay whole as well.

## 3. Tips

`tips:` in the German texts, per topic or question: at most 140 characters, factual, with a citation, no promise of an
amount. Amounts shown in a tip come from the rule files (placeholder `{param:employment.employee_lump_sum}`), never from
the text. One tip per step at most. After the last step comes the page with the saving
tips ([e5a](e5a-saving-tips.md)).

## 4. Batzi

A small mark beside tips and in the assistant panel, not a character (see `design.md`). It blinks and glances, without
movement under `prefers-reduced-motion`.

## 5. Assistant

Panel "Frag Batzi", reachable from every step, knows which question is open.

- `POST /api/assistant/stream` `{year, assessment_id?, question_key?, node?, message, history}` answers with one JSON object
  per line: `text`, `notice`, `restart` (what was shown so far is withdrawn), `passages`, `sources`, `step`, `proposal`,
  `done`. `POST /api/assistant` returns the same in one piece.
- Without a model `assist/answers.py` recognises questions about the own case (what is missing, deadline, result, how an
  amount came about) and otherwise shows the best passages of `assist/knowledge.py` (BM25 with compounds over questions,
  topics, explanations, form lines, statutory values, refusals and `tipps/`). Unchecked tips appear only as "worth
  checking" with their source, without amounts.
- With a model: tools in `assist/tools.py`, at most six rounds. Models that refuse tools get the passages and the overview
  in the prompt. `assist/amounts.py` removes every number that no tool result or passage contains.
- Settings: page `/assistent`, `assist/settings.py`, `assist/providers.py`. Variables and limits: `README.md`.
- Data protection as in ADR-0007, `assist/privacy.py` and `assist/case.py`: local models see the case, cloud models after a
  yes and with placeholders, special categories after a second yes. Sums that would give such an answer away are hidden too.
- Chat history (`assist/history.py`): `done` carries the answer as a `turn` with a server signature over the random id
  of the case, the access of the writer (case data, special categories, masked) and the text. A model only gets turns whose
  writer saw nothing it may not see itself; unsigned or changed ones are dropped.
- The model explains; it never writes facts and never computes the tax. "What if" is computed by the engine and stored
  nowhere. A proposed answer is a card; only the click stores it, checked by the catalogue. Its text is rendered as plain
  text. Tax advice for the individual case is declined with a pointer to an adviser (ADR-0006).

## 6. Derivation

`GET /api/assessments/{id}/derivation/{node}` takes `context` besides `entity`: the engine computes some nodes more than
once, for the assessment and for the surcharges. Steps and inputs carry their context; the interface shows `assessment`
unless a line belongs to another one. Parameters come as `{key, text, citation, checked}`.
