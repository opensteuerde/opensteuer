"""Checks that every relative link and every path in backticks of the documents leads to a file."""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")
PATH = re.compile(
    r"`((?:docs|scripts|web|pakete|native|regeln|tipps)/[\w./-]+"
    r"\.(?:md|py|sh|tsx?|css|yaml|json|swift|mjs|yml))`"
)
# Made by a build or by the person who runs it, so not in a fresh copy.
MADE = ("native/Page", "native/build", "web/dist")


def broken(document: Path) -> list[str]:
    text = document.read_text(encoding="utf-8")
    links = [x for x in LINK.findall(text) if "://" not in x and not x.startswith(("mailto:", "../blob/"))]
    paths = [x for x in PATH.findall(text) if not x.startswith(MADE)]
    missing = [x for x in links if not (document.parent / x).exists()]
    return missing + [x for x in paths if not (ROOT / x).exists()]


def main() -> int:
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "*.md"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    documents = [ROOT / name for name in listed.stdout.splitlines() if (ROOT / name).exists()]
    if not documents:
        print("No documents found", file=sys.stderr)
        return 1
    errors = [f"{d.relative_to(ROOT)}: {target}" for d in documents for target in broken(d)]
    print("\n".join(errors) or f"{len(documents)} documents, all links lead somewhere")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
