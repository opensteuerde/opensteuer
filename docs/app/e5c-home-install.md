# E5c Install at home

## One command

Needs Docker with Compose (Docker Desktop on Windows and macOS). In the folder of this repository:

```sh
docker compose up -d
```

Then open http://localhost:8000, choose a password and start. The image brings the text recognition for photos and scans
along. It needs about 500 MB on disk and 100 MB of memory.

| Task | Command |
|---|---|
| New program version | `git pull && docker compose up -d --build` |
| New tax rules only | in the program: "Steuerregeln aktualisieren" |
| Back up everything | `docker compose stop && docker run --rm -v opensteuer_data:/data -v "$PWD":/to alpine tar czf /to/opensteuer-backup.tgz -C /data . && docker compose start` |
| Restore | the same with `tar xzf /to/opensteuer-backup.tgz -C /data` |
| Password forgotten | `docker compose exec opensteuer opensteuer-app set-password` |
| Another port | `OPENSTEUER_PORT=9000 docker compose up -d` |

The backup holds the tax data in clear text; store it like the papers themselves.

## For several devices at home

`compose.yaml` opens the program only on the computer it runs on. For phones and other computers in the same network change
the port to `"8000:8000"`. Without https the password crosses the home network in clear text, so for permanent use put a
reverse proxy with a certificate in front. Do not open the port to the internet.

## The password

- On a loopback address (`opensteuer-app serve` without `--host`) nothing is asked: who sits at the computer sees the files
  anyway. On every other address all routes of the API need a session (`access.py`), also with `--password`.
- Whoever opens the page first chooses the password, at least ten characters. It is stored as a scrypt hash. This only works
  under an address of the home network (an IP address, a name without a dot, `.local`, `.lan`, `.fritz.box` and the like) or a
  name given with `--allowed-host`: a foreign page could point its own name to this computer and be faster than the owner.
- `set-password` replaces a forgotten password at the computer itself, so the door is never open again once it was closed.
- After five wrong tries the pause between two tries doubles, up to five minutes, for everybody: behind a proxy all
  visitors have one address.
- The session is a signed cookie (HttpOnly, SameSite=Strict, 30 days). A new password ends all sessions.
- With a password every host name is accepted. The host check protects a program without login against pages that point
  their own name to this computer; such a page has no session here.

## Editions

| Edition | What it is |
|---|---|
| At home (this repository) | Everything, on the own computer. An AI model only if its owner enters one |
| Browser | The same program as static files, runs and stores in the browser (`e5e-browser-edition.md`) |
| Hosted | The same code with accounts, our AI key and contracts in a separate private package |
| iPhone, iPad, Mac | The browser edition in a native window (`e6-native-app.md`) |

An AI key of ours never goes into a program that people install: everybody could read it there.
