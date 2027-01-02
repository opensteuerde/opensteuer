# Assistant "Frag Batzi"

The panel "Frag Batzi" explains questions, amounts and terms. Without a model (the default) it answers from the built-in
knowledge (question catalogue, form lines, statutory values of the year, checked tips, the law itself) and nothing leaves the
machine.

## Checked answers go first

1. `assist/worked.py` works questions with figures out: it splits them into subjects, calculates each with the values of the year and
   names paragraph and form line. What is missing for a sum is asked. Without a figure it gives the rule and no number.
2. `assist/guides.py` holds written answers to everyday questions. Each names its law and links to it, its figures come from
   `regeln/`, and it matches by words that have to occur, so an unrelated one does not appear.
3. Only then the search of the built-in knowledge and of the [law library](e10-law-library.md) is used. If nothing is surely meant,
   Batzi says so.

An answer from 1 or 2 is shown as it is, **also when a model is set up**. The model is asked about the own result, for what the help
does not know and for what follows in the talk. In the measurement below a small model changed meanings while rewording checked
answers.

**Measured.** `tests/assistant_eval/` holds the questions and what an answer has to and must not say. `test_assistant_questions.py`
runs all of them in the normal tests, without a model. With a real one, by hand, for money and with a limit:

```sh
uv run python pakete/app/tests/assistant_eval/evaluate.py --help
```

| 2027-01-01, by key words, one run each | Everyday questions, every third | Questions to the law |
|---|---|---|
| Claude Haiku 4.5 | 29 of 35, with the checked answers first 35 of 35 | 28 of 32 |
| Claude Haiku 5.5 | not run | 32 of 32 |
| Claude Sonnet 5.6 | not run | 18 of 19, then the limit of the run was reached |

Key words find a missing or a forbidden statement, they do not prove a whole answer.

## Settings and limits

**Settings in the app** (gear in the header, `/assistent`): a model on the own computer (Ollama is looked for at
`http://localhost:11434` on request), OpenAI, Anthropic, IONOS or another OpenAI-compatible address. The model list comes
from the provider. The key lies in `<database>.assistant.json` beside the SQLite file (mode 0600); the API never returns
it, the log never shows it, and switching off deletes it. Leave the file out of backups you pass on. In the browser edition
the browser asks the provider itself: `e5e-browser-edition.md`, "Language model". In the app on iOS and macOS the
language model of the device answers without any of this: `e6b-on-device-model.md`.

