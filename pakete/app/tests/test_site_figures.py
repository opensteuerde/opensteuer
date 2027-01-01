"""The figures on the public site are those of the rules and the engine."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def test_site_figures_are_current() -> None:
    root = Path(__file__).parents[3]
    result = subprocess.run(
        [sys.executable, str(root / "scripts" / "site-figures.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
