"""Fixtures: an API client on a SQLite file in a temporary directory."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from opensteuer_app import documents
from opensteuer_app.api import create_app
from sqlalchemy import Engine, event


@event.listens_for(Engine, "connect")
def _no_disk_sync(connection: Any, _record: Any) -> None:
    """Throwaway test databases need no fsync; on a busy disk it took seconds per test. The app keeps it."""
    connection.execute("PRAGMA synchronous=OFF")


@pytest.fixture(autouse=True)
def _patient_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    """A loaded machine reads slowly; tests of the time limit itself set their own."""
    monkeypatch.setattr(documents, "WORKER_SECONDS", 900)
    monkeypatch.setattr(documents, "OCR_SECONDS", 900)


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(f"sqlite:///{tmp_path / 'test.db'}")) as test_client:
        yield test_client


def new_assessment(client: TestClient, filing: str = "single", year: int = 2026) -> int:
    household = client.post("/households", json={"name": "Test household"}).json()["id"]
    response = client.post(f"/households/{household}/assessments", json={"year": year, "filing": filing})
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


def put_all(client: TestClient, assessment: int, facts: dict[str, object]) -> None:
    for key, value in facts.items():
        response = client.put(f"/assessments/{assessment}/facts/{key}", json={"value": value})
        assert response.status_code == 200, (key, response.text)


def employee(client: TestClient, year: int = 2026) -> int:
    """One employee: wage 51,266, taxable 50,000, tax 10,548, withheld 10,000 in 2026."""
    assessment = new_assessment(client, year=year)
    people: list[dict[str, str]] = [
        {"kind": "taxpayer", "id": "a"},
        {"kind": "source", "id": "s1", "taxpayer_id": "a", "source_kind": "employment"},
    ]
    for body in people:
        assert client.post(f"/assessments/{assessment}/entities", json=body).status_code == 201
    put_all(
        client,
        assessment,
        {
            "tp.a.birth_date": "1990-01-01",
            "tp.a.church_member": False,
            "tp.a.health_cost_support": True,
            "src.s1.gross_wage": "51266",
            "src.s1.wage_tax": "10000",
            "src.s1.tax_class": "1",
        },
    )
    return assessment
