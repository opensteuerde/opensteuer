# Material of others

Material of others stands here only, with licence, origin and version. Rules for taking code over: `CONTRIBUTING.md`.

## In this repository

### kt-npm-modules/income-tax: recorded answers of the BMF calculator

| | |
|---|---|
| Project | https://github.com/kt-npm-modules/income-tax |
| Licence | MIT (`LICENSES/MIT.txt`) |
| Copyright | 2025 Contributors (https://github.com/kt-npm-modules/income-tax/graphs/contributors) |
| Original | `tests/de/bmf/fixtures/2021.json` to `2026.json`, without `.html.json.gz`, commit `cbf63092939e328fcf6c081bd9137e378a8561a8` |
| Here | `pakete/steuerkern/tests/daten/bmf-est/2021.json` to `2026.json`, unchanged, taken on 16.12.2026 |
| Use | Tests of the tariff only: recorded answers of the income tax calculator of the Federal Ministry of Finance |

### Schibsted Grotesk: typeface of the PDF

| | |
|---|---|
| Project | https://github.com/schibsted/schibsted-grotesk |
| Licence | OFL-1.1 (`LICENSES/OFL-1.1.txt`) |
| Copyright | 2023 The Schibsted-Grotesk Project Authors |
| Origin | npm `@fontsource-variable/schibsted-grotesk` 5.3.1, the same typeface as in `web/` |
| Here | `pakete/app/src/opensteuer_app/filing_guide/SchibstedGrotesk-Regular.ttf`, `SchibstedGrotesk-Bold.ttf` |
| Changes | Fixed weights 400 and 700 made from the variable font, character sets latin and latin-ext joined (fontTools) |

### Official texts of tax law

| | |
|---|---|
| Sources | Statutes: https://www.gesetze-im-internet.de (Federal Ministry of Justice). Handbooks, guidelines and letters: Federal Ministry of Finance, https://esth.bundesfinanzministerium.de, https://lsth.bundesfinanzministerium.de, https://ao.bundesfinanzministerium.de, https://usth.bundesfinanzministerium.de. Headnotes: Federal Fiscal Court, https://www.bundesfinanzhof.de |
| Licence | None needed: official works, § 5 UrhG |
| Here | `pakete/app/src/opensteuer_app/law/library.json.gz`; every address with day and checksum in `scripts/law_library/sources.tsv` |
| Changes | Excerpts: menus, file plan numbers and passages with out-of-date amounts left out, cuts marked with "[…]"; an index added |

## Loaded when building

Python packages are listed in `uv.lock`, packages for the page in `pnpm-lock.yaml`. The built page contains the licence texts of
its packages in `licences.txt`; installed Python packages carry theirs in `*.dist-info/licenses/`.

### Only in the browser edition

`scripts/browser-runtime.py` loads these with fixed hashes, and `web/dist-browser` contains them.

| Material | Licence | Origin |
|---|---|---|
| Pyodide 314.0.8 | MPL-2.0 | https://github.com/pyodide/pyodide (release `pyodide-core-314.0.8.tar.bz2`), unchanged; the WASM module compressed with gzip |
| CPython 3.14.2, standard library | PSF-2.0 | Part of Pyodide, compiled to bytecode |
| Python packages of `uv.lock` | by package | PyPI; the licence text of each package lies in the delivered archives under `*.dist-info/licenses/` |
| PyYAML 6.0.3 (MIT), rpds-py 0.30.0 (MIT) | see left | Build of Pyodide |
| typst 0.15.2 (Python binding) with Typst | Apache-2.0 | PyPI, for the PDF only |
| Pillow 12.2.0 | MIT-CMU | Build of Pyodide, for photos and scans only |
| pypdfium2 5.16.0 with PDFium | Apache-2.0, BSD-3-Clause | PyPI, for reading PDFs only |
| tesseract-wasm 0.11.0 | BSD-2-Clause | npm, for photos and scans only; contains Tesseract (Apache-2.0) and Leptonica (BSD-2-Clause) |
| German model `deu.traineddata` | Apache-2.0 | https://github.com/tesseract-ocr/tessdata_fast 4.1.0, unchanged, compressed with gzip |

The licence texts of the last two lie in the build under `reading-<hash>/LICENSES.txt`.

## Services

Way to work: data of OpenStreetMap, © OpenStreetMap contributors, ODbL. Loaded on request only and never part of the program.
