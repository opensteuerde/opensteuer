# Your own AI assistant fills in the return

`opensteuer-app mcp` lets an assistant you already use (Claude Desktop, Claude Code, Copilot in VS Code, Cursor, any client
of the [Model Context Protocol](https://modelcontextprotocol.io) that can start a local command) work on your cases: from an
empty household to the lines for Mein ELSTER. You talk with it, it enters what you say, and you check it in the app.

- The assistant starts the command itself and talks to it on stdin and stdout. No port is opened.
- It reads and writes the same database as the app, also while the app is running. Load an open page again to see changes.
- opensteuer calculates. The assistant passes on facts and gets amounts back. If a case cannot be computed there is no
  amount, only the reason.
- Nothing is sent to the tax office. Nothing here deletes a case or changes passwords, keys, tax rules or consents.
- A return that was marked as sent stays locked.

Services that only connect to servers on the internet cannot use it, ChatGPT among them. They can use
[the public server](#the-public-server), which has knowledge only. For people there is a [short guide](../ASSISTANTS.md).

## The page "Mit deinem KI-Assistenten verbinden"

`/verbinden`, reached from the settings of Batzi. Somebody picks the assistant and gets three steps:

| Assistant | Step 1 |
|---|---|
| Claude | Downloads `opensteuer.mcpb`, an extension for Claude Desktop that holds the command of this installation |
| Cursor | A link that opens Cursor with the command |
| VS Code | A link that does the same |
| ChatGPT | Says that ChatGPT cannot reach a program at home, and shows the command for Codex, which runs on the computer |
| Another one | The command to copy |

- One sentence says what the assistant reads and where its maker is.
- "Lieber privat" beside it is as large: no AI, a model at home, or IONOS in Germany.
- As soon as an assistant asks for the tools, the page shows "Verbunden mit …". For that the command writes the name of the
  assistant and the time to `<database>.connection.json`, nothing about the case.
- `GET /connect` names the command, the links and the last connection, `GET /connect/opensteuer.mcpb` is the extension
  (`connect.py`). In the container the command needs the name of the container, which `compose.yaml` gives it in
  `OPENSTEUER_CONTAINER`.
- Where no assistant can start anything (browser edition, another database than SQLite, a container without that name) the page
  says so. From another device it sends people to the computer opensteuer runs on.

The extension is a small Node program that starts the command and looks for Docker in its usual places, because a program
opened from the desktop does not know them. Claude Desktop shows two switches for `--sensitive` and `--read-only`. The file is not
signed.

## Plugins

`plugins/opensteuer` is one folder for Claude Code and Codex: the command of the Docker install and three German skills
(filling in the return, going through receipts, reading a return again). Every skill ends with the same rules: the person
confirms every amount, nothing is filed, no refund is promised. `test_plugin.py` checks that the skills only name tools that
exist.

```sh
claude plugin marketplace add /path/to/opensteuer && claude plugin install opensteuer@opensteuer
codex plugin marketplace add /path/to/opensteuer && codex plugin add opensteuer@opensteuer
```

`uv run python scripts/build-extension.py` builds `dist/opensteuer.mcpb` for the Docker install with the default name. Official
checks: `claude plugin validate --strict plugins/opensteuer` and `npx @anthropic-ai/mcpb info dist/opensteuer.mcpb`.

## Setup by hand

The database has to be a full path: the assistant starts the command from a folder of its own.

**With Docker.** The container has to run (`docker compose up -d`). Command:

```sh
docker compose -f /path/to/opensteuer/compose.yaml exec -T opensteuer opensteuer-app mcp
```

**From source.** Command:

```sh
uv --directory /path/to/opensteuer run opensteuer-app mcp --database sqlite:////path/to/opensteuer/opensteuer.db
```

Claude Desktop (`claude_desktop_config.json`, Settings > Developer) and Cursor (`~/.cursor/mcp.json`) take the same entry:

```json
{
  "mcpServers": {
    "opensteuer": {
      "command": "docker",
      "args": ["compose", "-f", "/path/to/opensteuer/compose.yaml", "exec", "-T", "opensteuer", "opensteuer-app", "mcp"]
    }
  }
}
```

VS Code with Copilot (`.vscode/mcp.json`):

```json
{
  "servers": {
    "opensteuer": {
      "type": "stdio",
      "command": "uv",
      "args": ["--directory", "/path/to/opensteuer", "run", "opensteuer-app", "mcp", "--database", "sqlite:////path/to/opensteuer/opensteuer.db"]
    }
  }
}
```

Claude Code:

```sh
claude mcp add opensteuer -- docker compose -f /path/to/opensteuer/compose.yaml exec -T opensteuer opensteuer-app mcp
```

**Two ways to work.** As above, religion, health insurance, disability, trade union and party stay with you: you answer these in the
app, and only then there is a result. For the assistant to do the whole return, add `--sensitive` at the end of the command. Its
maker then gets these answers too.

Then say, for example: "Mach mit mir die Steuererklärung für 2025."

| Option | Effect |
|---|---|
| `--read-only` | The assistant can look and explain, but not change anything. The writing tools do not exist |
| `--sensitive` | It also sees and enters answers about religion, health, disability, trade union and party |
| `--database` | As for `serve`; the default is `OPENSTEUER_DATABASE` |

After new tax rules were installed in the app, start the assistant again.

## Privacy

Whoever adds the command to an assistant decides that its maker gets what the assistant reads: names, answers and amounts, as
they are stored. The app cannot see where that goes.

Without `--sensitive` the answers named above are left out of everything the tools return and are refused as input. The tools count
them as `private`, and the assistant says that you answer these in the app. That goes for questions that only come up after such an
answer, for amounts that show one, and for the case file. **This keeps answers back, it does not prevent conclusions**: the refund
contains them, and whoever knows the other figures and the law can work a hidden amount out. To make that less easy, a block of the
calculation with a hidden line is left out as a whole, and next to a hidden part neither the total nor the other parts are named.
`compare_scenarios` then only gives the order. Before anything goes that the assistant cannot see, it has to ask you.

Anybody who can run commands as you can read the database anyway, so the command asks for no password.

## Whose answer it is

Values entered this way have the origin `assistant`. The app shows "von deinem KI-Assistenten eingetragen".

- They rank below what you typed or said, and above documents and values from the year before.
- An answer of yours is not overwritten: the tool answers with the error `kept` and the present value, and only a second call with
  `replace: true` changes it. The same goes for removing it and for your business trips.
- What you type afterwards replaces the value of the assistant.
- A confirmed equal value stays yours.

## Tools

| Tool | What it does | |
|---|---|---|
| `list_cases` | People and years, deadlines | reads |
| `start_case` | New people and year, or a year taken over from another one | writes |
| `get_case` | Entries and answers with their origin; the case file with `--sensitive` | reads |
| `get_questions` | The next open steps in the order of the app, all steps, or one of them | reads |
| `choose_topics` | Which tiles of a step apply | writes |
| `answer_questions` | Several answers at once, all or none, with an error for each key | writes |
| `add_entry` | Employer, pension, business, rental, farm or child | writes |
| `remove` | An answer, an entry, a topic or a trip | destructive |
| `get_result` | Refund, calculation line by line, what is missing or refused, deadline | reads |
| `explain_amount` | An amount down to the answers, with the paragraph | reads |
| `compare_scenarios` | Other answers side by side, best first; stores nothing | reads |
| `get_savings` | Tips with their worth, or what the deductions brought | reads |
| `get_trips`, `change_trips` | Business trips one by one, with a preview | reads, writes |
| `estimate` | Days at work and at home, laundry of work clothes; offline | reads |
| `get_form_lines` | The lines of every form and the refund to compare | reads |

Not offered: documents and certificates (the assistant reads them itself and enters the figures), crypto and bank files, the
sheet for a company car, losses from earlier years, the distance to work (it needs the network), marking a return as sent.

## The public server

`opensteuer-app mcp-public` gives any assistant what opensteuer knows, over HTTP (`/mcp`). It has no database, no login and no
case. It runs nowhere yet; the texts for the directories are in
[assistant-directories.md](../product/assistant-directories.md).

| Tool | What it gives |
|---|---|
| `search_tax_help` | Short checked texts with paragraph and link |
| `search_tax_law` | The official wording of the year ([law library](e10-law-library.md)) |
| `get_tax_values` | Allowances, caps and rates of a year and an area |
| `find_form_line` | Form and line of the official forms |
| `get_filing_deadlines` | The last days for a year |
| `what_opensteuer_covers` | Years, what the program does, what it refuses |
| `calculate_work_costs` | Way to work and home office from kilometres and days |

- All tools only read. Every answer follows an output schema.
- The only free text is a topic of at most 80 characters. A topic that looks like an e-mail address, an IBAN, a phone or tax
  number is refused and not repeated. There is no field for an income or a name.
- Nothing is stored. There is no access log, and no log line holds an argument. Addresses are kept in memory for a minute for
  the limit of 120 requests each and 1,200 for all (`--each-per-minute`, `--all-per-minute`).
- Only the names given with `--allowed-host` are answered, and a page in a browser only if its origin was given with
  `--allowed-origin`.
- `GET /health` is for the container. `GET /.well-known/openai-apps-challenge` gives the token in
  `OPENSTEUER_OPENAI_CHALLENGE`.

```sh
docker build --target knowledge -t opensteuer-knowledge .
```

An example for a server is [compose.knowledge.yaml](../examples/compose.knowledge.yaml). A reverse proxy with a certificate
belongs in front of it. Name its address in `FORWARDED_ALLOW_IPS`, otherwise all visitors share one limit.

## How it is built

- `mcp_server.py` calls the API of the app in the same process, like the [browser edition](e5e-browser-edition.md) does. Checks,
  refusals and locks are therefore the same. It holds no tax rule and no figure. Ids that come
  from the assistant are checked before they become part of an address, so they lead nowhere else. The package `mcp` is only imported here.
- `interview_plan.py` is the Python counterpart of `web/src/plan.ts`, `conditions.ts`, `save.ts` and the choice of tips in
  `savings/advice.ts`: which steps a case has, in which order, and what is still open. The catalogue holds the rules for both.
- `web/src/plan.python.test.ts` proves that they agree. It walks through invented cases (employee, couple with children, pensioner,
  landlord, self-employed, farmer and more), and at every state on the way compares steps, order, tiles, question keys and their
  wording, what is open or missing, what a tile stores and which tips fit. Whoever changes one side sees it fail.
- `POST /assessments/{id}/what-if` calculates several scenarios. An error of `POST …/changes` names every wrong key in `fields`.
- Nothing but the protocol goes to stdout. The log on stderr names no answer.
- `mcp_public.py` takes nothing from `mcp_server.py` and never opens a database.

Written against these documents, read on 2027-01-01: [Claude Code plugins](https://code.claude.com/docs/en/plugins-reference),
[marketplaces](https://code.claude.com/docs/en/plugin-marketplaces), [MCPB](https://github.com/modelcontextprotocol/mcpb),
[Codex plugins](https://developers.openai.com/plugins/build/plugins).
