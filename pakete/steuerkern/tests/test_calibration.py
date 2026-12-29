"""Calibration harness: format, refusal of case files inside the repository, deviations, exit codes."""

from __future__ import annotations

import shutil
import sys
from decimal import Decimal as D
from pathlib import Path

import pytest
from steuerkern.calibration import CalibrationError, load_case, repository_root, run_case, run_file

CASE = Path(__file__).parent / "cases" / "synthetic-single.yaml"
sys.path.insert(0, str(repository_root() / "scripts"))
import calibrate  # noqa: E402


@pytest.fixture
def case(tmp_path: Path) -> Path:
    """A copy outside the repository (the harness refuses case files inside it)."""
    target = tmp_path / "case.yaml"
    shutil.copy(CASE, target)
    return target


def test_matching_case_is_ok(case: Path) -> None:
    ok, report = run_file(case)
    assert ok
    assert "total_income" in report
    assert "DEVIATION" not in report


def test_case_inside_the_repository_is_refused() -> None:
    with pytest.raises(CalibrationError, match="inside the repository"):
        run_file(CASE)


def test_symlink_into_the_repository_is_refused(tmp_path: Path) -> None:
    link = tmp_path / "link.yaml"
    link.symlink_to(CASE)
    with pytest.raises(CalibrationError, match="inside the repository"):
        run_file(link)


def test_deviation_is_reported_with_the_difference(case: Path) -> None:
    case.write_text(case.read_text().replace("total_income: 38770", "total_income: 38769"))
    assessment, expected, tolerance = load_case(case)
    (first, second) = run_case(assessment, expected, tolerance)
    assert first.ok and not second.ok
    assert second.difference == D("1")  # actual 38,770 - expected 38,769


def test_tolerance_accepts_small_differences(case: Path) -> None:
    case.write_text(case.read_text().replace("total_income: 38770", "total_income: 38769.50"))
    case.write_text(case.read_text().replace('tolerance: "0.00"', 'tolerance: "0.50"'))
    ok, _ = run_file(case)
    assert ok


def test_unknown_node_is_a_deviation(case: Path) -> None:
    case.write_text(case.read_text() + "  no_such_node: 1\n")
    assessment, expected, _ = load_case(case)
    assert not run_case(assessment, expected)[-1].ok


def test_floats_in_the_case_stay_text(case: Path) -> None:
    _, expected, _ = load_case(case)
    assert expected["sum_of_income"] == D("38770.00")


def test_script_exit_codes(case: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert calibrate.main(["calibrate.py", str(case)]) == 0
    case.write_text(case.read_text().replace("total_income: 38770", "total_income: 1"))
    assert calibrate.main(["calibrate.py", str(case)]) == 1
    assert calibrate.main(["calibrate.py", str(CASE)]) == 2
    assert "inside the repository" in capsys.readouterr().err


def test_harness_writes_no_files(case: Path) -> None:
    before = sorted(p.name for p in case.parent.iterdir())
    run_file(case)
    assert sorted(p.name for p in case.parent.iterdir()) == before


@pytest.mark.parametrize(
    "change",
    [
        ("total_income: 38770", "total_income: .nan"),
        ("total_income: 38770", "total_income: .inf"),
        ('tolerance: "0.00"', 'tolerance: "NaN"'),
    ],
)
def test_non_finite_numbers_exit_with_2(case: Path, change: tuple[str, str]) -> None:
    case.write_text(case.read_text().replace(*change))
    assert calibrate.main(["calibrate.py", str(case)]) == 2


def test_broken_yaml_exits_with_2(case: Path) -> None:
    case.write_text("assessment: [unclosed\n")
    assert calibrate.main(["calibrate.py", str(case)]) == 2


def test_validation_errors_do_not_echo_input_values(case: Path, capsys: pytest.CaptureFixture[str]) -> None:
    case.write_text(
        case.read_text().replace(
            "{key: src.s1.gross_wage, value: 40000, origin: user}",
            "{key: src.s1.gross_wage, value: 40000, origin: SECRETVALUE777}",
        )
    )
    assert calibrate.main(["calibrate.py", str(case)]) == 2
    out = capsys.readouterr()
    assert "SECRETVALUE777" not in out.out + out.err
    assert "origin" in out.err
