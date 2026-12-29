"""Rule files are read once, and a changed file still counts at once."""

from __future__ import annotations

import shutil
from decimal import Decimal
from pathlib import Path

from steuerkern.parameters import load_parameters
from steuerkern.regeln import regelverzeichnis


def test_a_changed_rule_file_is_read_again(tmp_path: Path) -> None:
    rules = tmp_path / "regeln"
    shutil.copytree(regelverzeichnis() / "schema", rules / "schema")
    shutil.copytree(regelverzeichnis() / "2025", rules / "2025")
    file = rules / "2025" / "filing.yaml"
    before = load_parameters(2025, rules)
    months = before.get("filing.adviser_months").value
    assert isinstance(months, Decimal)
    text = file.read_text(encoding="utf-8")
    head, tail = text.split("adviser_months:", 1)
    file.write_text(head + "adviser_months:" + tail.replace(f'"{months}"', '"999"', 1), encoding="utf-8")

    assert load_parameters(2025, rules).get("filing.adviser_months").value == Decimal("999")
    assert before.get("filing.adviser_months").value == months


def test_a_reader_cannot_change_the_values_of_the_next_one() -> None:
    first = load_parameters(2025)
    first.items.clear()
    assert load_parameters(2025).items
