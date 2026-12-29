# E5h: answering by voice

"Lieber sprechen" in the guided flow reads the question on screen aloud and listens. An answer that was heard and read without a
doubt counts at once, and the next question begins with it; only a doubtful one is asked about. "Lieber tippen", "Pause", "Frage
wiederholen", "Überspringen" and "Weiß ich nicht" are always there, as buttons and as words.

It is meant to feel like a talk with somebody who leads through the case: a greeting, the first questions of a new case, then
area by area, and at the end the result or what is still open. Batzi says once that it is a program and does not replace
advice. It is never called a tax advisor.

There is no second flow. `FieldsView` and `GroupView` decide what is asked, check and store it; in voice mode they show the
stage (`web/src/voice/Stage.tsx`) instead of their fields.

## Who leads

No model decides what comes next, what counts as an answer or what is said about tax. If one is set up, it helps to find the
answers in a free sentence (below).

| Part | What it does |
| --- | --- |
| `script.ts` | what is said between the questions: greeting, "Wir waren bei …", a short bridge to a new area, one tip per area |
| `phrases.ts` | these sentences, in fixed lists that take turns; at most 20 words each, no praise |
| `StartTalk.tsx` | the first questions; the page `Start.tsx` keeps the answers and creates the case as it does for the form |
| `conversation.ts` | one question: say, listen, read back, take the yes |
| `area.ts` | the open questions one sentence may answer, and "Nein, 20 Kilometer" for the answer before |
| `doubt.ts` | words that make a well-read answer one to ask about: somebody else, another year, a guess |
| `thinking.ts` | asks the model about what the rules did not read completely, and puts both readings together |
| `explainer.ts` | "Warum fragst du das?" and "Was heißt das?" from the help and the explanations of the app |
| `Hands.tsx` | the pages that need the hands |

- **Reading back.** The next question begins with the value ("18 Kilometer, gut."). It is asked about ("18 Kilometer, richtig?")
  if the recogniser was unsure, the sentence was long, or it speaks of somebody else, another year or a guess.
- **Corrections.** "Nein, 20 Kilometer" after the next question has begun changes the answer before, also when its step is stored
  already, and the question is asked again. If it could be meant for several answers, nothing changes. "Nein, 28" to an offer, "das Datum stimmt nicht" and "zurück zu den Kilometern". A name that fits several questions
  leads nowhere, and the open question is asked again.
- **Questions in between.** What the texts of the app cannot answer goes to the assistant with all its checks
  (ADR-0007). Its first question to a new receiver needs a yes on screen, so the conversation only says where
  to ask. Then it returns to the open question or to the value that waits for its yes.
- **Hands.** For a certificate it asks for a photo, with a large button on the same page, and says what was read. Names of
  employers are typed, and so are all names and addresses as soon as somebody else than the device listens.

## From a sentence to a value

`understand.ts` and `numbers.ts` read German answers with fixed rules and without a model: numbers in words and digits,
amounts, dates, yes and no, choices, wishes such as "erklär mir das". A second value in the same sentence is taken only if its
unit or a word names one open question of the step. Everything else is asked again: ranges, "über 300 Euro", an amount per
month for a question about the year, "hin und zurück" for one way, a unit that does not fit.

- A doubtful value is not stored before the yes. "Nein, 20 Kilometer" and "ja, 20 Kilometer" to an 18 are corrections.
- The value passes the same check as a typed one (`flow/drafts.ts`).
- Facts said aloud have the origin `voice`. It ranks like `user`, because the person said the value and heard it back: no result becomes
  provisional, and typing replaces speaking and the other way round.
- It never listens while it speaks. A tap on the big button ends the sentence and opens the microphone.

### With a model

If a model of the assistant is set up and may read the case, people can tell several things at once. A step with at least three
open questions begins with an invitation ("Erzähl mir kurz von deinem Weg zur Arbeit."), and the screen shows what helps.
Afterwards only what is missing is asked. Without a model nothing of this appears.

1. The fixed rules read first. The model is asked about answers to an invitation, and when the rules read nothing, found something
   doubtful, or left at least two words over. A short sentence "50 Euro im Monat" gets the sentence of the rules, because
   no model may calculate the year.
2. `POST /api/assistant/sentence` (`assist/interview.py`) gets the sentence and the keys of the open questions of this step and of
   the later steps about the same person, employer or child, at most twelve. The model only says which part of the sentence
   answers which question (`told.py`). The value is read from the person's words by code, so a number nobody said cannot appear.
