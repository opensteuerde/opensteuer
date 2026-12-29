# E5b New rules without a new program ("Aktualisieren")

Every value of the law, every question, text, tip and form line belongs to a tax year and lies in a file: `regeln/<year>/`
and `pakete/app/src/opensteuer_app/catalogue/`. An installed program can load newer files of both when its owner presses
the button on `/aktualisieren`.

## Package

A zip file with `manifest.json`, `manifest.sig` (Ed25519 over the exact bytes of the manifest) and the files. The manifest
names version (a date), level, years, the changes in plain German, invented example cases with their results, and the
SHA-256 of each file. It always holds the complete data, never a difference.

- **Level** (`rule_data.LEVEL`) says which files this program code can read. Raise it with every change of the code that
  needs other files, for example a new fact key that the engine reads. Programs only take packages of their own level; the
  page asks for a new program version when the server only has later levels.
- **Before a package counts** it must have a trusted signature, contain exactly the listed files, load completely for all
  its years and reproduce its examples to the cent. Otherwise nothing changes.
- **What it does to the own returns** is calculated with old and new rules and shown before the switch.
- **Going back** to the version before is one button, down to the rules that came with the program.
- **Filed returns** keep the rules they were calculated with (`updates.freeze`, `assessment.rules_version`): the data are
  copied beside the database, so that later programs of the same level still find them.
- A request sees one data set from start to end (`rule_data.using`), also when another one is switched on meanwhile.
- A later program with newer rules of its own wins over an older package.

## Server

Static files: `index.json` and the packages. The program asks only when the button is pressed. It sends no parameter, no
identifier and no version; the server sees an IP address and the time, as with every download. The list is not signed: a
false server can hide a package, but not bring in another one.

| Variable | Meaning |
|---|---|
| `OPENSTEUER_RULES_URL` | Folder with `index.json`; empty: only from a file |
| `OPENSTEUER_RULES_KEYS` | More public keys (base64, comma separated) for packages of one's own |
| `OPENSTEUER_RULES_DIR` | Where packages are kept; default: `rules` beside the SQLite file |

## Making a release

```sh
uv run python -m opensteuer_app.rule_package build --version 2027.01.15 --notes notes.yaml --key FILE --out DIR
```

`notes.yaml` is a list of `{year: 2026, text: "…"}`, at most 160 characters each, in plain German. Set `BUNDLED_VERSION` to
the same date. `DIR` is what the server delivers. The private key is never in the repository; whoever has it can change
what every installation calculates, so it belongs offline. `rule_package key FILE` makes a new one; its public part goes
into `updates.RELEASE_KEYS`. Keep the old key in the list until all installations know the new one.

## Not in store apps

Apple allows no downloaded code that changes features. Rule files are data, but until a review has accepted this, builds
for the App Store ship without `OPENSTEUER_RULES_URL` and get new rules with an app update.
