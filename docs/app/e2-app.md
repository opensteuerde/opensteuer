# E2 – application: capture, interview, form view

Goal of E2: a 2026 return can be entered in the app and typed into Mein ELSTER. E2 is cut into
three parts so that each run stays small:

| Part | Content | Depends on |
|---|---|---|
| **E2a** | Backend `pakete/app`: households, assessments, facts with origin, calculation, question catalogue, case export/import | E1 |
| **E2b** | Web app `web/`: start check, interview pages, live result, "Why?" page, form view | E2a |
| **E2c** | Field registry generator (local, from the ERiC yearly documentation; output not published, ADR-0004) | E2b form view |

The ERiC check service follows only once the manufacturer ID is granted (ADR-0005).

## E2a – backend

### Storage

- SQLAlchemy 2 with **SQLite** for self-hosting and tests (one file per installation). Postgres with RLS is the
  SaaS target, and the code must not use SQLite-only features so that the switch is a
  configuration change. This deviation is on purpose: self-hosting comes first for joint
  filing, and the first users run it alone.
- Tables: `household`, `assessment` (year, filing, label), `entity` (taxpayer, child, source with stable id and
  kind), `child_link`, `fact` (**append only**: key, value as JSON string, origin, created_at, created_by,
  `superseded_by`), `claim`, `carryforward`. A changed answer is a new fact row; the old one stays for the audit
  trail. Deleting an answer writes a tombstone row.
- No real data in fixtures or tests (ADR-0002). Values are strings, never floats.

### API (FastAPI, JSON, English paths)

- `POST/GET /households`, `POST/GET /households/{id}/assessments`, `GET/PATCH/DELETE /assessments/{id}`
- `POST /assessments/{id}/entities`, `DELETE /assessments/{id}/entities/{entity_id}` (taxpayer, child, source)
- `PUT /assessments/{id}/facts/{key}` (value, origin default `user`), `DELETE …/facts/{key}`,
  `GET /assessments/{id}/facts` (current values plus history per key)
- `POST /assessments/{id}/changes`: what one interview step stores (`add` entities, `facts` with `null` for
  removal in every origin, `addresses`, `remove` entities, `interview`), checked like the single calls and stored in one
  transaction, all or nothing. Answers with the case and its facts.
- `GET /assessments/{id}/result`: runs `steuerkern.calculate` and returns status, the balance, values, the
  missing keys **as questions** (see below), refusals in German (`refusal-reasons.md`), unchecked parameters
- `GET /assessments/{id}/derivation/{node}?entity=…`: the steps below one node, in plain language where the
  catalogue has texts
- `GET /assessments/{id}/export`, `POST /households/{id}/import`: the case as JSON (the `Assessment` model of
  steuerkern plus labels). This is the open exchange format.
- `GET /catalogue/{year}`: the question catalogue
- Errors as `{"detail": …}` without echoing input values. Pydantic validation errors must not return `input`.
- No authentication in E2a (self-hosting on localhost). The server binds to 127.0.0.1 by default.

### Question catalogue

The interview is driven by data, not code. `pakete/app/src/opensteuer_app/catalogue/base.yaml` (differences per year: `e3i-years.md`) lists every
fact key the engine reads (from `docs/engine/*.md`), each with:

- `key` pattern (e.g. `src.{source}.gross_wage`), `type` (amount, number, yes_no, text, date, choice with
  options), `section` (e.g. `work`, `family`, `home`, `health`, `pension`, `capital`, `other`), `entity`
  (taxpayer, child, source, link, household), `required` (bool or condition on other facts),
  `default` (only where the law gives one; same as the engine)
- German UI texts in a separate i18n file `catalogue/de/base.yaml`: `question`, `help` (one or two plain
  sentences, no jargon without explanation), `where_to_find` (e.g. "Lohnsteuerbescheinigung, Feld Bruttoarbeitslohn"),
  `form` (the annex and line label the value belongs to in Mein ELSTER, as text; exact field IDs come with E2c)
- Node texts for the "Why?" page: `nodes.<name>.label` and a one-sentence explanation.

