"""The questions of assistant_eval/questions.yaml against the built-in help, without any model."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from steuerkern.yaml_loader import load_file

QUESTIONS = Path(__file__).with_name("assistant_eval") / "questions.yaml"
NOT_KNOWN = "Das weiß ich nicht sicher"


def _questions() -> list[dict[str, Any]]:
    return [q for group in load_file(QUESTIONS).values() for q in group]


def judged(answer: str, question: dict[str, Any]) -> list[str]:
    """What is wrong with an answer, nothing if it is right."""
    text = re.sub(r"[\u00a0\u202f]", " ", answer).casefold()
    faults = [
        f"missing: {part}"
        for part in question.get("says", ())
        if not any(form.casefold() in text for form in str(part).split("|"))
    ]
    faults += [f"never: {part}" for part in question.get("never", ()) if str(part).casefold() in text]
    return faults


def test_the_set_is_large_enough() -> None:
    groups = load_file(QUESTIONS)
    assert len(groups["everyday"]) >= 80
    assert len(groups["complex"]) >= 30


@pytest.mark.parametrize("question", _questions(), ids=lambda q: str(q.get("id") or q["ask"])[:50])
def test_the_built_in_help_answers(client: TestClient, question: dict[str, Any]) -> None:
    response = client.post(
        "/assistant", json={"year": int(question.get("year", 2025)), "message": question["ask"]}
    )
    assert response.status_code == 200
    answer = response.json()
    assert not judged(answer["answer"], question), answer["answer"]
    unsure = bool(question.get("unsure"))
    assert answer["answer"].startswith(NOT_KNOWN) == unsure, answer["answer"]
    if unsure:
        assert answer["sources"] == []
