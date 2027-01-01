# Public site and hosted instance

Two parts, kept apart on purpose:

| | Address | Content |
|---|---|---|
| Site | `opensteuer.de` | Start page, guides, pages about the program, imprint, privacy notice. Static HTML, no API, nothing is sent, no cookies, no analytics. |
| App | `app.opensteuer.de` | The normal container image. Every request passes a sign-in (Keycloak) first; accounts are created by the operator, there is no registration. |

## Building the site

```
OPENSTEUER_OPERATOR=/path/to/operator.json pnpm --dir web build:site   # web/dist-site
```

The operator file fills the imprint and the privacy notice. It stays outside the repository, so that a fork never publishes
under somebody else's name; the build stops without it.

| Field | |
|---|---|
| `name`, `owner`, `street`, `city`, `country`, `email`, `url` | Required |
| `launched` | `true` opens the site: start buttons, guides and the pages about the program. Without it there is only the start page with "Bald online", imprint and privacy notice |
| `app` | Where the program runs in the browser. Required with `launched` |
| `testers` | `{ model, speech }`: who gets the questions of invited testers. Adds their part to the privacy notice |
| `source`, `store` | Repository and App Store page. Without them the site mentions neither |

Examples: `web/site/operator.example.json` (before the start), `web/site/operator.launched.example.json`.

The pages are written as HTML at build time (`web/src/site/pages.tsx`). Only the start page runs in the browser; the guides
with a calculator load a script of 2 KB and show their example without it.

## Content

| What | Where |
|---|---|
| Guides | `web/src/site/guides-work.ts`, `guides-life.ts`; shelves of the overview in `guides.ts` |
| Pages for groups of people | `web/src/site/groups.ts`, under `/steuererklaerung/` |
| Pages for a year, a way to file, missed years, and the page above them | `web/src/site/ways.ts` |
| Pages about the program | `web/src/site/info.ts`; the one about open source appears with `source` |
| Charts of the start page | `web/src/landing/Worth.tsx` with `worth.json` (engine) and `statistics.json` (Federal Statistical Office, typed by hand with its source) |
| Calculators | `calculators.ts` (arithmetic), `Calculator.tsx` (form), `page.ts` (script) |
| Figures | `web/src/site/figures.json` and `web/src/landing/worth.json`, written by `scripts/site-figures.py` from the rule files and the engine |
| Structured data, llms.txt | `structured.ts`, `llms.ts` |
| Pictures for shared links, icons | `web/site/static`, drawn by `node site/pictures.mjs` from a launched build |

**No figure is typed into a text.** A text names it, `{employment.home_office_daily_rate}`, and `figures.ts` puts it in. A
name without a year only works for a figure that is the same in 2025 and 2026. `site.test.tsx` fails on a typed one,
the build and `test_site_figures.py` fail when `figures.json` is older than the rules. New rules of a year: run
`uv run python scripts/site-figures.py`, read the pages that changed and set `checked` of each guide to that day.

**One question, one page.** Before writing a page, look at which one already answers the question:

| Searched for | Page |
|---|---|
| Steuererklärung kostenlos | `/` |
| Steuererklärung machen | `/steuererklaerung/` |
| Steuererklärung 2025, 2026 | `/steuererklaerung/2025/`, `/2026/`; each asks first which year is meant |
| online, selber machen | `/steuererklaerung/online/` |
| freiwillig, rückwirkend, nachholen | `/steuererklaerung/nachholen/` |
| Frist | `/ratgeber/abgabefristen/` |
| ELSTER ausfüllen, ohne ELSTER | `/ratgeber/elster-steuererklaerung/`, `/steuererklaerung/ohne-elster/` |
| App | `/apps/` |
| Open Source | `/open-source/` |
| Rente, Homeoffice | the guides; they have no second page for the group |

A page for a group needs deductions, questions and a worked example of its own. The rule itself stays in the guide and is linked.

Line numbers of the forms are those of 2025, the newest forms that were read; the pages say so.

## What the privacy notice relies on

The notice in `web/src/site/legal.tsx` describes this and has to change with it. Once launched it also covers the program in the
browser and the app, as described in [PRIVACY.md](../PRIVACY.md) and [e6](../app/e6-native-app.md):

- no cookies, no storage in the browser, no analytics, no request to other hosts
- access logs of the reverse proxy: rotated weekly, gone after five weeks; error logs after eleven weeks
- CrowdSec on the reverse proxy reports detected attacks to CrowdSec SAS
