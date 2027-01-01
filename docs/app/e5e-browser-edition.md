# E5e Browser edition

The whole program as static files: the same screens, and behind them the same Python program running inside the browser
(Pyodide). There is no server that could see the data, only a web host that hands out files.

## Build and host

```sh
pnpm --dir web build:browser   # writes web/dist-browser
```

The first build loads Pyodide and the packages from their releases (checked against fixed hashes, kept in
`~/.cache/opensteuer-browser`) and compiles them, which takes a few minutes. Later builds reuse the result until the
program, the rules or `uv.lock` change. What the host has to do:

- serve `web/dist-browser` over **https** at the root of an origin of its own (`localhost` works without https). The storage
  belongs to the origin, so other pages there could read it;
- answer every unknown address with `index.html`, because the addresses of the app are not files;
- serve `sw.js` and `index.html` with `Cache-Control: no-cache`. Everything under `assets/`, `python-<hash>/` and `reading-<hash>/` has its hash
  in the name and may be kept forever;
- send `.mjs` as `text/javascript`. nginx does not know the ending; with `X-Content-Type-Options: nosniff` the program then
  does not start and says that the browser is too old;
- not answer the service worker from behind a login: it serves the page from the device, so an expired session never reaches
  the login again and updates fail. While a login guards the page, answer `sw.js` with 404; there is no offline start then;
- answer `/host.json` with `{"passkey": "/<address>"}` if a login guards the page and people can add a passkey there. The page
  "Dieses Gerät" then links to that address. The file in the build is empty. The same file names the services the host
  includes (section "Included services");
- let the origin frame its own `sender.html` (no `X-Frame-Options: DENY`, no `frame-ancestors 'none'`) and send no content
  security policy that is stricter than the ones in the pages. Without the frame no language model can be asked.
  A `Permissions-Policy` must not switch off `microphone`, or answering by voice fails.

`node web/e2e-browser/static-server.mjs web/dist-browser 8820` does this for a look on the own computer.

## How it works

| Part | Where |
|---|---|
| Transport of the screens: `fetch` or the worker | `web/src/transport.ts`, `web/src/browser/client.ts` |
| What the screens show differently | `web/src/edition.ts` |
| Worker with Python, one per tab | `web/src/browser/worker.ts`, `runtime.ts` |
| Calls the FastAPI app without a server, holds the database in memory | `opensteuer_app/browser.py` |
| Database and tax rules in IndexedDB | `web/src/browser/vault.ts` |
| Page and program for a start without a network | `web/browser/sw.js` |
| Request to a language model or speech service: the frame that sends it, the worker's side of it | `web/src/browser/sender.ts`, `link.ts` |
| Photos and scans: loads the text recognition, two readings of each page | `web/src/browser/pictures.ts`, `reader.ts`, `reading.ts` |
| Runtime: which packages, from where | `scripts/browser-runtime.py` |
| Picture of the memory at the first request, and the start from it | `web/browser/snapshot.mjs`, `web/src/browser/image.ts` |

- **Saving.** Every change is written to IndexedDB before the screen gets its answer. If that fails, the change is refused with
  a message; the program never claims to have saved something it did not.
- **Two tabs.** Each tab has its own Python. A lock lets one of them work at a time, and a tab takes over the newer state
  before it answers.
- **Documents** are read in a second worker without access to the data. It ends after each file, like the child process of
  the server. The PDF of a bank is opened there too; the worker with the data only gets the words that were found.
- **Photos and scans** go the same way as on a server: Python prepares the picture (`document_worker.py`, Pillow) in the worker
  for documents, then a worker with Tesseract as WebAssembly reads it twice. Only the words reach the worker with the data
  (`POST /documents/wage-certificate/words`), where the same checks decide what is proposed ([e4a](e4a-certificate-import.md)).
  The workers run one after the other and are ended, so a phone needs the memory for one of them. A JPEG is unpacked in
  shades of grey, which takes 12 MB for 12 megapixels, and scaled down to 2,800 pixels. The files are loaded at the first
  photo, after the page has said how large they are. They lie in `reading-<hash>`, which stays the same over new versions
  of the program, and are kept; from then on it works without a network.
