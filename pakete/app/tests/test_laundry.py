"""Costs of washing work clothes at home, against hand-computed amounts."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from opensteuer_app.api import create_app

BASE = {"year": 2025, "loads_per_week": 2, "fill": "full", "weeks": 44, "household": 2}


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(f"sqlite:///{tmp_path / 'test.db'}")) as test_client:
        yield test_client


@pytest.mark.parametrize(
    ("more", "kilograms", "amount"),
    [
        # 2 x 5 kg x 44 weeks = 440 kg; 440 x 0.48 = 211.20
        ({}, "440", "211.20"),
        # 440 x (0.50 + 0.26 + 0.05) = 440 x 0.81 = 356.40
        ({"wash": "boil", "dryer": "vented", "ironing": True}, "440", "356.40"),
        # 1 x 1.5 kg x 45 = 67.5 kg; 67.5 x (0.88 + 0.55) = 96.525, rounded half up 96.53
        (
            {
                "loads_per_week": 1,
                "fill": "few",
                "weeks": 45,
                "wash": "easy",
                "dryer": "condenser",
                "household": 1,
            },
            "67.5",
            "96.53",
        ),
    ],
)
def test_amount(client: TestClient, more: dict[str, object], kilograms: str, amount: str) -> None:
    answer = client.post("/laundry", json=BASE | more)
    assert answer.status_code == 200, answer.text
    assert (answer.json()["kilograms"], answer.json()["amount"]) == (kilograms, amount)


def test_unknown_year_and_nonsense_are_refused(client: TestClient) -> None:
    assert client.post("/laundry", json=BASE | {"year": 1999}).status_code in (404, 422)
    assert client.post("/laundry", json=BASE | {"weeks": 0}).status_code == 422