A test checks that every fact key the engine can ask for (collected from the engine's missing keys over the
synthetic cases and from the spec tables) has a catalogue entry and German texts, and that every catalogue key
is used by the engine.

### "Can I do this here?" (start check)

`POST /precheck` takes about 10 yes/no answers (self-employed with partnership share? foreign income?
rental income? civil-servant pension? …) and returns either "supported" or the list of reasons why not, taken
from the engine's NotSupported cases. This follows the Steuerlotse eligibility flow (MIT, idea only). The questions and reasons live in the catalogue.

### Tests and CI

- pytest with FastAPI `TestClient`, SQLite in a tmp path: CRUD, append-only history, export→import round trip
  gives the same result, a synthetic family from `steuerkern` tests reproduced via the API, missing keys come
  back as catalogue questions, the 422 handler does not echo input.
- `scripts/ci.sh` gets a stage for the app tests. The money rules (`pruefe-geld.py`) apply to `pakete/app`
  too.

### Deviations in the E2a implementation

- Catalogue exists for 2026 only (98 keys, 38 node texts, 10 start check questions); the 2025 rules are still
  being completed. `GET /catalogue` lists the available years.
- Extra endpoints beyond the list above: `GET /catalogue`, `PUT/DELETE /assessments/{id}/claims/{kind}`,
  `PUT /assessments/{id}/carryforwards`. Entity ids must match `[a-z0-9][a-z0-9-]{0,39}`.
- The completeness test collects engine keys by parsing the node sources plus a static list for keys built from
  variables, instead of running synthetic cases.
- Run with `opensteuer-app serve [--host 127.0.0.1] [--port 8000] [--database URL]`; the database defaults to
  `sqlite:///opensteuer.db` or `OPENSTEUER_DATABASE`. The OpenAPI docs pages are switched off.
- `/export` is a raw dump of the stored rows and is not validated as an `Assessment`, so work in progress (for
  example a joint filing with one taxpayer so far) can be saved; import accepts such a dump and checks the
  entities, facts, claims (kind from `steuerkern.model.CLAIM_KINDS`) and carry-forwards row by row.
  `/result` answers 409 until the taxpayers are complete.
- Deleting an entity that claims or carry-forwards refer to answers 409.
- The Host header is checked (`TrustedHostMiddleware`: localhost, 127.0.0.1, [::1], testserver, plus
  `--allowed-host`); `serve` warns on stderr for a non-loopback host. Current fact rows have a partial unique
  index.

### Open points

- The Lohnsteuerbescheinigung texts name the field as printed on the certificate; line numbers are to be
  added after checking the 2026 sample.

## E2b – web interface

UI rules (16.12.2026): Tailwind; quiet and dense like Attio; no template look (no filler headlines, no
placeholder cards, no illustrations, no gamification, no emoji); understandable without tax knowledge;
complex flows on their own page, not in a side panel; WCAG 2.2 AA with axe-core in CI. Code and identifiers in
English, all visible text German (du-Form), from one text module `web/src/texts.ts` or the catalogue.

E2b is cut into two runs: **E2b-1** (scaffold, start check, people, interview, live result) and **E2b-2**
("Why?" page, form view, export/import, end-to-end tests with axe in CI).

### Stack

Same versions as kontor `apps/web` (read only, do not change kontor): pnpm workspace at the repo root
(`pnpm-workspace.yaml`, package `web/`), Node ≥ 24, Vite, React 19, react-router, @tanstack/react-query,
Tailwind 4 (`@tailwindcss/vite`), TypeScript strict, vitest + Testing Library, Playwright with
`@axe-core/playwright`. Exact versions pinned, lockfile committed. No UI kit, no icon font; at most a small
inline SVG set. Font: see `design.md`.

### Money and numbers in the browser

Money never becomes a JS `number`. The API sends and accepts decimal strings ("1234.50"). `web/src/money.ts`
parses German input ("1.234,50", "1234,5", "1234") into a canonical string with string operations only and
formats canonical strings for display ("1.234,50 €"). Unit tests cover thousands separators, negative values,
too many decimals (rejected, not rounded), empty input.

### Backend additions (in `pakete/app`, small)

