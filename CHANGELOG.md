# Changelog

Versions follow [semantic versioning](https://semver.org). Tax rules have a version of their own (date) and can be renewed
without a new program.

## 0.1.0 (not released yet)

First public version, for testing.

- Income tax for the years 2023 to 2026 with a derivation for every amount. Covered cases: `docs/ABDECKUNG.md`
- The whole year on one page, then one question per screen in plain German, with explanations, tips and pictures
- A receipt of what the own expenses brought
- Reading wage and bank certificates (PDF, photo), calendars and crypto exports
- Business trips in one sentence or a few taps, company car, way to work
- All lines of the forms for Mein ELSTER, a PDF for paper, comparison with the tax notice
- Several people and years, taking over from the year before
- Optional assistant and conversation by voice with an own key, an own server or the model of the device
- `opensteuer-app mcp`: your own AI assistant (Claude, Copilot, Cursor and others) fills in the return with you. A
  page connects it in three steps, and there is a plugin for Claude Code and Codex
- `opensteuer-app mcp-public`: the tax knowledge as a server for other assistants, without any case
- The built-in help splits a question into its subjects, works out the figures in it and names the law behind them
- Editions: Docker, browser only, iPhone, iPad and Mac
- Signed updates of the tax rules
