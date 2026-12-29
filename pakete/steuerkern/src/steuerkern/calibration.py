"""Calibration harness: compare the engine with expected values of a case file (for example a notice).

A case file is YAML outside the repository (real taxpayer data never belongs in it):

    year: 2026                     # must equal assessment.year
    tolerance: "0.00"              # optional, EUR per node, default 0
    assessment: { ... }            # the serialised model (Assessment.model_dump form)
    expected:                      # node name -> expected amount
      total_income: "41500"
      assessed_income_tax: "6120"

The harness never writes files and refuses case files inside the repository (symlinks resolved).
Numbers in the file are read as text (never float); write dates as quoted strings.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

import steuerkern.nodes  # noqa: F401  (registers the nodes)
from steuerkern.calculation import calculate
from steuerkern.model import Assessment

__all__ = ["CalibrationError", "NodeComparison", "load_case", "repository_root", "run_case", "run_file"]


class CalibrationError(Exception):
    """The case file is refused or invalid."""


@dataclass(frozen=True, slots=True)
class NodeComparison:
    node: str
    expected: Decimal
    actual: Decimal | None
    difference: Decimal | None
    ok: bool
    note: str = ""


class _TextLoader(yaml.SafeLoader):
    """Safe loader that keeps floats and timestamps as text (amounts must never become float)."""


def _as_text(loader: yaml.SafeLoader, node: yaml.Node) -> str:
    return str(loader.construct_scalar(node))  # type: ignore[arg-type]


_TextLoader.add_constructor("tag:yaml.org,2002:float", _as_text)
_TextLoader.add_constructor("tag:yaml.org,2002:timestamp", _as_text)


def repository_root() -> Path:
    """The repository root: the nearest parent of this file that holds `AGENTS.md` and `regeln`."""
    for parent in Path(__file__).resolve().parents:
        if parent.joinpath("AGENTS.md").exists() and parent.joinpath("regeln").is_dir():
            return parent
    raise CalibrationError("Repository root not found")


def _check_outside_repository(path: Path) -> Path:
    resolved = path.resolve(strict=True)
    root = repository_root().resolve()
    if resolved == root or root in resolved.parents:
        raise CalibrationError(f"Refused: {resolved} is inside the repository; keep case files outside")
    return resolved


def load_case(path: Path) -> tuple[Assessment, dict[str, Decimal], Decimal]:
    """Reads a case file: (assessment, expected amounts, tolerance)."""
    resolved = _check_outside_repository(path)
    try:
        data: Any = yaml.load(resolved.read_text(encoding="utf-8"), Loader=_TextLoader)
    except yaml.YAMLError as error:
        raise CalibrationError(f"The case is not valid YAML ({type(error).__name__})") from None
    if not isinstance(data, dict) or "assessment" not in data or "expected" not in data:
        raise CalibrationError("The case needs the keys `assessment` and `expected`")
    try:
        assessment = Assessment.model_validate(data["assessment"])
    except ValidationError as error:
        # Field paths and error types only: the messages would echo amounts and ids of the case.
        details = "; ".join(
            f"{'.'.join(str(part) for part in e['loc'])}: {e['type']}"
            for e in error.errors(include_input=False, include_url=False, include_context=False)
        )
        raise CalibrationError(f"Invalid assessment: {details}") from None
    try:
        year_matches = "year" not in data or int(data["year"]) == assessment.year
    except (TypeError, ValueError):
        raise CalibrationError("`year` is not a number") from None
    if not year_matches:
        raise CalibrationError("`year` differs from `assessment.year`")
    try:
        expected = {str(name): Decimal(str(value)) for name, value in dict(data["expected"]).items()}
        tolerance = Decimal(str(data.get("tolerance", "0")))
    except (InvalidOperation, TypeError, ValueError):
        raise CalibrationError("Invalid number in the case") from None
    if not tolerance.is_finite() or not all(v.is_finite() for v in expected.values()):
        raise CalibrationError("Numbers in the case must be finite")
    if tolerance < 0 or not expected:
        raise CalibrationError("The tolerance must not be negative and `expected` must not be empty")
    return assessment, expected, tolerance


def run_case(
    assessment: Assessment, expected: dict[str, Decimal], tolerance: Decimal = Decimal(0)
) -> list[NodeComparison]:
    """Calculates and compares every expected node; a missing or failed node is a deviation."""
    result = calculate(assessment, trace=False)
    comparisons: list[NodeComparison] = []
    for node, wanted in expected.items():
        value = result.values.get(node)
        if value is None or not hasattr(value, "betrag"):
            comparisons.append(NodeComparison(node, wanted, None, None, False, "not computed"))
            continue
        actual: Decimal = value.betrag
        difference = actual - wanted
        comparisons.append(NodeComparison(node, wanted, actual, difference, abs(difference) <= tolerance))
    return comparisons


def format_report(comparisons: list[NodeComparison]) -> str:
    lines = [f"{'node':<28}{'expected':>16}{'actual':>16}{'difference':>14}  result"]
    for c in comparisons:
        actual = "-" if c.actual is None else str(c.actual)
        difference = "-" if c.difference is None else f"{c.difference:+}"
        lines.append(
            f"{c.node:<28}{c.expected!s:>16}{actual:>16}{difference:>14}  {'ok' if c.ok else 'DEVIATION'}"
            + (f" ({c.note})" if c.note else "")
        )
    return "\n".join(lines)


def run_file(path: Path) -> tuple[bool, str]:
    """Runs a case file: (all ok, printable report). Writes nothing."""
    assessment, expected, tolerance = load_case(path)
    comparisons = run_case(assessment, expected, tolerance)
    return all(c.ok for c in comparisons), format_report(comparisons)