- **The texts of the law** ([e10](e10-law-library.md)) lie there too and are loaded with the first question about them.
- **Nothing leaves** unless somebody sets up a language model (next section) or a speech service (`docs/app/e5h-voice.md`). The content security policy of the page allows
  connections to its own origin only, also for the workers. The code sends no answers, amounts or files even there: it only
  loads files of the build.
  Text is never run as code. Typst asks for the time zone that way; `runtime.ts` answers this one question itself.
- **When Python breaks off,** the open requests fail with a message, the worker starts again and continues with the kept data.

## Language model

"Frag Batzi" can use a model with an own key or on the own computer, with the settings of the installed program. The question
goes from the browser to the provider, never through a server of the project.

**One set of rules.** Prompt, knowledge, consent, the filter for names and numbers and the check of the answer are the same
Python code. It builds the request and hands it over at the points where it would wait for the network
(`assist/network.py`): the server sends it with httpx, here the browser sends it with `fetch` and returns the answer piece by
piece. While the model writes, the other tabs can work; nothing is stored after the request has started. "Anhalten" ends the
request at the provider too.

**Which connections are open.** People enter addresses of their own, so no fixed list can name them all. Opening
`connect-src` for the page would have opened it for every worker as well. Instead a hidden frame, `sender.html`, sends:

| Part | May connect to |
|---|---|
| Page, worker with the data, worker for documents | own origin only, as before; the page may play sound it made itself (`media-src blob:`) |
| `sender.html`, one per request, gone afterwards | any `http(s)` address in its file; before it sends, it adds a policy for the one origin of the request |

A policy can only become stricter, so the browser itself holds the frame to that origin. Chromium, Firefox and WebKit do so
for names and IPv4 addresses (tried on 23.12.2026). The policy language cannot express an IPv6 address; there the frame stays
open for the one request. It follows no redirects and sends no referrer. Cookies go to the own origin only, where the login
guards the included services; every other server gets none.

- *Still protected:* a manipulated PDF or a flaw in a Python package cannot send anything. Workers cannot create frames, and
  the script of the frame does nothing inside a worker.
- *Not protected:* code that runs in the page itself could use the frame, as it could already have opened another address.
  Against that stands `script-src`, which allows no foreign scripts.

**The key** lies in IndexedDB with the other data, not encrypted: whoever uses the browser profile can use it. It is not in
the backup, error messages, log or addresses. Switching the model off deletes it, deleting everything too. After a restore the consent to
case data has to be given again.

**Providers.** Nobody asked a real provider for this; the tests use a made-up one. The table is what the documentation said on
23.12.2026.

