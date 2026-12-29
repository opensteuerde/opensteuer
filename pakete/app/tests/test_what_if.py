"""The calculation with other answers equals the normal one and stores nothing."""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from conftest import employee
from fastapi.testclient import TestClient
from opensteuer_app import service
from opensteuer_app.api import create_app
from opensteuer_app.database import make_session_factory
from opensteuer_app.what_if import what_if
from sqlalchemy.orm import Session


@pytest.fixture
def stored(tmp_path: Path) -> Iterator[tuple[TestClient, Session, int]]:
    url = f"sqlite:///{tmp_path / 'what-if.db'}"
    with TestClient(create_app(url)) as client, make_session_factory(url)() as session:
        yield client, session, employee(client)


def test_same_as_storing_the_answer(stored: tuple[TestClient, Session, int]) -> None:
    client, session, case = stored
    before = client.get(f"/assessments/{case}/facts").json()
    assumed = what_if(session, service.get_assessment(session, case), {"src.s1.gross_wage": Decimal("60000")})
    session.commit()
    assert client.get(f"/assessments/{case}/facts").json() == before
    client.put(f"/assessments/{case}/facts/src.s1.gross_wage", json={"value": "60000"})
    real = client.get(f"/assessments/{case}/result").json()
    assert str(assumed.values["balance"].total.betrag) == real["balance"]["total"]


def test_no_change_and_a_removed_answer(stored: tuple[TestClient, Session, int]) -> None:
    _, session, case = stored
    row = service.get_assessment(session, case)
    assert str(what_if(session, row, {}).values["balance"].total.betrag) == "548.00"
    without = what_if(session, row, {"src.s1.gross_wage": None})
    assert "src.s1.gross_wage" in without.missing
    assert "balance" not in without.values


def test_a_changed_answer_outranks_every_origin(stored: tuple[TestClient, Session, int]) -> None:
    client, session, case = stored
    key = f"/assessments/{case}/facts/src.s1.gross_wage"
    client.put(key, json={"value": "10000", "origin": "document"})
    row = service.get_assessment(session, case)
    assert "src.s1.gross_wage" in what_if(session, row, {"src.s1.gross_wage": None}).missing


@pytest.mark.parametrize(
    "changes",
    [
        {"src.s1.nonsense": "1"},
        {"src.s9.gross_wage": "1"},
        {"src.s1.gross_wage": 1.5},
        {"tp.a.church_member": "x"},
    ],
)
def test_invalid_changes_are_refused(
    stored: tuple[TestClient, Session, int], changes: dict[str, object]
) -> None:
    _, session, case = stored
    with pytest.raises(service.Problem) as refused:
        what_if(session, service.get_assessment(session, case), changes)
    assert refused.value.status == 422
