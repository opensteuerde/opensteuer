# opensteuer

**The German income tax return, one question at a time. Free, open source, and your data stays on your device.**

[Deutsch](README.de.md) · [Install](#install) · [What it covers](docs/ABDECKUNG.md) · [Contribute](CONTRIBUTING.md)

![Four screens: tiles to tick what applies, the wage certificate read from a photo, the way to work, the refund](docs/images/overview.png)

opensteuer asks in plain German, calculates while you answer and shows where every amount comes from. In the end you get
all lines of the official forms, ready for Mein ELSTER or for paper.

> **Not finished.** This is a test version. It can contain errors, does not replace a tax adviser, and nobody
> independent has audited it. Check every value before you file.

## What it does

- **Tax years 2023 to 2026**: employees, families, pensions, capital income, rent, business, crypto, foreign income
- **Shows its work**: every amount opens into its inputs and the section of the law
- **Never guesses**: a case it cannot calculate is named and gives no amount
- **Reads papers for you**: wage certificate and bank certificate as PDF or photo, calendar, crypto exports
- **Finds deductions**: more than 100 tips with condition and source
- **Next year is quicker**: takes over what stays the same
- **An assistant if you want one**: on your device, on your own server or with your own API key. Off by default

What it does not do: send anything to the tax office. You file with your own ELSTER access, or on paper if you may.

## Install

### Docker

```sh
git clone <address of this repository> opensteuer && cd opensteuer
docker compose up -d
```

Open <http://localhost:8000> and choose a password. Backup, updates, other devices at home:
[docs/app/e5c-home-install.md](docs/app/e5c-home-install.md).

### From source

Needs [uv](https://docs.astral.sh/uv/), Node 24 and pnpm. `tesseract-ocr` with `tesseract-ocr-deu` is optional and reads photos.

```sh
pnpm install --frozen-lockfile
pnpm --dir web build
uv run opensteuer-app serve --web web/dist --database sqlite:///opensteuer.db
```

### Other editions

| Edition | What it is |
|---|---|
| [Browser](docs/app/e5e-browser-edition.md) | Static files. The whole program runs and stores in the browser |
| [iPhone, iPad, Mac](docs/app/e6-native-app.md) | Native app, build it with Xcode |

## Your data

- Everything lies in one file on your computer, or in the browser or app you use. There is no account and no analytics.
- The program goes online only when you ask it to: way to work, new tax rules, a language model or speech service you set up.
- Backups are up to you: "Fall als Datei speichern" in the app, or the whole database.

What leaves the device, and when: [docs/PRIVACY.md](docs/PRIVACY.md).

## How it is built

| Part | Where |
|---|---|
| Calculation (Python) | [`pakete/steuerkern`](pakete/steuerkern) |
| Figures from the law, by year | [`regeln/`](regeln) |
| Tips | [`tipps/`](tipps) |
| Server and questions (FastAPI, SQLite) | [`pakete/app`](pakete/app) |
| User interface (React) | [`web/`](web) |
| App for iOS and macOS (Swift) | [`native/`](native) |

More in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). All documents: [docs/](docs/README.md).

**How the calculation is checked:** the tariff against 908 recorded answers of the calculator of the Federal Ministry of
Finance, the rest with invented cases for every rule and official examples. Every figure carries its source, and
`geprueft: true` only stands where somebody read the official text.

## Contribute

You do not need to write code. A wrong amount, a question nobody understands or a missing case helps just as much:
[CONTRIBUTING.md](CONTRIBUTING.md). **Never post real tax data.** Security problems go [here](SECURITY.md).

## Licence

App and calculation: [AGPL-3.0-or-later](LICENSES/AGPL-3.0-or-later.txt) with a [permission for ERiC](ERIC-AUSNAHME.md).
Rule files: CC0-1.0. Tips: CC-BY-SA-4.0. Material of others: [THIRD_PARTY.md](THIRD_PARTY.md).

opensteuer is a project of QAD Soft. It is not connected with ELSTER or the tax administration.
