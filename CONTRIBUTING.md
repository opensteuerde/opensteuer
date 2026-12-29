# Contributing

German or English, both are fine. Schreib gern auf Deutsch.

## Never post real tax data

No names, tax numbers, IBANs, real amounts, notices or screenshots of your own case. Not in issues, not in pull requests,
not in test files. Rebuild the problem with invented, round amounts. If you posted something by mistake, delete the
issue or ask us to: editing keeps the old text visible.

## Without code

- **A wrong amount:** tax year, invented answers, what you expected and why (law, official calculator, notice).
- **A question nobody understands:** copy the question and say what you thought it meant.
- **A missing case or tip:** what it is and where the law or the form says so.

## Set up

Needs [uv](https://docs.astral.sh/uv/), Node 24, pnpm.

```sh
pnpm install --frozen-lockfile
uv sync --all-packages --all-extras --all-groups
uv run opensteuer-app serve                 # API on port 8000
pnpm --dir web dev                          # page on port 5173
(cd web && pnpm exec playwright install chromium)   # once, for the browser tests
```

`scripts/ci.sh` runs every check and has to be green. Single groups run faster:
`scripts/ci.sh statisch|bmf|kern|app1|app2|app3|web`. The browser edition has its own tests: `pnpm --dir web build:browser`,
then `pnpm --dir web e2e:browser`.

Rules for the code are in [AGENTS.md](AGENTS.md), for people and for coding agents alike. The most important ones:

- Every figure from the law stands in `regeln/<year>/` with its source, never in the code.
- `geprueft: true` only if you read the official text yourself.
- Never a silently wrong amount: refuse a case instead of guessing.
- Texts in the app follow [docs/app/plain-language.md](docs/app/plain-language.md).
- A failing test means the code is wrong until shown otherwise.

Large changes: open an issue first, so nobody works in vain.

## Code of others

Only with a compatible licence, a line `Ported from <project> (<licence>), <file>` at the top and an entry in
[THIRD_PARTY.md](THIRD_PARTY.md). In `pakete/steuerkern` only MIT, BSD, Apache-2.0, ISC and CC0; elsewhere also LGPL,
MPL-2.0, GPL-3.0 and AGPL-3.0 after asking. Never EPL-1.0, GPL-2.0-only, non-commercial licences or code without a licence.
Nothing from ERiC and its documentation.

## Rights in your contribution

- **Code** (all but `tipps/` and `regeln/`): the agreement in [docs/CLA.md](docs/CLA.md). You keep your rights and give QAD Soft
  a simple right of use, also under other licences. The App Store needs that, see [ADR-0004](docs/adr/0004-licences.md). Accept
  it once with the box in your pull request.
- **Tips and rule files**: the [Developer Certificate of Origin](https://developercertificate.org/). Sign off each commit with
  `git commit -s`.

Code may move between parts with different licences only if the agreement covers all of it.