3. `certain.py` decides what may count without asking back. It knows few words, and every word of that part of the sentence has to
   be known. Other people, other years, "zwischen", "fast", "pro Woche", corrections and negations are never sure.
   What people call a question ("Büro", "Kita", "Lehrgang") stands in `catalogue/de/everyday-words.yaml`: `plain` words may
   count, `doubtful` ones ("der Maler", whose bill has material in it) are always asked back. If the sentence has no word of the
   question at all, a value never counts at once: it is dropped with the model of the device, and asked back with a larger one.
   "Letztes Jahr" is the year of the return only if it is said in the year after; otherwise it is asked back.
4. The page puts both readings together. What both read, or the server is sure of, counts at once and is named. Everything else is
   asked about once, all together. What belongs to a later step waits in the page until that step comes, and is stored with it.
5. After six seconds, or without an answer, it goes on as without a model.

The model is the one of the assistant, whoever offers it, with the same consents, masked names, and limits per minute and day.
Questions and sentences about religion, health, trade union and party go out only with the second yes. The model of the device
needs none. The sentence is neither stored nor logged. At the first questions of a new case no model is asked: there is no case
yet, so names could not be masked.

If no model is set up, the dialog that chooses who listens offers it in one sentence, once.

### By hand

By hand stay the wage certificate and the certificates of a bank (papers with photos or files), the days with a company car (a
calendar), a list of single business trips, and names as soon as somebody else than the device listens. The interview says so and
goes on at the next step. The walls of pictures for work, insurances, helpers, craftsmen and illness are asked as the plain
questions behind them; what a wall chooses in advance is asked there. Private sales are spoken as well, only files of crypto exchanges need
typing. Rare questions, helpers (kilometres from addresses, days from a calendar) and further employers are
only offered when typing. The names of rare questions are shown.

## Who listens and who speaks

Both are chosen separately, so they can be mixed. The conversation and the pages know only the interfaces in `provider.ts`.

| Adapter | Sound and texts go to | Available |
| --- | --- | --- |
| `device`: the app around the page, or a browser that recognises on the device (`processLocally`) | nobody | default and recommended; may load a language pack once |
| `browser` | its maker, named in the question | off until agreed |
| `compatible`: a server that speaks the format of OpenAI, with its address and maybe a key | that server | off until chosen; no yes needed in the own network |
| `fish`: Fish Audio with a key of one's own | Fish Audio | off until agreed |
| `included`: the same through the gateway of the host, without a key (`docs/app/e5e-browser-edition.md`, "Included services") | Fish Audio | only where the host includes it, then suggested first; off until agreed |

Nobody needs a key. opensteuer ships neither a key nor a voice nor any generated sound.

- The yes belongs to one receiver and to what it does: the text for a voice names only what is read aloud. It can be taken
  back in the same dialog and on the page "Batzi"; that also deletes all keys for speech.
- The dialog suggests one way with one button (`suggestWay` in `choice.ts`): what was chosen before, else a service that has a
  key and a yes, else the device, else the browser with its yes. A server of one's own is never suggested. Everything else is
  behind "Andere Stimme oder anderer Dienst". Once there is a way, "Lieber sprechen" starts without the dialog.
- `SpeechRecognition.available` for the device closes the page in the headless shell of Chromium 159, which lacks the service
  behind it; Chromium 159 and Chrome 158 answer. `browser.ts` therefore asks only once per tab if the page was closed by it.
- As soon as something leaves the device, questions about religion, health, trade union and party are typed unless a second box
  is ticked. If the list of these questions cannot be loaded, the interview does not start.
- No service gets a name or an address. Names are left out of the sentences, and `mode.tsx` replaces what slipped through.
- If a service fails in the middle, the device goes on and says so. Without a device that can, typing is left.
- Keys lie with the other keys of the assistant in the file beside the database (mode 0600), one per service, tied to the
  address they were entered for. No answer, log, backup or export contains them.
- Recordings are never stored, neither in the page nor by the server, and never logged.

The server part is `assist/speech.py` (`/api/assistant/speech`).

### In the browser edition

On app.opensteuer.de everybody can enter an own key as at home. The same Python code runs on the device, builds the request and
reads the answer; the frame `sender.html` sends it straight to the service, bound to that one address
(`docs/app/e5e-browser-edition.md`). Nothing passes through a server of ours, and there is deliberately no proxy for services that
refuse pages.

