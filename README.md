# opensteuer

A free program for the German income tax return. It runs in your browser or on your own computer.

**[Start right away: app.opensteuer.de](https://app.opensteuer.de)**, no account needed. Your entries stay in your browser.

[Deutsch](README.de.md) · [Install](#install) · [What it covers](docs/ABDECKUNG.md) · [Contribute](CONTRIBUTING.md)

![Four screens: tiles to tick what applies, the wage certificate read from a photo, the way to work, the refund](docs/images/overview.png)

Most German tax returns are not that hard. The hard part is knowing what belongs in which field, and the forms do not tell
you. opensteuer asks about things you can answer instead: how far it is to work, whom you paid for repairs. It calculates your
tax from that and shows which value goes into which line of Mein ELSTER, the website of the tax offices. The interface is in
German.

> **This is a test version.** Nobody outside the project has checked the calculation yet. Compare the result with the one Mein
> ELSTER shows before you file. The program does not replace a tax adviser.

## What works

You can prepare returns for 2023 to 2026. Wages, children, pensions, rent, shares and crypto are covered, so is self-employment
with cash accounting, and many cases with income from abroad. [docs/ABDECKUNG.md](docs/ABDECKUNG.md) has the full list and says
what is missing. If the program cannot calculate a case, it says so and shows no result.

You can photograph the wage tax certificate or upload the PDF, and the tax certificate of your bank as well. Every amount opens
into the entries it comes from and the section of the law. Next year you take over whatever has not changed.

A language model can answer questions if you want one. It is off at first. You decide whether it runs on your own device or
whether you enter a key for OpenAI, Anthropic or IONOS.

opensteuer cannot file the return yet. You do that with your own ELSTER account, or on paper if you are allowed to.

## Install

### Docker

```sh
git clone https://github.com/opensteuerde/opensteuer opensteuer && cd opensteuer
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

With Docker or from source, your own AI assistant (Claude, Copilot, Cursor and others) can fill in the return together with
you: [setup](docs/app/e9-assistants.md).

## Your data

Your entries are in one file on your computer, or in the browser or app you use. We do not get them, and we do not measure how
you use the program. It goes online only for things that need it, such as calculating the way to work when you ask for that.
There is no copy on our side, so backups are up to you: "Als Datei sichern" in the app, or a copy of the database.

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

The most useful thing you can do is enter your last return again and compare it with the tax notice. If something differs, or a
question makes no sense to you, open an issue. **Use invented numbers, never your real ones.** Code is welcome too, see
[CONTRIBUTING.md](CONTRIBUTING.md). Report security problems [here](SECURITY.md).

## Licence

App and calculation: [AGPL-3.0-or-later](LICENSES/AGPL-3.0-or-later.txt) with a [permission for ERiC](ERIC-AUSNAHME.md).
Rule files: CC0-1.0. Tips: CC-BY-SA-4.0. Material of others: [THIRD_PARTY.md](THIRD_PARTY.md).

opensteuer is made by QAD Soft. It has no connection with ELSTER or the tax administration.
