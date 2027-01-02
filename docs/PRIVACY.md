# What leaves the device, and when

This describes the program, not a legal privacy notice. Whoever runs it for others writes their own.

There is no account, no analytics, no crash report and no advertising. The page loads fonts and pictures from its own address.

| When | What goes out | To whom | Switch off |
|---|---|---|---|
| You tap "Ausrechnen" for the way to work | Home and work address, then their coordinates | OpenStreetMap services (Nominatim, Valhalla) or the ones the operator set | `OPENSTEUER_GEOCODER_URL=` and `OPENSTEUER_ROUTER_URL=` empty |
| You look for new tax rules | The request for a file, nothing about you | The update server the operator set; none by default | Leave `OPENSTEUER_RULES_URL` empty |
| You ask the assistant with a cloud model you set up | Your question and general texts. Your case only after a yes, with names, addresses and numbers replaced. Religion, health, trade union and parties only after a second yes | The provider you chose | `/assistent` in the app |
| You let your own AI assistant work on the case (`opensteuer-app mcp`) | Everything it reads: names, answers, amounts. Religion, health, disability, trade union and parties only with `--sensitive` | The maker of that assistant, unless its model runs with you | Remove the entry in the assistant. Never on by itself. `/verbinden` in the app sets it up and says who gets what |
| You talk to it with a speech service you set up | Sound or the text to read | The provider you chose, after a yes | `/assistent` in the app |

Your own assistant gets names and figures as they are, not replaced like in the built-in one. What is held back can still be
guessed: a total contains every amount, also the hidden ones ([more](app/e9-assistants.md)).

Asking your browser to recognise speech can send sound to the maker of the browser. The program says so before.

## Where your data lies

| Edition | Place |
|---|---|
| Docker, from source | SQLite file on the computer. Not encrypted. Settings with an API key lie beside it, readable for you only |
| Browser | Storage of the browser on this device. Clearing the browser data deletes it |
| iPhone, iPad, Mac | Files of the app, part of the backup of the device |

A saved case and a database backup contain everything in clear text; the browser edition can protect its backup with a password.

Details: [assistant](app/e5f-assistant.md), [voice](app/e5h-voice.md), [browser edition](app/e5e-browser-edition.md),
[decision on AI and privacy](adr/0007-ai-and-privacy.md).