- **Limits.** A recording has at most 5 MB, an answer at most 4 MB, and a service may be silent for 30 seconds at most. "Pause"
  and "Lieber tippen" end the request at the service as well.
- **Key.** It lies in the storage of the browser (IndexedDB) with the settings of the language model, not encrypted. It is not in
  `localStorage`, an address, the log, an error or a backup.
- **Yes.** It is the same as at home. After a restored backup it has to be given again; the key stays.
- **In the app** (iOS, Mac) no service is offered: the app promises that nothing said aloud leaves the device.
- `browserEdition` in the adapter says whether a service answers pages. One that does not is left out of the choice. For an address
  somebody enters nobody can know that before; if no answer comes, the dialog says that the program at home works instead.

What the services answer to a page, asked on 24 December 2026 without a key, from the origin `https://app.opensteuer.de`
(a preflight, and a request that was refused with 401). No request with a real key was made.

| Service | Transcription | Speech | Check of the key |
| --- | --- | --- | --- |
| Fish Audio, `api.fish.audio` | allowed, also the header `model` | allowed | `GET /model` allowed |
| OpenAI, `api.openai.com` | allowed | allowed | `GET /v1/models` allowed |
| Groq, `api.groq.com/openai` | allowed | allowed | `GET /v1/models` allowed |
| Mistral, `api.mistral.ai` | allowed | not asked | not asked |

