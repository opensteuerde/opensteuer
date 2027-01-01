#!/usr/bin/env bash
# Einzige Wahrheit für die Prüfstufen. Die voneinander unabhängigen Gruppen laufen gleichzeitig; jede bricht beim
# ersten Fehler ab, und schlägt eine fehl, ist das Ergebnis nicht grün.
# Eine Teststufe, in der kein Test läuft (oder einer übersprungen wird), meldet nicht grün.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
# The summaries of the test runners are read below, and colour codes would hide the numbers.
export NO_COLOR=1

arbeit="$(mktemp -d)"
trap 'rm -rf "$arbeit"' EXIT

stufe() { printf '\n== %s ==\n' "$1"; }

pytest_stufe() {
  local name="$1"
  shift
  stufe "$name"
  : >"$ausgabe"
  if ! uv run --locked pytest -q -p no:cacheprovider "$@" 2>&1 | tee "$ausgabe"; then
    echo "FEHLER: $name fehlgeschlagen" >&2
    exit 1
  fi
  local bestanden
  bestanden="$(grep -Eo '[0-9]+ passed' "$ausgabe" | tail -1 | grep -Eo '[0-9]+' || true)"
  if [ -z "$bestanden" ] || [ "$bestanden" -eq 0 ]; then
    echo "FEHLER: $name: es lief kein Test" >&2
    exit 1
  fi
  if grep -Eq '[0-9]+ (skipped|xfailed|xpassed|deselected)' "$ausgabe"; then
    echo "FEHLER: $name: übersprungene oder abgewählte Tests" >&2
    exit 1
  fi
  echo "$name: $bestanden Tests bestanden"
  ZAEHLER="${ZAEHLER:-}$name=$bestanden "
}

web_stufe() {
  local name="$1"
  shift
  stufe "$name"
  (cd web && "$@")
}

gruppe_statisch() {
stufe "ruff check"
uv run --locked ruff check .

stufe "ruff format --check"
uv run --locked ruff format --check .

stufe "pruefe-geld"
uv run --locked python scripts/pruefe-geld.py

stufe "pruefe-platzhalter"
uv run --locked python scripts/pruefe-platzhalter.py

stufe "pruefe-schemas"
uv run --locked python scripts/pruefe-schemas.py

stufe "check-links"
uv run --locked python scripts/check-links.py

stufe "reuse lint"
uv run --locked reuse lint
}

gruppe_bmf() {
pytest_stufe "pytest bmf-fixtures" pakete/steuerkern/tests/test_bmf_fixtures.py
}

gruppe_kern() {
pytest_stufe "pytest uebrige" pakete/steuerkern/tests --ignore=pakete/steuerkern/tests/test_bmf_fixtures.py
}

# Every third file of the app tests; together the three groups hold all of them.
app_drittel() {
  local alle dateien=() i
  mapfile -t alle < <(find pakete/app/tests -name 'test_*.py' | sort)
  for i in "${!alle[@]}"; do
    if [ $((i % 3)) -eq "$1" ]; then dateien+=("${alle[$i]}"); fi
  done
  pytest_stufe "pytest app $(($1 + 1))/3" "${dateien[@]}"
}
gruppe_app1() { app_drittel 0; }
gruppe_app2() { app_drittel 1; }
gruppe_app3() { app_drittel 2; }

