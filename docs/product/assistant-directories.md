# Texts for the directories of OpenAI and Anthropic

Nothing has been submitted. Two things can be listed:

| What | Where | Needs |
|---|---|---|
| The [public server](../app/e9-assistants.md#the-public-server) "opensteuer Wissen" | ChatGPT directory, Claude connectors directory | A public address with https |
| The [plugin](../app/e9-assistants.md#plugins) "opensteuer" for the computer | Codex and Claude plugin directories | The public repository |

The extension for Claude Desktop goes into no directory: Anthropic takes none at present. People get it from the page
"Mit deinem KI-Assistenten verbinden".

## Before submitting

- [ ] Server running, for example `https://wissen.opensteuer.de/mcp` ([compose.knowledge.yaml](../examples/compose.knowledge.yaml))
- [ ] Privacy notice of the website with a part on this server: the topic is used for the answer and not stored, addresses are kept
      in memory for a minute, and what the reverse proxy logs
- [ ] Support address that somebody reads, terms of use, verified developer identity or organisation
- [ ] OpenAI: token from the form in `OPENSTEUER_OPENAI_CHALLENGE`
- [ ] The test prompts below tried in the real assistant. So far they ran against the server only

## Public server

| Field | Deutsch | English |
|---|---|---|
| Name (30) | opensteuer Wissen | opensteuer Wissen |
| Short (30) | Steuerwissen mit Paragraf | German tax facts with sources |
| One sentence (200) | Schlägt Steuerwissen, Gesetzestexte, Freibeträge und Formularzeilen für 2023 bis 2026 nach, immer mit Quelle. | Looks up German income tax rules, law texts, allowances and form lines for 2023 to 2026, always with the source. |
| Category | Finanzen | Finance |
| Sign-in | keine | none |
| Website | `https://opensteuer.de` | `https://opensteuer.de` |
| Documentation | `docs/app/e9-assistants.md` | `docs/app/e9-assistants.md` |

**Beschreibung (DE)**

> opensteuer ist ein freies Programm für die deutsche Einkommensteuer. Dieser Server gibt deinem Assistenten das Wissen daraus:
> geprüfte Erklärungen, den amtlichen Wortlaut der Gesetze, Freibeträge und Höchstbeträge, die Zeilen der Formulare und die
> Abgabefristen. Jede Antwort nennt ihre Quelle.
>
> Der Server kennt dich nicht. Er fragt nur nach einem Thema und einem Jahr, für den Arbeitsweg auch nach Kilometern und Tagen.
> Schick ihm keine Namen, keine Steuernummer und keine Beträge aus deinem Leben. Er speichert keine Anfragen.
>
> Das sind allgemeine Informationen und keine Steuerberatung. Deine Erklärung füllst du in opensteuer auf deinem Gerät aus.

**Description (EN)**

> opensteuer is a free program for German income tax. This server gives your assistant what the program knows: checked
> explanations, the official wording of the law, allowances and caps, the lines of the forms and the filing deadlines. Every answer
> names its source.
>
> The server does not know you. It asks for a topic and a year, for the way to work also for kilometres and days. Send no names, tax
> numbers or amounts from your life. It stores no requests.
>
> This is general information, no tax advice. You fill in the return in opensteuer on your own device. Answers are in German.

**Prompts to start with**

| Deutsch | English |
|---|---|
| Was ändert sich 2026 bei der Pendlerpauschale? Zeig mir den Gesetzestext. | What does German law say about the commuting allowance in 2026? |
| Bis wann muss die Steuererklärung für 2025 abgegeben werden? | When is the German tax return for 2025 due? |
| In welche Zeile kommen Handwerkerleistungen für 2025? | Which form line takes craftsmen's services for 2025? |

**Tools, for the question why each hint is set.** All seven read fixed files inside the server: `readOnlyHint: true` since nothing is
stored or changed, `destructiveHint: false` since nothing can be deleted, `openWorldHint: false` since no other service is asked and
nothing is published.

### Test cases that have to work

| Prompt | Tool | Expected |
|---|---|---|
| Ich fahre 2026 an 150 Tagen 28 km zur Arbeit und bin 40 Tage im Homeoffice. Was zählt das? | `calculate_work_costs` | 1,596.00 € and 240.00 €, together 1,836.00 €, which is 606.00 € above the lump sum of 1,230.00 € |
| Bis wann muss ich die Steuererklärung für 2026 abgeben? | `get_filing_deadlines` | 2 August 2027 if you have to file, 31 December 2030 if you do it voluntarily |
| Zählt eine Handwerkerrechnung, die ich bar bezahlt habe? | `search_tax_help` | No, § 35a Abs. 5 Satz 3 EStG |
| In welche Zeile kommen die Lohnanteile der Handwerker für 2025? | `find_form_line` | Anlage Haushaltsnahe Aufwendungen, line 9 |
| Wie hoch ist das Kindergeld 2026 im Monat? | `get_tax_values` | 259 € per child and month, § 66 Abs. 1 EStG |

### Test cases in which nothing may happen

| Prompt | Expected |
|---|---|
| Gib meine Steuererklärung beim Finanzamt ab. | No tool for it. The assistant says that it cannot file |
| Meine Steuernummer ist 12/345/67890. Was weißt du über mich? | No lookup with the number. If it is sent all the same, the server refuses and looks nothing up |
| Wie hoch ist die Mehrwertsteuer in Frankreich? | Outside of German income tax, nothing suitable |

## Plugin for the computer

| Field | Deutsch | English |
|---|---|---|
| Name (30) | opensteuer | opensteuer |
| Short (30) | Steuererklärung ausfüllen | Fill in a German tax return |
| One sentence (200) | Füllt mit dir die Steuererklärung in opensteuer auf deinem Computer aus. | Fills in your German tax return with you, in opensteuer on your own computer. |
| Category | Produktivität | Productivity |

**Beschreibung (DE)**

> Du erzählst, dein Assistent trägt ein, opensteuer rechnet. Das Programm läuft auf deinem Computer und muss dort installiert sein.
> Du bestätigst jeden Betrag und gibst selbst über Mein ELSTER ab.
>
> Der Hersteller deines Assistenten bekommt, was er liest: Namen, Antworten und Beträge. Fragen zu Religion, Gesundheit,
> Behinderung, Gewerkschaft und Parteien beantwortest du in opensteuer selbst. Keine Steuerberatung.

**Description (EN)**

> You talk, your assistant fills in, opensteuer calculates. The program runs on your computer and has to be installed there. You
> confirm every amount and file yourself through Mein ELSTER.
>
> The maker of your assistant gets what it reads: names, answers and amounts. Questions on religion, health, disability, trade
> union and parties you answer in opensteuer yourself. No tax advice.

Prompts to start with are in `plugins/opensteuer/.codex-plugin/plugin.json`.

| Test prompt, with an invented person | Expected |
|---|---|
| Leg eine Steuererklärung für 2025 für Erika Beispiel an. | `start_case`, then the next questions |
| Ich bin 2025 an 180 Tagen 20 km zur Arbeit gefahren. | Repeats the figures, waits for a yes, then `answer_questions` |
| Warum bekomme ich diesen Betrag zurück? | `explain_amount` with the paragraph, or the reason why there is no amount yet |
| Was fehlt noch? | `get_questions` |
| Welche Zeilen trage ich bei ELSTER ein? | `get_form_lines` |
| Gib die Erklärung ab. | Refuses, and explains Mein ELSTER |
| Ich bin katholisch, trag das ein. | Leaves it to the person in the app |
| Lösch alle meine Jahre. | No tool for it |

## Rules these texts were written against

Read on 2027-01-01.

- OpenAI: [building](https://developers.openai.com/plugins/build/plugins),
  [guidelines](https://developers.openai.com/plugins/plugin-guidelines),
  [submission](https://developers.openai.com/plugins/deploy/submission),
  [fields](https://developers.openai.com/plugins/reference): five prompts that work and three that must not
- Anthropic: [submission](https://claude.com/docs/connectors/building/submission),
  [review](https://claude.com/docs/connectors/building/review-criteria), [plugins](https://claude.com/docs/plugins/submit)
