# Rules for working on this code

For people and coding agents. Overview: `docs/ARCHITECTURE.md`. Decisions: `docs/adr/`.

## Language

Identifiers, file names, comments, commits and documents are English. Existing German names (`geld.py`, `tarif.py`,
`regeln.py`, `docs/ABDECKUNG.md`) stay until a separate rename. Texts in the app are German: `docs/app/plain-language.md`.

## Code

- Python 3.12 or newer, uv workspace. A new dependency needs a reason and a lower bound.
- **Money only through `steuerkern.geld`**: `Decimal`/`Euro`, rounding as a statement with its section of the law
  (`ab_euro(...)`). No `float`, no `round()`, no `Decimal(<float>)`; `scripts/pruefe-geld.py` checks this.
- **Every figure from the law stands in `regeln/**`** with `fundstelle` (source) and `geprueft` (reviewed), never in the code.
  `geprueft: true` only if the primary source was read (`regeln/QUELLE.md`).
- **Year lock**: a year without `regeln/<year>/` is not calculated (`RegelJahrFehlt`), never silently with the year before.
- Calculation logic lives in nodes (`@node` in `steuerkern/nodes/`, see `docs/engine/`): pure functions, citation in the
  decorator, inputs only through `Calc` (facts, other nodes, parameters).
- Never a silently wrong amount. What cannot be calculated raises `NotSupported` with a reason in
  `catalogue/de/refusals.yaml`.
- Names of providers of models and speech stand only in the file of their adapter.
- New files carry no licence header; `REUSE.toml` assigns the licence (ADR-0004).
- No Prettier run over the web code: it is formatted by hand.

## Data

No real personal data in code, tests, fixtures, commits, logs or issues (ADR-0002). Invented cases, `example.org`.
Code of others only as described in `CONTRIBUTING.md`.

## Checks

`scripts/ci.sh` is the only truth (ruff, pytest, money, placeholders, schemas, REUSE, types, vitest, build, Playwright). A stage
without tests does not count as green. No placeholders (open to-dos, `pytest.skip`, empty tests). If a test fails, correct the code, not the
expectation. `tipps/schema.json` is not loosened; known deviations stand in `tipps/schema-abweichungen.txt`.

## Commits

English. A short subject, the reason in the text. No notes on tools that wrote the code, no `Co-Authored-By` lines for them.