- `serve --web <dir>`: serves the built SPA at `/` and the API under `/api` from the same process (one port,
  needed for `share preview`). Without `--web`, behaviour stays as in E2a. In dev, Vite proxies `/api` to
  127.0.0.1:8000.
- Interview state per assessment (which sections the user said apply, which are finished) as a JSON column
  `interview` via `PATCH /assessments/{id}` — UI state only, never read by the engine, part of export/import.
- Section gate texts in `catalogue/de/base.yaml` under `sections.<section>`: `title`, `gate` (one yes/no
  question, e.g. "Hattest du 2026 Zinsen, Dividenden oder Fondserträge?"), `intro` (one sentence).
- `GET /assessments/{id}/result` additionally returns, per missing question, the section, so the UI can link
  to the page where it is asked.

### Pages (routes in German, they are visible in the address bar)

1. `/` – list of cases (household, year, status, balance) and "Neuer Fall". Empty state is one sentence and
   one button, nothing else.
2. `/pruefen` – start check "Kann ich das hier machen?": the precheck questions on one page, answer →
   either "Das kannst du hier machen" with a button to create the case, or the reasons in plain language and a
   sentence that a tax adviser or Lohnsteuerhilfeverein can help. No case is created before that.
3. `/fall/:id/personen` – filing (single/joint, chosen in plain words), taxpayers, children, link of each child
   to each parent, income sources per taxpayer (Arbeitgeber, Gewerbe, Rente). Add/remove with confirmation;
   delete errors from the API (409) shown as text next to the item.
4. `/fall/:id/:section` – one page per section (work, family, home, health, pension, capital, other) and,
   inside it, one block per entity (each employer, each child). First the gate question; if "no", the section
   is done. Questions show `question`, `help` behind a "Was ist das?" toggle, `where_to_find` as a muted line.
   Optional questions with defaults are grouped under "Weitere Angaben" (collapsed). Answers save on blur with a
   quiet "gespeichert" state; validation messages under the field in plain German.
5. Navigation: a left column with the sections and their state (offen / erledigt / betrifft mich nicht), the
   current result at the top of every case page: "Voraussichtliche Erstattung 1.234,50 €" or "Nachzahlung",
   "Noch 3 Angaben offen" (link to the first one), or "Dein Fall ist hier nicht berechenbar" with the reason.
   PLACEHOLDER status shows the result marked as "vorläufig, weil geschätzte Angaben enthalten sind".
6. `/fall/:id/warum/:node` (E2b-2) – the "Why?" chain as its own page: node label, value, one-sentence
   explanation, the inputs below it as links to their own "Why?" page, facts with origin and a link to the
   question. Unchecked parameters are marked "Wert noch nicht am Gesetz geprüft".
7. `/fall/:id/formular` (E2b-2) – form view for typing into Mein ELSTER: grouped by the catalogue `form` text
   (annex, then label), each value with a copy button. A note states that exact line numbers follow with E2c.
8. Export/import (E2b-2): download the case as JSON from the case page; import on `/`.

### Design

Light theme only in E2b. Neutral greys, one accent colour, 1 px borders, 13–14 px base text, tabular figures
for amounts, right-aligned amounts. Lists and tables instead of cards. Focus rings visible. Every input has a
label; errors are linked via `aria-describedby`. Layout works from 360 px width (navigation becomes a select).

### Tests and CI

- vitest: money parsing/formatting, required-condition evaluation, text module completeness (every catalogue
  key has a German question).
- Playwright (E2b-2, Chromium): starts the backend with a temporary SQLite file and the built SPA; walks the
  start check, creates a synthetic single employee case, answers the questions, checks the balance against
  the engine value of the same case from `pakete/app/tests`, opens "Why?" and the form view; axe-core on every
  page with zero violations.
- `scripts/ci.sh` gets web stages (install with frozen lockfile, typecheck, lint, vitest, build; Playwright in
  E2b-2). A web stage that finds no tests fails.
- Screenshots for review come from Playwright, stored outside the repo.

### Not in E2b

Tips (E4), notice check (E5), sending (E6), AI assistant (E7), login and multiple users (with the hosted
variant), dark mode, mobile app.

## E2c – field registry generator

Specified when E2b is merged.
