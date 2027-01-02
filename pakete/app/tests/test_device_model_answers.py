"""What the person sees of the recorded answers of the real model (device_model/answers.json).

The answers come from a Mac, see device_model/evaluate.py. A change of the checks that lets a wrong amount
through shows up here without one.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from assistant_fake import VARIABLES
from device_model import evaluate
from device_model.evaluate import READY, RECORDED, Events, Grade, Shell, ask, invented_case
from opensteuer_app import browser
from test_browser import _prepared  # noqa: F401


class Replay:
    """Says to each question what the real model said to it."""

    def __init__(self) -> None:
        self.kept: dict[str, Any] | None = None

    def __call__(self, sent: dict[str, Any]) -> Events:
        if sent["task"] == "status":
            return [READY]
        # A question about taxes gets other fields than a sentence that tells an answer.
        if self.kept is None or ("quellen" in self.kept) != bool(sent["sources"]):
            return [{"type": "error", "reason": "refused"}]
        return evaluate.replay(sent, self.kept)


@pytest.fixture
def graded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Callable[[list[dict[str, Any]], Callable[[dict[str, Any], Events], Grade]], dict[str, Grade]]]:
    for name in VARIABLES:
        monkeypatch.delenv(f"OPENSTEUER_ASSISTANT_{name}", raising=False)
    # The recordings are about what the model writes, so the checked answers do not step in before it.
    monkeypatch.setattr("opensteuer_app.assist.answers.checked_answer", lambda message, year: None)
    recorded = json.loads(RECORDED.read_text())
    replay = Replay()
    shell, app = Shell(replay), browser.Device(str(tmp_path / "one"))
    case = invented_case(app, shell)

    def grade(
        items: list[dict[str, Any]], how: Callable[[dict[str, Any], Events], Grade]
    ) -> dict[str, Grade]:
        found = {}
        for item in items:
            replay.kept = recorded.get(item["id"])
            found[item["id"]] = how(item, ask(app, shell, case, item))
        return found

    yield grade


def _wrong(grades: dict[str, Grade]) -> dict[str, Grade]:
    return {name: grade for name, grade in grades.items() if grade.mark == "wrong"}


def test_no_recorded_answer_shows_something_wrong(graded: Any) -> None:
    grades = graded(evaluate.questions(), evaluate.grade_question)
    assert _wrong(grades) == {}
    assert Counter(grade.mark for grade in grades.values())["right"] >= 30


def test_no_recorded_sentence_proposes_something_wrong(graded: Any) -> None:
    grades = graded(evaluate.sentences(), evaluate.grade_sentence)
    assert _wrong(grades) == {}
    assert Counter(grade.mark for grade in grades.values())["right"] >= 24