"Allowed" means that `Access-Control-Allow-Origin` names the page or `*`, on the preflight and on the refusal. Fish Audio also
[documents](https://docs.fish.audio/developer-guide/getting-started/ephemeral-tokens) calls from pages for both. The others are used
through `compatible`; whether their models read German well was not tried.

Fish Audio hands out short-lived keys (`ek-fish-…`, one use each, at most 15 minutes until then) and advises never to put a
long-lived key into a page. That advice is about the key of an operator that every visitor could read. Here each person enters the
own key on the own device. To make a short-lived key the page would need the long-lived one anyway, with the extra right
`tokens:mint`, and one more request for each sentence. So they are not used. A spend limit for the key can be set at Fish Audio.

A server at home over plain `http` cannot be asked by an https page, except on the same computer, and it has to allow the origin
of the page and the header `authorization`.

### Adding a provider

1. Page: a file in `web/src/voice/providers/` that exports an `Adapter`: id, name, hints, what a person enters, what it can,
   who receives what, the note for the yes, and prices with their source and the day they were read. Add it to `ADAPTERS` in
   `providers/index.ts`. The choice, the consent and the settings are built from it; no other file may name the provider.
2. If the program has to ask the service: a file in `pakete/app/src/opensteuer_app/assist/speech_providers/` with the
   address, the requests for listening and speaking, and a `check` that proves the key without cost. Add it to `ADAPTERS`
   there, under the same id. Find out whether the service answers pages and set `browserEdition` accordingly. `serverListener` and `serverSpeaker` are all the page needs then.
3. Tests: `web/src/voice/contract.test.ts` runs for every adapter by itself. `pakete/app/tests/test_speech.py` needs one line in
   `CHOICES`, and the path of the new service in its imitated server.

A provider that streams implements `listen` and `speak` of the same interfaces with its own connection.

### Fish Audio

Read on 23 December 2026: `POST /v1/asr` (model `transcribe-2-pro`) and `POST /v1/tts` (model `s3-pro`, latency `balanced`).
Unknown model names are billed as another model instead of refused, therefore the names are fixed. The key is checked with
`GET /apikey/self`, which costs nothing and answers 401 to a wrong key.

- For the usual plans no period is documented for which texts and sound are kept. The question for the yes says so. The way to
  use it that we suggest is: Fish Audio reads aloud, the device listens.
- An empty credit, or the spend limit of a key, answers 402 ([errors](https://docs.fish.audio/api-reference/errors), read on
  28 December 2026). The sentence is then asked for again with `s3-pro-free`, the same model without cost under fair use, with
  the same key and voice; the program does the same through a host. Listening has no free model: the page says in one sentence
  that the credit is empty, with the link to the account for an own key. The device goes on listening; if it cannot, the stage
  offers typing in place of the microphone.
- The service also has a live connection and short-lived keys for a web page. Both are not used; a sentence starts after the
  whole sound has arrived.
- Its models that turn speech into speech are not used, because they would decide what is said.
- The free plan may not be used commercially. Only a voice of one's own, recorded or designed, may be entered, no voice of the
  community.

## The app

The page uses the bridge of the native app, `webkit.messageHandlers.opensteuer.postMessage(message)`, with four features.
Messages are `{do: 'start', id, feature, request}`, `{do: 'next', id}` and `{do: 'cancel', id}`. The answer to `start` and
`next` is `{piece}` or `{error}`; `request` and `piece` are JSON as base64, and `piece: null` is the end.

| Feature | Request | Pieces |
| --- | --- | --- |
| `available` | `{}` | `{speech, speechPack}`: `speech` if the device recognises **and** speaks German without a network, `speechPack` if it will once a language pack is loaded |
| `speech_prepare` | `{language: 'de-DE'}` | none; loads that pack, only after a tap |
| `speech_listen` | `{language: 'de-DE'}` | any of `{level: 0..1}`, `{partial: text}`, at the end `{heard: text}` |
| `speech_speak` | `{language: 'de-DE', text}` | none; the end comes after the last word |

`cancel` closes the microphone or ends the sentence at once. The app ends listening itself after a short silence. Errors:
`denied`, `no_microphone`, `no_language`; every other text counts as a failure. The app needs the usage texts for the microphone
and for speech recognition, and must set `requiresOnDeviceRecognition`.

In the app (`native/App/Speech/`, `Features/SpeechListen.swift`, `Features/SpeechSpeak.swift`):

- `SpeechTranscriber` listens since iOS and macOS 26, if its German pack is installed. Otherwise `SFSpeechRecognizer` does, held to
  the device, and the pack is loaded in the background for the next time. If neither can, the page offers to load the pack.
- An answer ends 1.4 s after the last word, after 3 s without a new word in a noisy room, or after 8 s in which nobody spoke.
- The sentences are read by the best German voice that is installed.
- The adapter `browser` is not offered in the app, because the web view would send the sound to Apple.
- The sound is never written to a file.

## Measured and not measured

**Free sentences.** `test_interview_sentences.py` and `test_interview_everyday.py` in `pakete/app/tests` read 172 invented
sentences with imitated answers of a model: good ones, and every question claimed for every number and for numbers nobody said.
**No wrong value counted without asking.**

Measured on 24 December 2026 with a larger model on an own server, the same sentences and 7 more, up to twelve open questions
each: **0 wrong values counted.** 124 of the 131 meant values were found (124 to 126 in three runs), 67 of them counted at once and
the others were asked back. So were 30 values nobody meant ("Knapp 30 Kilometer"). An answer took 1.6 s (median). The words were
chosen with these sentences in view, so real talk will do worse. The model of the device was not measured with them.

Measured on 23 December 2026: 42 invented answers were spoken by Fish Audio and written down again by its recogniser. In 42 of 42
the rules did what was expected: 31 values or pairs taken correctly, 9 sentences rightly asked again, 2 wishes
recognised, **none taken wrongly**. Speaking took 0.4 to 4.5 s (median 1.1 s), recognising 0.3 to 1.5 s (median 0.7 s). The texts
are in `web/src/voice/heard.json` and run as a test. The sound is not in the repository.

This says little about real people: a machine voice has no dialect, no noise and no hesitation. The rules were also adjusted once
to this set ("gar nix").

Three designed voices read an opening of 23 s with `s3-pro`; the first sound came after 0.3 to 0.8 s. All tests together cost about
0.05 US dollars. The recogniser wrote "Bazi" for "Batzi".

Not tested, because there is no microphone and no device here:

- real recognition by Chrome, Edge, Safari or a phone, including the language pack on the device. In the app the way through
  `SpeechTranscriber` was tried with an English sentence of a system voice on a Mac (right, 0.5 s); a simulator has no
  recogniser, and the German pack was not on that Mac;
- Safari on iOS: whether speech still starts after several questions without a tap, and the switch between speaker and
  microphone;
- whether the echo of a loudspeaker is heard after the pause of 180 ms;
- a screen reader that talks at the same time as the interview;
- an OpenAI-compatible speech server other than the one the tests imitate.

Microphones work only on `localhost` or over HTTPS. On a home server reached by plain HTTP the browser refuses.

`web/e2e-browser/speech.spec.ts` lets an imitated service listen and read aloud in the browser edition, with a beeping microphone.
`web/e2e/voice.spec.ts` runs a spoken interview, from the first questions of a new case on, with an imitated recogniser and
compares every stored fact with a typed one.