**What a model sees**: the rules, matching passages of the built-in knowledge, the last six chat turns and the message. It
can call eleven tools of the server (search, search in the law, overview of the case, answers, derivation of an amount, open questions, "what
if", open a step, propose an answer; at most six rounds per question). It never writes: a proposed answer is stored by a
click only. Amounts, percentages, dates and years that occur in no tool result or passage are taken out of its answer.

A passage of the law is a hit and no proof: the model is told to check whether it fits and to say so if none does.

**Consent.** Before the first question to a model that is not at home the panel says who gets what and waits for a yes, once for
each receiver. "Nein" keeps the built-in help. The page keeps the yes in `localStorage` (`opensteuer.assistant`).

**Privacy** (`../adr/0007-ai-and-privacy.md`): a model in the own network gets the case data. A cloud model gets
them after a yes in the settings only (default no), with names, addresses, account and tax numbers replaced; answers on
religion, health, trade union and parties need a second yes. Earlier answers of the chat follow the same rule: the server
signs each with the case and what its writer saw and drops those the present reader may not see. Answers written with
names (built-in help, local model) never go to a cloud model. There is no automatic switch to another provider; on any
failure the built-in help answers.

**Environment variables** win over the settings in the app, which then only shows what is set up (a cloud model still
needs the consent to case data there):

| Variable | Meaning |
|---|---|
| `OPENSTEUER_ASSISTANT_PROVIDER` | `openai`, `anthropic`, `ionos`, `local`, `compatible` or `off` |
| `OPENSTEUER_ASSISTANT_MODEL` | model ID, required; no model is built in |
| `OPENSTEUER_ASSISTANT_KEY_FILE` | file with the API key (`chmod 600`); optional for `local` and `compatible` only |
| `OPENSTEUER_ASSISTANT_URL` | base URL, with or without `/v1`; required for `compatible`, optional override otherwise |
| `OPENSTEUER_ASSISTANT_REGION` | shown beside the model, has no other effect |
| `OPENSTEUER_ASSISTANT_DAILY_LIMIT` | questions to the model per day, default 200 (counted in memory, restarts reset it) |
| `OPENSTEUER_ASSISTANT_USER_CONFIG` | `0` switches the settings in the app off. **Set this on a server for several people**: otherwise its users choose addresses that the server then calls |

`https` is required unless the host is `localhost` or a loopback or private IP address; redirects are not followed. A wrong configuration is
logged at server start and shown by `GET /api/assistant/status` as `configured: false` with a `reason`:
`off`, `missing_provider`, `unknown_provider`, `missing_model`, `missing_url`, `invalid_url`, `https_required`,
`missing_key_file`, `unreadable_key_file`, `invalid_key` or `invalid_daily_limit`. Fixed limits: message 500
characters, history 6 turns of 4000 characters, answer 2000 characters, 6000 output tokens per request (reasoning
models count their thinking against this), 60 s without a sign of life (300 s in the own network), 10 questions per
minute.

Example setups (model IDs are placeholders, the key files are yours):

```sh
# OpenAI
export OPENSTEUER_ASSISTANT_PROVIDER=openai
export OPENSTEUER_ASSISTANT_MODEL=example-model
export OPENSTEUER_ASSISTANT_KEY_FILE=/etc/opensteuer/openai.key

# Anthropic (use a key scoped to one workspace)
export OPENSTEUER_ASSISTANT_PROVIDER=anthropic
export OPENSTEUER_ASSISTANT_MODEL=example-model
export OPENSTEUER_ASSISTANT_KEY_FILE=/etc/opensteuer/anthropic.key

# IONOS Cloud AI Model Hub
export OPENSTEUER_ASSISTANT_PROVIDER=ionos
export OPENSTEUER_ASSISTANT_MODEL=example/model
export OPENSTEUER_ASSISTANT_KEY_FILE=/etc/opensteuer/ionos.token
export OPENSTEUER_ASSISTANT_REGION=Berlin

# Own server (vLLM, Ollama, any OpenAI-compatible endpoint)
export OPENSTEUER_ASSISTANT_PROVIDER=compatible
export OPENSTEUER_ASSISTANT_MODEL=example-model
export OPENSTEUER_ASSISTANT_URL=https://llm.example.org/v1   # or http://127.0.0.1:11434
```

Wire formats were written against these documents, read on 2026-12-21 and 2026-12-22. Requests to a real provider were only made to
Anthropic (2027-01-01, see above):

- Anthropic Messages API (`Authorization: Bearer`, `anthropic-version: 2026-10-21`, `system`, `max_tokens`,
  content blocks, stop reasons): <https://platform.claude.com/docs/en/api/overview>,
  <https://platform.claude.com/docs/en/api/messages/create>, <https://platform.claude.com/docs/en/api/versioning>,
  <https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons>,
  <https://platform.claude.com/docs/en/api/errors>, <https://platform.claude.com/docs/en/build-with-claude/streaming>,
  <https://platform.claude.com/docs/en/api/models/list>,
  <https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls>
- OpenAI Chat Completions (`max_completion_tokens`, `finish_reason`, `refusal`):
  <https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create>
- IONOS AI Model Hub (`https://openai.inference.de-txl.ionos.com`, `max_tokens`):
  <https://docs.ionos.com/cloud/api-reference/ai/ai-model-hub/chat-completions/create-chat-completion>
- Ollama, OpenAI compatibility: <https://docs.ollama.com/api/openai-compatibility>. The context length can only be set in
  Ollama itself; with a short one the model forgets the beginning of its instructions.
