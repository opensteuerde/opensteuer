"""Words of a certificate that the app read on the device (`POST /documents/wage-certificate/words`)."""

from __future__ import annotations

import importlib.util
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from opensteuer_app import document_worker
from opensteuer_app.api import create_app

_path = Path(__file__).parents[3].joinpath("scripts", "sample-certificate.py")
_spec = importlib.util.spec_from_file_location("sample_certificate_words", _path)
assert _spec and _spec.loader
sample = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sample)

WORDS = "/documents/wage-certificate/words"


@pytest.fixture(name="client")
def _client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(f"sqlite:///{tmp_path / 'test.db'}")) as client:
        yield client


def _reading(changes: dict[str, str] | None = None, confidence: int = 100) -> list[list[Any]]:
    words, _ = document_worker.read_pdf(
        sample.write_pdf(*sample.certificate(sample.SAMPLE | (changes or {})))
    )
    return [[*word, confidence] for word in words]


def _values(answer: dict[str, Any]) -> dict[str, Any]:
    return {found["suffix"]: found["value"] for found in answer["values"]}


def test_words_become_the_same_proposals(client: TestClient) -> None:
    answer = client.post(f"{WORDS}?year=2025", json={"readings": [_reading(), _reading()]}).json()
    assert _values(answer)["gross_wage"] == "51266.00"
    assert _values(answer)["pension_employee"] == "4767.74"
    assert answer["employer"] == "Muster GmbH"


def test_a_digit_that_one_of_the_readings_sees_differently_does_not_count(client: TestClient) -> None:
    readings = [_reading(), _reading(), _reading({"3": "57.266 00"})]
    answer = client.post(f"{WORDS}?year=2025", json={"readings": readings}).json()
    assert "gross_wage" not in _values(answer)
    assert _values(answer)["wage_tax"] == "8013.00"


def test_doubtful_words_do_not_count(client: TestClient) -> None:
    readings = [_reading(), _reading(confidence=50)]
    answer = client.post(f"{WORDS}?year=2025", json={"readings": readings}).json()
    assert answer["values"] == []


def test_an_empty_reading_is_no_picture_of_text(client: TestClient) -> None:
    answer = client.post(f"{WORDS}?year=2025", json={"readings": [_reading(), []]})
    assert (answer.status_code, answer.json()["detail"]) == (422, "no_text")


@pytest.mark.parametrize(
    "readings",
    [
        # One reading alone proves nothing.
        [[[0, 1, 1, 2, 2, "a", 100]]],
        [[[0, 1, 1, 2, 2, "a", 100]], [[0, 1, 1, 2, 2, "a"]]],
        [[[0, 1, 1, 2, 2, "a", 100]], [[3, 1, 1, 2, 2, "a", 100]]],
        [[[0, 1, 1, 2, 2, "a", 100]], [[0, -1, 1, 2, 2, "a", 100]]],
        [[[0, 1, 1, 2, 2, "a", 100]], [[0, 1, 1, 2, 2, "a" * 101, 100]]],
        [[[0, 1, 1, 2, 2, "a", 100]], [[0, 1, 1, 2, 2, "a", 101]]],
    ],
)
def test_anything_else_is_refused(client: TestClient, readings: list[Any]) -> None:
    assert client.post(f"{WORDS}?year=2025", json={"readings": readings}).status_code == 422
