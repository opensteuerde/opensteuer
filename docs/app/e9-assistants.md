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

Services that only connect to servers on the internet cannot use it. An assistant in a browser is one of them.

## Setup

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
