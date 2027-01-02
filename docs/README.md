# Documents

Start with [ARCHITECTURE.md](ARCHITECTURE.md). The names of the specifications (E1a, E2d ...) are the stages in which they were
built; each describes how its part works today, with the open points at the end.

| | |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | The parts and where to change what |
| [PRIVACY.md](PRIVACY.md) | What leaves the device |
| [ASSISTANTS.md](ASSISTANTS.md) | Connecting Claude, Cursor, Codex and others |
| [ABDECKUNG.md](ABDECKUNG.md) | Which lines of which forms are covered (German) |
| [adr/](adr/README.md) | Decisions |
| [product/public-site.md](product/public-site.md) | Website and hosted instance |
| [product/assistant-directories.md](product/assistant-directories.md) | Texts for the directories of OpenAI and Anthropic |
| [CLA.md](CLA.md) | Agreement for code contributions (German) |

## App and user interface

- [Design direction (22.12.2026)](app/design.md)
- [E2 – application: capture, interview, form view](app/e2-app.md)
- [E2c – official form lines](app/e2c-form-lines.md)
- [E2d – guided flow, tips, assistant](app/e2d-guided-flow.md)
- [E3i – tax years in the app](app/e3i-years.md)
- [E4a: reading the wage tax certificate](app/e4a-certificate-import.md)
- [E4b: working out the way to work](app/e4b-commute-helper.md)
- [E4c: days from a calendar](app/e4c-calendar-import.md)
- [E4d: business trips one by one](app/e4d-trips.md)
- [People, their years, and taking over last year](app/e4p-persons-and-years.md)
- [E5a: crypto from files](app/e5a-crypto-import.md)
- [E5a Picture walls: assisted inputs](app/e5a-picture-walls.md)
- [E5a: Saving tips](app/e5a-saving-tips.md)
- [E5b New rules without a new program ("Aktualisieren")](app/e5b-rule-updates.md)
- [E5c Install at home](app/e5c-home-install.md)
- [E5d: the way to the tax office](app/e5d-filing.md)
- [E5e Browser edition](app/e5e-browser-edition.md)
- [Assistant "Frag Batzi"](app/e5f-assistant.md)
- [E5h: answering by voice](app/e5h-voice.md)
- [E6 Native app for iPhone, iPad and Mac](app/e6-native-app.md)
- [E6a: reading the tax certificate of a bank](app/e6a-bank-certificate.md)
- [E6a: "Einfach erklärt", the page "Begriffe" and the disclaimer](app/e6a-explanations.md)
- [E6b: Batzi answers with the language model of the device](app/e6b-on-device-model.md)
- [Answer blocks](app/e7-answer-blocks.md)
- [One page for the whole year, and what the answers brought](app/e8-rewards.md)
- [Your own AI assistant fills in the return (MCP)](app/e9-assistants.md)
- [E10: the law library](app/e10-law-library.md)
- [Plain language](app/plain-language.md)
- [Refusal reasons](app/refusal-reasons.md)

## Calculation

- [E1a – employees with family, VZ 2026](engine/e1a-employees.md)
- [E1b part A: 2025 rules, business income and calibration](engine/e1b-business-and-calibration.md)
- [E1c – loss deduction and carry-forwards, VZ 2026](engine/e1c-carryforwards.md)
- [E3b-2 – small deductions and the energy efficiency reduction, VZ 2025 and 2026](engine/e3b-deductions.md)
- [E3b-1 – structured work expenses of employees (Anlage N), VZ 2025 and 2026](engine/e3b-work-expenses.md)
- [E3c – family status, separate assessment and allowance transfers, VZ 2025 and 2026](engine/e3c-family.md)
- [E3d: pensions, pension-like benefits, civil servants and Riester](engine/e3d-pensions.md)
- [E3e: five-year rule and capital income in detail](engine/e3e-extraordinary-and-capital.md)
- [E3f: rental income (§ 21 EStG)](engine/e3f-rental.md)
- [E3g: profit determination, investment deduction, business disposal, volunteer allowances](engine/e3g-business.md)
- [E3h: foreign income, residence abroad and country groups](engine/e3h-foreign.md)
- [E3i-2: rules of earlier years](engine/e3i-years.md)
- [E3j: smaller gaps for private persons](engine/e3j-small-gaps.md)
- [E3k: business cars, flat expense rates and business leftovers](engine/e3k-business-leftovers.md)
- [E3l: agriculture, forestry and rare reductions](engine/e3l-agriculture.md)
- [E3m: insurance and provision](engine/e3m-insurance.md)
- [E3n: burdens, adult children, donations abroad](engine/e3n-burdens-children.md)
- [E3o: remaining lines of the employment annexes](engine/e3o-employment.md)
- [E3p: foreign pensions, pension costs, maintenance received, rest of capital income](engine/e3p-pensions-other.md)
- [E3q: partnerships, sales of shares, business leftovers](engine/e3q-participations.md)
- [E3r: maintenance limit and foreign leftovers](engine/e3r-foreign-church.md)
- [E4c: answers a lay person can give](engine/e4c-lay-answers.md)
- [E4e: company car of an employee](engine/e4e-company-car.md)
- [E5a: private sales of crypto assets, computed from single movements](engine/e5a-crypto.md)
