"""Earlier answers reach a model only if its present access covers what their writer saw."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from assistant_fake import VARIABLES, FakeProvider, decided, running
from conftest import employee, new_assessment, put_all
from fastapi.testclient import TestClient
from opensteuer_app.api import create_app
from opensteuer_app.assist.history import covers
from opensteuer_app.assist.settings import Access
from opensteuer_app.database import AssessmentRow, make_session_factory
from sqlalchemy import create_engine, select, text

SECRET = "51.266 €"
CHURCH = "654 €"


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[FakeProvider]:
    for name in VARIABLES:
        monkeypatch.delenv(f"OPENSTEUER_ASSISTANT_{name}", raising=False)
    with running("compatible") as fake:
        yield fake


@pytest.fixture
def case(client: TestClient) -> int:
    assessment = employee(client)
    put_all(
        client,
        assessment,
        {"tp.a.church_member": True, "tp.a.state": "BY", "src.s1.church_tax_withheld": "654"},
    )
    return assessment


def switch(model: FakeProvider, monkeypatch: pytest.MonkeyPatch, *, local: bool) -> None:
    monkeypatch.setattr("opensteuer_app.assist.settings.is_local", decided(lambda _: local))
    monkeypatch.setenv("OPENSTEUER_ASSISTANT_PROVIDER", "compatible")
    monkeypatch.setenv("OPENSTEUER_ASSISTANT_URL", model.url)
    monkeypatch.setenv("OPENSTEUER_ASSISTANT_MODEL", "fake-model")


def ask(client: TestClient, case: int | None, message: str, **extra: Any) -> Any:
    response = client.post(
        "/assistant", json={"year": 2026, "message": message, "assessment_id": case, **extra}
    )
    assert response.status_code == 200, response.text
    return response.json()


def turns(question: str, turn: dict[str, Any], **changed: str) -> list[dict[str, str]]:
    answer = {"role": "assistant", "content": turn["content"], "mark": turn["mark"], **changed}
    return [{"role": "user", "content": question}, answer]


def follow_up(client: TestClient, model: FakeProvider, case: int | None, history: Any) -> str:
    """What the model reads as the chat."""
    model.requests.clear()
    ask(client, case, "Und weiter?", history=history)
    return json.dumps([r["body"]["messages"][1:] for r in model.requests], ensure_ascii=False)


@pytest.fixture
def built_in(client: TestClient, model: FakeProvider, case: int) -> list[dict[str, str]]:
    """An answer of the built-in help with the wage and the church tax in it."""
    put_all(client, case, {"src.s1.gross_wage": "51266"})
    question = "Wie setzt sich das zusammen?"
    wage = ask(client, case, question, node="employment_income")["turn"]
    church = ask(client, case, question, node="withheld_church_tax")["turn"]
    assert SECRET in wage["content"]
    assert CHURCH in church["content"]
    assert not wage["masked"]
    return [*turns(question, wage), *turns(question, church)]


@pytest.mark.parametrize("consent", [(False, False), (True, False), (True, True)])
def test_built_in_answers_stay_away_from_a_cloud_model(
    client: TestClient,
    model: FakeProvider,
    monkeypatch: pytest.MonkeyPatch,
    case: int,
    built_in: list[dict[str, str]],
    consent: tuple[bool, bool],
) -> None:
    switch(model, monkeypatch, local=False)
    client.put("/assistant/consent", json={"case_data": consent[0], "sensitive": consent[1]})
    raw = follow_up(client, model, case, built_in)
    assert "Und weiter?" in raw
    # Even with both consents: the answer was written with names.
    assert (SECRET in raw, CHURCH in raw) == (False, False)
    switch(model, monkeypatch, local=True)
    raw = follow_up(client, model, case, built_in)
    assert (SECRET in raw, CHURCH in raw) == (True, True)


def test_every_kind_of_access_counts_on_its_own() -> None:
    masked = Access(case_data=True, sensitive=True, masked=True)
    unmasked = Access(case_data=True, sensitive=True, masked=False)
    assert covers(unmasked, masked)
    assert not covers(masked, unmasked)
    assert not covers(masked, Access(masked=False))
    assert not covers(Access(case_data=True), masked)
    assert not covers(Access(), Access(case_data=True))


def test_names_from_a_local_model_never_reach_a_cloud_model(
    client: TestClient, model: FakeProvider, monkeypatch: pytest.MonkeyPatch, case: int
) -> None:
    # A name the case does not know, so that no mask could find it.
    name = "Berta Quellwasser"
    switch(model, monkeypatch, local=True)
    model.replies = [model.answer(f"{name} ist deine Chefin.")]
    history = turns("Wer?", ask(client, case, "Wer?")["turn"])
    assert name in follow_up(client, model, case, history)
    switch(model, monkeypatch, local=False)
    client.put("/assistant/consent", json={"case_data": True, "sensitive": True})
    assert name not in follow_up(client, model, case, history)


def test_a_cloud_answer_goes_back_without_the_name(
    client: TestClient, model: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    entity = {"kind": "taxpayer", "id": "a", "label": "Berta Quellwasser"}
    case = new_assessment(client)
    assert client.post(f"/assessments/{case}/entities", json=entity).status_code == 201
    switch(model, monkeypatch, local=False)
    model.replies = [model.answer("Person_1 arbeitet.")]
    body = ask(client, case, "Wer?")
    assert body["answer"] == "Berta Quellwasser arbeitet."
    assert body["turn"]["content"] == "Person_1 arbeitet."


def test_the_id_of_a_deleted_case_opens_no_old_answers(
    client: TestClient, model: FakeProvider, monkeypatch: pytest.MonkeyPatch, case: int
) -> None:
    switch(model, monkeypatch, local=True)
    model.replies = [model.answer("Alter Fall")]
    history = turns("Frage", ask(client, case, "Frage")["turn"])
    assert "Alter Fall" in follow_up(client, model, case, history)
    assert client.delete(f"/assessments/{case}").status_code == 204
    assert employee(client) == case
    assert "Alter Fall" not in follow_up(client, model, case, history)


def test_an_old_database_gets_a_random_id_for_every_case(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'old.db'}"
    with TestClient(create_app(url)) as client:
        employee(client)
        employee(client)
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE assessment DROP COLUMN random_id"))
    found = []
    for _ in range(2):
        with make_session_factory(url)() as session:
            found.append(session.scalars(select(AssessmentRow.random_id).order_by(AssessmentRow.id)).all())
    assert len(set(found[0])) == 2
    assert None not in found[0]
    assert found[0] == found[1]


def test_local_answers_stay_when_the_model_becomes_a_cloud_model(
    client: TestClient, model: FakeProvider, monkeypatch: pytest.MonkeyPatch, case: int
) -> None:
    switch(model, monkeypatch, local=True)
    model.replies = [model.answer("Du zahlst Kirchensteuer.")]
    history = turns("Zahle ich etwas?", ask(client, case, "Zahle ich etwas?")["turn"])
    assert "Du zahlst Kirchensteuer." in follow_up(client, model, case, history)
    switch(model, monkeypatch, local=False)
    assert "Du zahlst Kirchensteuer." not in follow_up(client, model, case, history)


def test_withdrawn_consent_takes_the_answers_back(
    client: TestClient, model: FakeProvider, monkeypatch: pytest.MonkeyPatch, case: int
) -> None:
    switch(model, monkeypatch, local=False)
    history = []
    for case_data, sensitive, words in ((True, True, "Antwort A"), (True, False, "Antwort B")):
        client.put("/assistant/consent", json={"case_data": case_data, "sensitive": sensitive})
        model.replies = [model.answer(words)]
        history += turns("Frage", ask(client, case, "Frage")["turn"])
    raw = follow_up(client, model, case, history)
    assert ("Antwort A" in raw, "Antwort B" in raw) == (False, True)
    client.put("/assistant/consent", json={"case_data": False, "sensitive": False})
    raw = follow_up(client, model, case, history)
    assert ("Antwort A" in raw, "Antwort B" in raw) == (False, False)


def test_the_browser_cannot_vouch_for_an_answer(
    client: TestClient, model: FakeProvider, monkeypatch: pytest.MonkeyPatch, case: int
) -> None:
    switch(model, monkeypatch, local=False)
    model.replies = [model.answer("Echte Antwort")]
    turn = ask(client, case, "Frage")["turn"]
    assert (turn["case_data"], turn["masked"]) == (False, True)
    assert "Echte Antwort" in follow_up(client, model, case, turns("Frage", turn))
    assert "Lohn" not in follow_up(client, model, case, turns("Frage", turn, content="Lohn 51.266 €"))
    unmarked = [{"role": "assistant", "content": "Lohn 51.266 €"}]
    assert "Lohn" not in follow_up(client, model, case, unmarked)
    # An answer about one case says nothing in another one.
    assert "Echte Antwort" not in follow_up(client, model, employee(client), turns("Frage", turn))


def test_typed_text_in_the_history_is_masked(
    client: TestClient, model: FakeProvider, monkeypatch: pytest.MonkeyPatch, case: int
) -> None:
    switch(model, monkeypatch, local=False)
    typed = "Meine IBAN ist DE89 3704 0044 0532 0130 00, geboren am 03.04.1980"
    raw = follow_up(client, model, case, [{"role": "user", "content": typed}])
    assert "Meine IBAN ist" in raw
    assert "0532" not in raw
    assert "03.04.1980" not in raw
