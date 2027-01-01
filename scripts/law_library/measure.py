"""How often the search finds the right section for questions in everyday words (docs/app/e10-law-library.md).

Usage: uv run python scripts/law_library/measure.py [--misses] [--without-table] [year …]
"""

from __future__ import annotations

import argparse
from pathlib import Path

import yaml
from opensteuer_app import library

QUESTIONS = Path(__file__).resolve().parents[2].joinpath("pakete", "app", "tests", "law_questions.yaml")


def rank(ask: str, wanted: list[str], year: int) -> int:
    """Place of the first right hit among the first five, 0 if there is none."""
    for place, hit in enumerate(library.search(ask, year, 5), 1):
        if any(library.covers(hit, citation) for citation in wanted):
            return place
    return 0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--misses", action="store_true", help="name the tuned questions whose first hit is not the right one"
    )
    parser.add_argument(
        "--without-table", action="store_true", help="search without the table of everyday words"
    )
    parser.add_argument("years", nargs="*", type=int, default=[2023, 2024, 2025, 2026])
    args = parser.parse_args()
    loaded = library.loaded()
    assert loaded is not None
    if args.without_table:
        loaded.entries = []
    for year in args.years:
        for name, questions in yaml.safe_load(QUESTIONS.read_text(encoding="utf-8")).items():
            ranks = [rank(question["ask"], question["law"], year) for question in questions]
            first, three = ranks.count(1), sum(1 for place in ranks if 0 < place <= 3)
            shares = f"{100 * first // len(ranks)} % at 1, {100 * three // len(ranks)} % within 3"
            print(f"{year} {name}: {first} and {three} of {len(ranks)}, {shares}")
            if args.misses and name == "tuned":
                for question, place in zip(questions, ranks, strict=True):
                    if place != 1:
                        found = [hit.citation for hit in library.search(question["ask"], year, 3)]
                        print(f"  {place or '-'} {question['ask']}: {found}")


if __name__ == "__main__":
    main()