| Provider | Questions from a page |
|---|---|
| Anthropic | allowed with the header `anthropic-dangerous-direct-browser-access`; organisations with certain data agreements are refused, which the settings say ([documentation](https://platform.claude.com/docs/en/manage-claude/authentication#browser-based-applications)) |
| OpenAI | not promised in its documentation; its own library has a switch for browsers |
| IONOS | an example in its documentation shows the needed response header; not confirmed |
| Others | depends on the server: it has to allow the origin and the headers `authorization` and `content-type` |
| Ollama | only after `OLLAMA_ORIGINS` names the address of this page; the settings show the command for each system ([documentation](https://docs.ollama.com/faq)) |
| LM Studio | only with "Enable CORS" in the settings of its server |

A phone runs no model, and an https page may not ask another computer at home over `http`. There the settings say so and lead
to the other providers.

A browser does not tell a page why a request failed, so a refusal looks like a wrong address, and the message names both.
Chrome asks before a page may reach the own computer or network. Safari does not let an https page ask a program at
`http://localhost`; the settings say so. Whether Firefox reaches another device at home over `http` is not confirmed.

## Included services

A host behind a login can include a language model and a speech service, so that invited people need no key of their own. The
gateway that keeps the keys and counts the use is not part of this repository. The program learns of it from `/host.json`:

```json
{"included": {"model": {"path": "/ki/llm", "name": "EXAMPLE-1", "operator": "Beispiel"},
              "speech": {"path": "/ki/speech", "operator": "Fish Audio"}}}
```

Either may be missing. Without the entry nothing changes anywhere. `"format": "anthropic"` in `model` says that the gateway
speaks the Messages API of Anthropic instead of the format of OpenAI.

On a page that is open to everybody the entry stands behind the login, and the open file only says where:

```json
{"members": "/ki/host.json", "signIn": "/oauth2/start"}
```

`members` answers 401 to everybody who is not signed in. They see nothing but a button to sign in on the page for the device. A
device on which somebody was signed in once renews the login by itself, once per tab. The service worker never answers for
`/oauth2/`, `/ki/`, `/passkey` and `/host.json`.

| Part | What the gateway answers |
|---|---|
| Model, format of OpenAI | `GET <path>/v1/models` (the first one is used), `POST <path>/v1/chat/completions` with streaming and tools |
| Model, format of Anthropic | `GET <path>/v1/models`, `POST <path>/v1/messages` with streaming and tools |
| Speech, paths of Fish Audio | `GET <path>/apikey/self`, `POST <path>/v1/asr`, `POST <path>/v1/tts` |
| Refusals | 401 not logged in any more, 402 the credit of the host is used up, 429 daily limit of this person, anything else counts as unavailable |

- **Where it counts.** `path` has to be a plain path; the program puts the origin of the page in front (`assist/included.py`).
  Nobody can enter one or a key for it. The program with a server and the native app never read the entry.
- **Who is asked.** Requests go to the gateway with the cookie of the login and without an `Authorization` header. The gateway
  passes them on to the operator, so here, unlike with an own key, they do go through a server of the host.
- **Consent.** One card names both receivers, in the settings, in a new chat and in the dialog for the voice. "Einverstanden" is the
  yes to both, the second button the yes to one alone. The yes belongs to the operator; another one in the entry needs a new
  yes. Case data and the special topics keep their own questions.
- **Refusals.** Each has a sentence, and the built-in help or typing goes on: after 401 the page has to be loaded again, which leads to
  the login; after 429 it goes on the next day.
- **If the entry is gone,** the built-in help answers and says so at the start of a chat, and the settings and the dialog say it too.
  The choice is kept and works again when the entry is back. `/host.json` is read once per page, before the first request to the
  assistant; if it cannot be reached, it is asked again with the next one.
- **Limits of the program** stay: at most 10 questions in a minute and 200 a day in one tab.

`web/e2e-browser/included.spec.ts` runs this with a made-up gateway behind a cookie.

## Backup

One file with the whole database and the tax rules, page `/geraet`. With a password it is encrypted with AES-256-GCM, the key
made from the password with PBKDF2-SHA-256 and 1,000,000 rounds; a forgotten password cannot be recovered. Without a
password a checksum finds a damaged file. The confirmed disclaimer
and the settings of the language model with its key belong to the device and are not part of the file. A restore checks the content first and then replaces everything on the device in
one step.

A line on the overview says that the data are only on this device as long as there are changes without a backup. What is
not part of the file, like the settings of the language model, does not count as a change. The
program asks the browser for permanent storage. Browsers may refuse, and Safari may delete the data of a page that was not
opened for a week, so the backup matters.

## What is different from the installed program

| Topic | Here | Why |
|---|---|---|
| Wage tax certificate | PDFs, photos and scans are read with the same checks; HEIC is not opened, but an iPhone hands over a JPEG | the browser runs Tesseract as WebAssembly |
| Tax certificate of a bank | only PDFs with text | the same as on a server |
| Kilometres to work | typed in | the addresses would have to go to a map service |
| Frag Batzi | the browser asks the model itself; a provider may refuse that | there is no server in between |
| New tax rules | come with the page itself | signed packages need native code, and the page is always current |
| PDF for filing | the same; loads its typesetter (26 MB) at the first use | |
| Password at the door | none | who uses the browser profile sees the data; the operating system guards it |

## Start

A start does not start Python. The build runs the program up to the first request (`web/browser/snapshot.mjs`), keeps its
memory as a file, and the browser goes on from there (`web/src/browser/image.ts`).

- **In the picture:** Python, all modules, the app with its routes, the rules and catalogues of the two latest years, each view
  asked once with an invented case. Older years are read when somebody opens them, which takes a moment once.
- **Not in the picture:** data. The invented case is thrown away before, no file is open. Secrets and random numbers must not
  come from it, because everybody would have the same ones: `reopen` in `api.py` renews the secret for answers, `awake` in
  `opensteuer_start.py` the random numbers. Whatever keeps a secret in memory later has to be renewed there too.
- **Same results.** The rules are checked when the build reads them. `browser-compare.py` starts from the same picture and
  compares every value with the native program.
- **Limits.** Pyodide can write and restore such a picture, but the options are private (`_makeSnapshot`, `_loadSnapshot`) and
  it does not support packages with native code by itself. `image.ts` loads those at the same place in the memory before Python
  runs; the build stops if a function was added that a start would not find. The version of Pyodide is fixed; after a new
  one, run the comparison and the browser tests.
- **While it loads,** a new visitor reads the landing page or the disclaimer, which stands in the build. Confirming it early is
  kept and stored as soon as the program is there. Everybody else sees how much is loaded, never pages without their data.

## Size and time

| | |
|---|---|
| First visit | about 34 MB: memory 23.3, files 5.5, Python 3.5 + 1.3, screens and fonts under 1 |
| Later, once each | reading a PDF 3.8 MB, the first photo 3.0 MB (Tesseract 0.8, German 0.9, Pillow 1.4), the PDF for filing 25.6 MB |
| Kept in the browser | the same, packed. Unpacked it would start up to 0.5 s sooner and take 100 MB more |

Measured on 23.12.2026 with headless Chromium on a 16-core machine, time until the first question can be answered:

| | Before | Now |
|---|---|---|
| Later visit, load 5 | 3.4 to 9.0 s | 1.4 s (one of eight: 3.6 s) |
| Later visit, load 12 to 25 | 14.5 and 23.1 s (load 25) | 1.4 to 6.5 s |
| First visit, 50 Mbit/s | 7.0 to 10.2 s | 6.6 to 6.9 s |
| First visit, 16 Mbit/s | 15.9 to 16.2 s | 19.3 to 21.0 s |
| First visit, disclaimer to read | 6.7 to 15.4 s | 0.3 to 0.9 s |

The picture is larger than the packages it replaces, so below about 40 Mbit/s the first visit takes longer until the first
question, while the disclaimer is there at once.

Where the time of a later visit went before (load 10 to 12) and goes now (load 5), in the worker:

| Step | Before | Now |
|---|---|---|
| Read the files | 0.02 to 0.04 s | 0.6 s, with unpacking |
| Start Python | 0.8 to 1.3 s | 0.15 to 0.35 s |
| Unpack the packages | 1.0 to 1.7 s | none |
| Import the program | 2.2 to 5.5 s | none |
| Build the app, open the data | 0.4 to 0.9 s | 0.05 to 0.1 s |
| First requests | 0.4 to 0.6 s | 0.1 s |

Firefox and WebKit of Playwright start from the picture too: later visits 1.5 s and 1.9 to 4.0 s (load 11 to 13). Real Safari,
phones and the real host were not measured.

## Versions

Python is 3.14 here. The packages are those of `uv.lock` except three that have no build for the browser on PyPI and come
from Pyodide: PyYAML 6.0.3, rpds-py 0.30.0 and Pillow 12.2.0. None does arithmetic. Equal results are checked, not assumed:

```sh
uv run python scripts/browser-compare.py   # synthetic cases, engine and API, here and in Pyodide, line by line
pnpm --dir web e2e:browser                 # the static build in a browser, with a check of every request
```

Both need `pnpm --dir web build:browser` first. They are not part of `scripts/ci.sh`, which does not download.
