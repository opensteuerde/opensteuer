"""Checks the texts for the App Store, and the pictures if a folder is given: `check.py [FOLDER]`.

Limits read on 1 January 2027 in the help of App Store Connect ("Platform version information",
"App information", "Screenshot specifications").
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
# Characters, except for the two that Apple counts in bytes.
LIMITS = {
    "name": 30,
    "subtitle": 30,
    "promotional_text": 170,
    "description": 4000,
    "release_notes": 4000,
    "keywords": 100,
    "support_url": 255,
    "marketing_url": 255,
    "privacy_url": 255,
}
BYTES = {"keywords", "review-notes"}
REVIEW_NOTES = 4000
PICTURES = {"iphone": (1320, 2868), "ipad": (2064, 2752), "mac": (2880, 1800)}
EACH = range(1, 11)
# Prices, other systems, and names of others have no place in the texts (2.3.7, 2.3.10).
OTHERS = "android|windows|chatgpt|openai|claude|wiso|taxfix"
BANNED = re.compile(rf"kostenlos|gratis|\d\s?€|{OTHERS}|[\u2013\u2014]", re.IGNORECASE)


def length(field: str, text: str) -> int:
    return len(text.encode()) if field in BYTES else len(text)


def texts() -> list[str]:
    found = []
    for folder in (HERE.joinpath("ios", "de-DE"), HERE.joinpath("macos", "de-DE")):
        where = folder.parent.name
        for field, limit in LIMITS.items():
            path = folder.joinpath(f"{field}.txt")
            text = path.read_text("utf-8").strip() if path.is_file() else ""
            if not text:
                found.append(f"{where}/{field}: missing")
            elif length(field, text) > limit:
                found.append(f"{where}/{field}: {length(field, text)} of {limit}")
            if field.endswith("_url") and not text.startswith("https://"):
                found.append(f"{where}/{field}: no https address")
            if not field.endswith("_url") and (word := BANNED.search(text)):
                found.append(f"{where}/{field}: {word[0]!r} has no place there")
        words = folder.joinpath("keywords.txt").read_text("utf-8").strip().split(",")
        name = folder.joinpath("name.txt").read_text("utf-8").lower()
        for word in words:
            if len(word) < 3 or word != word.strip() or words.count(word) > 1 or word in name:
                found.append(f"{where}/keywords: {word!r} is wasted")
    notes = HERE.joinpath("review-notes.txt").read_text("utf-8").strip()
    if length("review-notes", notes) > REVIEW_NOTES:
        found.append(f"review-notes: {length('review-notes', notes)} of {REVIEW_NOTES} bytes")
    return found


def pictures(folder: Path) -> list[str]:
    found = []
    for device, size in PICTURES.items():
        files = sorted(folder.joinpath(device).glob("*.png"))
        if len(files) not in EACH:
            found.append(f"{device}: {len(files)} pictures")
        for file in files:
            with Image.open(file) as picture:
                if picture.size != size:
                    found.append(f"{device}/{file.name}: {picture.size}, not {size}")
                if picture.mode != "RGB":
                    found.append(f"{device}/{file.name}: {picture.mode}, no transparency allowed")
    return found


def main() -> None:
    found = texts() + (pictures(Path(sys.argv[1])) if len(sys.argv) > 1 else [])
    for problem in found:
        print(problem)
    print("App Store: " + (f"{len(found)} problems" if found else "ok"))
    sys.exit(bool(found))


if __name__ == "__main__":
    main()
