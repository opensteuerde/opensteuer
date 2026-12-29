#!/usr/bin/env python3
"""Compares the engine with the expected values of a case file kept OUTSIDE the repository.

Usage: uv run python scripts/calibrate.py /path/to/case.yaml
Exit code 0: all nodes match within the tolerance, 1: deviation, 2: case refused or invalid.
Prints to the terminal only; never writes files. Format: see steuerkern.calibration.
"""

from __future__ import annotations

import sys
from pathlib import Path

from steuerkern.calibration import CalibrationError, run_file


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Usage: calibrate.py CASE.yaml", file=sys.stderr)
        return 2
    try:
        ok, report = run_file(Path(argv[1]))
    except (CalibrationError, OSError, ValueError) as error:
        print(f"calibrate: {error}", file=sys.stderr)
        return 2
    print(report)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
