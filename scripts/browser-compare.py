"""Compares the browser edition with the native program: same cases, same text of every value, or it fails.

Usage: uv run python scripts/browser-compare.py [test file ...]

The cases are the synthetic ones of the kernel tests: every `calculate` call in tests/test_cases_*.py and
tests/test_losses.py. Compared are the whole derivation of the kernel and the raw answers of the API. Needs
the runtime of scripts/browser-runtime.py and Node.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import pytest
import steuerkern

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT.joinpath("pakete", "steuerkern", "tests")
sys.path.insert(0, str(ROOT.joinpath("web", "browser")))

from compared import compared  # noqa: E402


class _Recorder:
    """Notes each assessment the tests calculate. Those with rules of their own are left out."""

    def __init__(self) -> None:
        self.cases: list[str] = []
        self._calculate = steuerkern.calculate

    def __call__(self, assessment: Any, **options: Any) -> Any:
        if options.get("rules_directory") is None:
            text = assessment.model_dump_json()
            if text not in self.cases:
                self.cases.append(text)
        return self._calculate(assessment, **options)


def main() -> None:
    files = sys.argv[1:] or [*map(str, sorted(TESTS.glob("test_cases_*.py"))), str(TESTS / "test_losses.py")]
    recorder = _Recorder()
    steuerkern.calculate = recorder  # type: ignore[assignment]
    if pytest.main(["-q", "-p", "no:cacheprovider", *files]) != 0:
        raise SystemExit("The native tests failed already")
    steuerkern.calculate = recorder._calculate
    native = asyncio.run(compared(recorder.cases))

    with tempfile.TemporaryDirectory() as folder:
        cases, out = Path(folder, "cases.json"), Path(folder, "out.json")
        cases.write_text(json.dumps(recorder.cases), encoding="utf-8")
        subprocess.run(["node", ROOT.joinpath("web", "browser", "compare.mjs"), cases, out], check=True)
        answer = json.loads(out.read_text(encoding="utf-8"), parse_float=str)

    different = 0
    for number, (ours, theirs) in enumerate(zip(native, answer["lines"], strict=True)):
        pairs = [(a, b) for a, b in zip(ours, theirs, strict=False) if a != b]
        different += len(pairs) + abs(len(ours) - len(theirs))
        for a, b in pairs[:3]:
            print(f"case {number}\n  native:  {a[:300]}\n  browser: {b[:300]}")
    lines = sum(map(len, native))
    taken = sum(any(line.startswith("result 200") for line in case) for case in native)
    print(f"{len(native)} cases ({taken} also through the API), {lines} lines, {different} differences")
    print(f"Python {sys.version.split()[0]} and {answer['python']} (Pyodide)")
    if different or not native or not taken:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