gruppe_web() {
stufe "web install"
pnpm install --frozen-lockfile

web_stufe "web typecheck" pnpm run typecheck

stufe "web vitest"
: >"$ausgabe"
if ! (cd web && pnpm exec vitest run) 2>&1 | tee "$ausgabe"; then
  echo "FEHLER: web vitest fehlgeschlagen" >&2
  exit 1
fi
web_tests="$(grep -E '^ +Tests ' "$ausgabe" | grep -Eo '[0-9]+ passed' | grep -Eo '[0-9]+' || true)"
if [ -z "$web_tests" ] || [ "$web_tests" -eq 0 ]; then
  echo "FEHLER: web vitest: es lief kein Test" >&2
  exit 1
fi
if grep -Eq '[0-9]+ (skipped|to[d]o|failed)' "$ausgabe"; then
  echo "FEHLER: web vitest: übersprungene Tests" >&2
  exit 1
fi
ZAEHLER="${ZAEHLER:-}web=$web_tests "

web_stufe "web build" pnpm run build
web_stufe "web site" env OPENSTEUER_OPERATOR=site/operator.example.json node site/build.mjs
web_stufe "web site, launched" env OPENSTEUER_OPERATOR=site/operator.launched.example.json node site/build.mjs

stufe "web e2e (Playwright)"
browsers="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
chromium_revision="$(cd web && node -e "const p=require('path');const d=p.dirname(require.resolve('playwright-core/package.json',{paths:[require.resolve('@playwright/test')]}));console.log(require(p.join(d,'browsers.json')).browsers.find(x=>x.name==='chromium').revision)")"
if [ ! -d "$browsers/chromium-$chromium_revision" ] || [ ! -d "$browsers/chromium_headless_shell-$chromium_revision" ]; then
  echo "FEHLER: Playwright-Browser chromium-$chromium_revision fehlt in $browsers (kein Download in der CI)." >&2
  echo "Einmalig lokal installieren: (cd web && pnpm exec playwright install chromium)" >&2
  exit 1
fi
# Each part has its own server and database; the parts split the tests between them.
local teil teile=3 e2e_tests e2e_summe=0 e2e_rot=0
local -A e2e_pid
for ((teil = 1; teil <= teile; teil++)); do
  (cd web && PLAYWRIGHT_JSON_OUTPUT_NAME="$arbeit/e2e-$teil.json" pnpm exec playwright test --shard="$teil/$teile") \
    >"$arbeit/e2e-$teil.log" 2>&1 &
  e2e_pid[$teil]=$!
done
for ((teil = 1; teil <= teile; teil++)); do
  wait "${e2e_pid[$teil]}" || e2e_rot=1
  cat "$arbeit/e2e-$teil.log"
  e2e_tests="$(node -e "const s=JSON.parse(require('fs').readFileSync(process.argv[1],'utf8')).stats;console.log(s.unexpected+s.skipped+s.flaky===0?s.expected:0)" "$arbeit/e2e-$teil.json" || true)"
  if [ -z "$e2e_tests" ] || [ "$e2e_tests" -eq 0 ]; then
    echo "FEHLER: web e2e $teil/$teile: fehlgeschlagen oder ohne Test" >&2
    e2e_rot=1
  fi
  e2e_summe=$((e2e_summe + ${e2e_tests:-0}))
done
if [ "$e2e_rot" -ne 0 ]; then
  echo "FEHLER: web e2e fehlgeschlagen" >&2
  exit 1
fi
ZAEHLER="${ZAEHLER:-}e2e=$e2e_summe "
}

# Jede Gruppe läuft in einer eigenen Subshell mit eigenem Protokoll; `set -e` gilt darin weiter.
# With names of groups as arguments only those run; the result then says so and stands for no full run.
alle_gruppen=(statisch bmf kern app1 app2 app3 web)
gruppen=("${@:-${alle_gruppen[@]}}")
for g in "${gruppen[@]}"; do
  [[ " ${alle_gruppen[*]} " == *" $g "* ]] || { echo "FEHLER: unbekannte Gruppe $g" >&2; exit 1; }
done
declare -A pid
uv sync --locked --all-packages --all-extras --all-groups --quiet
for g in "${gruppen[@]}"; do
  (
    set -euo pipefail
    ausgabe="$arbeit/$g.stufe"
    ZAEHLER=""
    "gruppe_$g"
    printf '%s' "$ZAEHLER" >"$arbeit/$g.zaehler"
  ) >"$arbeit/$g.log" 2>&1 &
  pid[$g]=$!
done

fehler=0
for g in "${gruppen[@]}"; do
  status=0
  wait "${pid[$g]}" || status=$?
  cat "$arbeit/$g.log"
  if [ "$status" -ne 0 ] || [ ! -f "$arbeit/$g.zaehler" ]; then
    printf '\nFEHLER: Gruppe %s (Status %s)\n' "$g" "$status"
    fehler=1
  fi
done
if [ "$fehler" -ne 0 ]; then
  printf '\nCI ROT.\n'
  exit 1
fi

if [ $# -gt 0 ]; then
  printf '\nTeilprüfung grün: %s\n' "$*"
  exit 0
fi

printf '\nCI grün. %s\n' "$(cat "$arbeit"/{bmf,kern,app1,app2,app3,web}.zaehler)"
