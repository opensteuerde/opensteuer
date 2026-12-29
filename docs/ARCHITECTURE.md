# Architecture

One calculation in Python, one user interface in React, several ways to run them.

```
regeln/<year>/*.yaml ──► steuerkern ──► app (FastAPI, SQLite) ──► web (React)
 figures from the law     calculation    questions, forms, tips      screens
```

| Edition | How the parts run |
|---|---|
| Docker, from source | The server answers the page over HTTP |
| Browser | The same Python runs in a worker with Pyodide, the database lies in IndexedDB |
| iOS, macOS | The browser edition in a window, plus reading photos, calendar and the model of the device in Swift |

So there is one implementation of the tax law. `scripts/browser-compare.py` checks that both ways give the same result.

## The parts

**`regeln/`** Allowances, rates and limits by year, each with source and review state, checked by JSON schema. How to read and
review them: [`regeln/QUELLE.md`](../regeln/QUELLE.md).

**`pakete/steuerkern`** A graph of small functions in `nodes/`. A node reads facts, other nodes and parameters only through `Calc`, which
records them for the derivation. Unknown cases raise `NotSupported`. Design: [ADR-0001](adr/0001-calculation-kernel.md), law and
nodes: [`engine/`](engine).

**`pakete/app`** Keeps cases as facts (key, value, origin) and knows nothing about tax formulas. The questions, form lines and
reasons for refusals are YAML in `src/opensteuer_app/catalogue/`. Uploaded files are read in a separate process without
network and with limits (`document_worker.py`, `calendar_worker.py`). The assistant is in `assist/`.

**`web/`** The order of the questions is in `src/plan.ts`, one step on the screen in `src/flow/`, texts in the `texts.ts` of each folder. How it
looks: [app/design.md](app/design.md). How it speaks: [app/plain-language.md](app/plain-language.md).

**`native/`** The window, the vault and the bridge: [app/e6-native-app.md](app/e6-native-app.md).

**`tipps/`** Tips with condition, effect, source and year: [`tipps/SCHEMA.md`](../tipps/SCHEMA.md).

## German names

Tax terms often have no exact English word, so some older modules have German names (`geld` money, `regeln` rules, `tarif` tariff,
`pakete` packages, `tipps` tips). New code uses English names.

## Common changes

| I want to | Start here |
|---|---|
| Correct a figure | `regeln/<year>/`, then `scripts/ci.sh statisch kern` |
| Reword a question | `pakete/app/src/opensteuer_app/catalogue/de/base.yaml` |
| Calculate a new case | a node in `steuerkern/nodes/`, its questions in the catalogue, its lines in `catalogue/forms/` |
| Add a tax year | a folder in `regeln/` and a file in `catalogue/forms/`: [engine/e3i-years.md](engine/e3i-years.md) |
| Add a provider for speech | one file in `assist/speech_providers/` and `web/src/voice/providers/`: [app/e5h-voice.md](app/e5h-voice.md) |
