# E6b: Batzi answers with the language model of the device

Apple ships a language model with iOS and macOS from version 26. In the app, "Frag Batzi" uses it without a key, an address
or a consent, because the question never leaves the device. Only the model on the device is used, never Apple's Private Cloud
Compute. In a normal browser and in the installed server edition nothing of this shows.

## Who does what

| Part | Where |
|---|---|
| The model itself: availability, counting tokens, guided generation | `native/OnDeviceModel` (Swift package, also a command line tool) |
| Way from the worker to the app shell | `web/src/browser/device-model.ts`, `link.ts` |
| Request, prompt, what an answer needs to be shown | `opensteuer_app/assist/device.py` |
| Which passages the model reads | `assist/selection.py` |
| Whether a sentence says only what its source says | `assist/grounding.py` |
| From a sentence to proposed answers | `assist/told.py` |

**Connect the shell.** `extension OnDeviceModel: Feature {}` (`native/App/Features/DeviceModel.swift`) registers it under the name `device-model`. The page calls
`connectDeviceModel((request, signal) => ...)` before the program starts. The function gets the bytes of one JSON object and
yields the bytes of the lines of JSON, cut anywhere. If the signal aborts, the shell stops reading the stream, which ends the
model too. Until somebody connects, the app behaves like a browser without a model.

## Requests

`{"task": "status"}` is answered by one line: `{"type": "status", "available", "reason", "context"}`.

`{"task": "write", "instructions", "before", "sources", "after", "schema", "max_tokens"}` asks for one object in the form of
`schema`. The lines are `reading` (how many of the sources fitted), `object` (what is written so far, several times) and
`end`, or `error` with a reason. The sources come best first. The package asks the system for the size of the context, counts
the tokens and leaves out the last sources until everything fits. Before 26.4 the system cannot count, so the package estimates
on the high side.

## Settings

The model of the device stands first in the settings and is on by default where it can answer. Whoever chose another provider
or switched the assistant off keeps that. If it is not available, the settings give the reason: system too old, device not
suitable, Apple Intelligence off, model still loading, German missing. The built-in help answers then.

## From a question to an answer

1. What the engine knows it answers itself: the own result, missing answers, deadlines. Comparisons of two rules get the
   built-in help, because the model mixes the two up.
2. Python searches the passages. Only those checked at the law take part. The line "Wann:" of a tip, amounts of a later year,
   hints of yes-or-no questions and reasons for refusing a case stay out: the model turned them into general rules.
3. The model names its sources, writes one to three sentences and then says whether they answer the question. This order
   matters: asked first, it said no to most of what it then answered well. Sampling is greedy.
4. Every sentence is checked. If one fails, none is shown, and the built-in help shows the passages the model chose.

What the check demands:

- The whole sentence comes from one source. Numbers, dates, paragraphs and laws stand there, a number with the same unit and
  the same "per day" or "per child".
- "Nicht", "nur", "höchstens" and similar words agree with the source. A right keeps its condition, its limit and what it
  holds for: a child, letting, a business.
- The source is about the subject of the question. For "Kann ich ...?" the title has to name it, or the sentence has to begin
  with it. The hint of a question that is not on screen never decides that.
- No reason ("weil", "da") the source does not give, no sentence that points at something not shown, no advice, no year the
  sources do not have.

The check compares words. It cannot understand them, so a sentence can be true and still miss the question.

The answer appears as a whole after the check. Showing it earlier would mean showing sentences that may have to be taken
back, and it takes less than two seconds in most cases.

**A search step was tried and dropped.** The model wrote search words first and the passages were searched with those. On the
questions that ran, no more answers were right, each question took about one more call, and more sentences came out garbled.

## From a sentence to proposed answers

On a question, "Ich fahre 24 Kilometer und war an 190 Tagen da" becomes one card per answer. The model only says which part of
the sentence belongs to which question of the screen. Python reads the value from the sentence itself: a number has to stand
there as digits or as a plain number word. What fits two questions, needs a calculation or is the price of something else is
left out. Nothing is stored before the person confirms a card.

The voice interview can use the same two functions: `questions_on_screen(case, key)` and
`understand(sentence, questions)`. There is no audio here.

## Measured

`pakete/app/tests/device_model/` has 101 invented questions with what a right answer needs and may name, and 30 sentences.
Measured on 23.12.2026 on a Mac with M3 Max, macOS 27.3, context of 8,192 tokens:

| Questions | |
|---|---|
| right | 34 |
| true, but not quite what was asked | 3 |
| wrong | 0 |
| built-in help after asking the model | 57 |
| engine or built-in help without the model | 7 |

Of the sentences 26 gave every answer, 4 a part of them, none a wrong one. The first part of an answer came after 1.5
seconds, the whole after 1.8 (median), the slowest after 4.4. An iPhone was not measured.

**These numbers flatter the check,** because it was improved with the same questions. Eight rounds of 30 new questions
each were asked only after the check had been changed, and read by hand. Nearly every round brought something new that was
misleading, which then became a rule and a question of the set. In the last round the model answered 12 of 30: no amount was
wrong, two answers left out for whom the rule holds (blocked since), and one spoke of a narrower case than the question.
Expect more of that kind with real questions. This is why the sources stand below every answer.

Repeat it, after building the tool on a Mac (`swift build -c release` in `native/OnDeviceModel`, product `device-model`):

```sh
uv run python pakete/app/tests/device_model/evaluate.py --record --command "ssh mac ./device-model"
```

`--ids <pattern>` asks only some, without `--record` nothing is kept. The command fails if an answer is wrong. `--record`
writes `answers.json`, which `test_device_model_answers.py` replays in CI, where there is no Mac. A new version of the system
brings another model: measure again and record.

## Chrome

Only looked up, nothing is built. Source: developer.chrome.com, "Prompt API" (21.10.2026) and "Get started with built-in AI"
(2.12.2026).

- Pages can use the Prompt API since Chrome 148. German is supported for input and output.
- It needs Windows 10 or 11, macOS 13, Linux or a Chromebook Plus, more than 4 GB of video memory or 16 GB of memory with four
  cores, and 22 GB of free storage. It does not run on Android and iOS.
- The model is loaded once over the network, after a click of the person. It then runs on the device.
- `responseConstraint` takes a JSON schema, `measureContextUsage()` counts tokens, `availability()` tells the state.
- It does not work in web workers, and in frames of another origin only with `allow="language-model"`.

The same provider could use it. `connectDeviceModel` runs in the page, where the interface is available. The page would turn
`schema` into a JSON schema and leave out sources with `measureContextUsage()`. The download needs a question to the person
and reasons of its own. It is another model, so all of the above has to be measured again before anybody sees its answers.
