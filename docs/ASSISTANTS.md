# opensteuer with your own AI assistant

You talk, your assistant fills in opensteuer, opensteuer calculates, you check and file yourself. opensteuer has to be
[installed on your computer](app/e5c-home-install.md).

## Connect it

1. Open opensteuer, then the gear at the top, then **Assistenten verbinden**.
2. Choose your assistant and follow the three steps.
3. The page shows **Verbunden** as soon as it worked.

| Assistant | Does it work? |
|---|---|
| Claude (app for the computer), Claude Code | Yes |
| Cursor, VS Code with Copilot, Codex | Yes |
| ChatGPT, Claude in the browser or on the phone | No, they cannot reach a program on your computer |

Then say, for example: "Mach mit mir die Steuererklärung für 2025."

## What it sees, and who gets it

- Your assistant reads names, answers and amounts. They go to its maker. For Claude that is Anthropic, for Codex OpenAI, both in
  the USA.
- Questions on religion, health, disability, trade union and parties stay in opensteuer. You answer them there. The refund may
  still give a hint about them.
- It cannot file the return, delete a case or change your settings.
- To disconnect, remove opensteuer in the settings of the assistant.

## Rather private

| Way | What leaves your home |
|---|---|
| Batzi without AI, the default | Nothing |
| Batzi with a model on your computer or your own server (Ollama) | Nothing |
| Batzi with IONOS | Your questions go to IONOS in Germany. Your answers only after a yes, with names and numbers replaced |

## It does not connect

- Is opensteuer running? With Docker: `docker compose up -d`.
- Close the assistant completely and open it again.
- Open the page on the computer opensteuer runs on, not on the phone.
- By hand and all options: [e9-assistants.md](app/e9-assistants.md).
