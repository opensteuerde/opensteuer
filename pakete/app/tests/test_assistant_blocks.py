"""The blocks of an answer: what they say and where from, and that they stay out of history and model."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from assistant_fake import KEY, VARIABLES, FakeProvider, decided, running
from conftest import employee, new_assessment, put_all
from fastapi.testclient import TestClient
from opensteuer_app.assist import blocks, try_out
from opensteuer_app.catalogue import available_years, load_catalogue
from opensteuer_app.overview import filing_deadline

DAYS = "src.s1.home_office_days"


@pytest.fixture(autouse=True)
def no_model(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in VARIABLES:
        monkeypatch.delenv(f"OPENSTEUER_ASSISTANT_{name}", raising=False)


@pytest.fixture
def case(client: TestClient) -> int:
    return employee(client)


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[FakeProvider]:
    key_file = tmp_path / "assistant.key"
    key_file.write_text(KEY)
    key_file.chmod(0o600)
    with running("compatible") as fake:
        monkeypatch.setattr("opensteuer_app.assist.settings.is_local", decided(lambda _: True))
        for name, value in (
            ("PROVIDER", "compatible"),
            ("URL", fake.url),
            ("MODEL", "fake-model"),
            ("KEY_FILE", str(key_file)),
        ):
            monkeypatch.setenv(f"OPENSTEUER_ASSISTANT_{name}", value)
        yield fake


def ask(client: TestClient, message: str, case: int | None = None, **extra: Any) -> Any:
    body = {"year": 2026, "message": message, "assessment_id": case, **extra}
    response = client.post("/assistant", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def stream(client: TestClient, message: str, case: int | None = None) -> list[Any]:
    body = {"year": 2026, "message": message, "assessment_id": case}
    return [json.loads(line) for line in client.post("/assistant/stream", json=body).text.splitlines()]


def kinds(answer: Any) -> list[str]:
    return [block["kind"] for block in answer["blocks"]]


def test_result(client: TestClient, case: int) -> None:
    put_all(client, case, {"src.s1.home_office_days": "210", "hh.craftsmen_labour": "500"})
    settlement = client.get(f"/assessments/{case}/overview").json()["settlement"]
    block, following = ask(client, "Wie viel bekomme ich zurück?", case)["blocks"]
    assert {name: block[name] for name in ("balance", "tax", "paid")} == settlement
    assert 0 < len(block["deductions"]) <= blocks.MAX_BARS
    assert "100.00" not in [bar["amount"] for bar in block["deductions"]]
    assert following["kind"] == "followups"


def test_breakdown_adds_up(client: TestClient, case: int) -> None:
    block = ask(client, "Wie setzt sich mein Ergebnis zusammen?", case)["blocks"][0]
    assert (block["kind"], block["amount"]) == ("breakdown", "548.00")
    signed = [
        int(part["amount"].replace(".", "")) * (1 if part["op"] == "add" else -1) for part in block["parts"]
    ]
    assert sum(signed) == 54800
    assert "§" in block["citation"]
    screen = ask(client, "Wie setzt sich das zusammen?", case, node="work_expenses")["blocks"][0]
    assert screen["rules"][0]["text"].endswith("€")


def test_questions_until_the_result_is_there(client: TestClient, case: int) -> None:
    client.delete(f"/assessments/{case}/facts/tp.a.birth_date")
    answer = ask(client, "Was fehlt noch?", case)
    assert answer["blocks"][0] == {"kind": "questions", "keys": ["tp.a.birth_date"]}
    assert client.get("/assistant/result", params={"assessment_id": case}).json() == {"block": None}
    put_all(client, case, {"tp.a.birth_date": "1990-01-01"})
    assert "questions" not in kinds(ask(client, "Was fehlt noch?", case))
    block = client.get("/assistant/result", params={"assessment_id": case}).json()["block"]
    assert block["balance"] == "548.00"


@pytest.mark.parametrize(
    "today, days", [(date(2027, 7, 1), 32), (date(2027, 8, 2), 0), (date(2027, 8, 3), -1)]
)
def test_days_until_the_deadline(today: date, days: int) -> None:
    block = blocks.deadline_block(None, 2026, today)
    assert block is not None
    assert (block["must"], block["last"]["date"], block["last"]["days"]) == (None, "2027-08-02", days)
    assert block["voluntary"]["date"] == "2030-12-31"
    assert "§" in block["last"]["citation"]


def test_deadline_of_a_case(client: TestClient, case: int) -> None:
    block = ask(client, "Bis wann muss ich abgeben?", case)["blocks"][0]
    deadline = filing_deadline(2026)
    assert deadline is not None
    assert (block["must"], block["last"]["date"]) == (False, deadline["voluntary"])
    assert "voluntary" not in block


def test_deadline_that_has_passed(client: TestClient) -> None:
    answer = ask(client, "Bis wann muss ich abgeben?", year=2023)
    # 2024 plus eight months: over for good, whatever the clock says.
    assert "war der 02.09.2024 der letzte Tag" in answer["answer"]
    assert answer["blocks"][0]["last"]["days"] < 0


def test_try_out(client: TestClient, case: int) -> None:
    put_all(client, case, {DAYS: "20"})
    before = client.get(f"/assessments/{case}/facts").json()
    block = ask(client, "Was wäre, wenn ich mehr Homeoffice-Tage habe?", case)["blocks"][0]
    assert (block["kind"], block["key"], block["unit"], block["value"]) == ("try", DAYS, "Tage", "20")
    # The rule of the year ends the slider, the field takes what the catalogue allows.
    assert (block["end"], block["step"], block["max"], block["now"]) == ("210", "1", "366", "548.00")
    assert ask(client, "Was wäre bei 10 Tagen mehr Homeoffice?", case)["blocks"] == []
    named = ask(client, "Was wäre, wenn ich 150 Tage im Homeoffice arbeite?", case)["blocks"][0]
    assert named["start"] == "150"
    tried = client.post("/assistant/try", json={"assessment_id": case, "key": DAYS, "value": "210"}).json()
    assert client.get(f"/assessments/{case}/facts").json() == before
    put_all(client, case, {DAYS: "210"})
    balance = client.get(f"/assessments/{case}/result").json()["balance"]["total"]
    assert tried["then"] == balance
    assert tried["difference"] == str(round(548 - int(balance.partition(".")[0]))) + ".00"


def test_try_out_says_what_is_missing(client: TestClient, case: int) -> None:
    wrong = {"assessment_id": case, "key": DAYS, "value": "400"}
    assert client.post("/assistant/try", json=wrong).status_code == 422
    # Kilometres without days change nothing, so the days come first.
    needs = ask(client, "Was bringt mir ein längerer Arbeitsweg?", case)
    assert (needs["blocks"], [step["key"] for step in needs["steps"]]) == ([], ["src.s1.commuting_days"])
    client.delete(f"/assessments/{case}/facts/tp.a.birth_date")
    missing = ask(client, "Was bringt mir mehr Homeoffice?", case)
    assert kinds(missing)[0] == "questions"
    assert client.post("/assistant/try", json={**wrong, "value": "9"}).json() == {
        "then": None,
        "difference": None,
    }
    assert "try" not in kinds(ask(client, "Was bringt mir mehr Homeoffice?"))


def test_every_question_to_try_is_in_the_catalogue() -> None:
    for year in available_years():
        keys = {entry.key for entry in load_catalogue(year).entries}
        assert {key for _, key in try_out.QUESTIONS} <= keys
        for name, (cap, share) in try_out._CAPPED.items():
            entry = next(e for e in load_catalogue(year).entries if e.key == f"hh.{name}")
            assert try_out.slider(entry, year, blocks.Euro("0").betrag)[0] > 0, (cap, share)


@pytest.mark.parametrize("complete", [True, False])
def test_every_followup_is_answered(client: TestClient, case: int, complete: bool) -> None:
    if not complete:
        client.delete(f"/assessments/{case}/facts/tp.a.birth_date")
    offered = blocks._NEXT_DONE if complete else blocks._NEXT_OPEN
    for question in {question for questions in offered.values() for question in questions}:
        answer = ask(client, question, case)
        assert answer["blocks"] or answer["sources"], question
        if question != blocks.ABOUT_HOME_OFFICE:
            assert "followups" in kinds(answer), question
            assert question not in answer["blocks"][-1]["questions"]
    general = ask(client, "Bis wann muss ich abgeben?")["blocks"][-1]["questions"]
    assert general
    assert all(ask(client, q)["sources"] or ask(client, q)["blocks"] for q in general)


def test_blocks_stay_out_of_the_turn(client: TestClient, case: int) -> None:
    events = stream(client, "Wie viel bekomme ich zurück?", case)
    text = next(event for event in events if event["type"] == "text")
    assert "Nachzahlung 548 €" in text["text"]
    assert "548" not in text["short"]
    done = events[-1]
    assert done["type"] == "done"
    assert done["turn"]["content"] == text["text"]


def test_model_only_picks_the_block(client: TestClient, model: FakeProvider, case: int) -> None:
    change = {"key": DAYS, "value": "210"}
    model.replies = [
        model.calls(
            ("get_case_overview", {}), ("what_if", {"changes": [change]}), ("try_out", {"key": DAYS})
        ),
        model.answer("Schau es dir an."),
    ]
    answer = ask(client, "Was bringt mehr Homeoffice?", case)
    assert kinds(answer) == ["compare", "try", "followups"]
    compare = answer["blocks"][0]
    assert compare["changes"][0] == {**change, "question": compare["changes"][0]["question"], "shown": "210"}
    assert compare["now"] == "548.00"
    sent = json.dumps(model.requests[-1]["body"]["messages"])
    assert '"kind"' not in sent
    assert "followups" not in sent


def test_hidden_answers_are_in_no_block(
    client: TestClient, model: FakeProvider, case: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("opensteuer_app.assist.settings.is_local", decided(lambda _: False))
    client.put("/assistant/consent", json={"case_data": True, "sensitive": False})
    put_all(client, case, {"src.s1.union_fees": "2321", "src.s1.training_costs": "900"})
    model.replies = [
        model.calls(("get_case_overview", {}), ("explain_amount", {"amount": "employment_income@p1"})),
        model.answer("Fertig."),
    ]
    answer = ask(client, "Zeig mir alles", case)
    assert kinds(answer)[0] == "breakdown"
    assert answer["blocks"][0]["hidden"]
    # Neither the union fees nor the expenses they are part of.
    assert "2321" not in json.dumps(answer["blocks"])
    assert "3221" not in json.dumps(answer["blocks"])
    model.replies = [model.calls(("get_case_overview", {})), model.answer("Fertig.")]
    result = ask(client, "Zeig mir alles", case)["blocks"][0]
    assert result["kind"] == "result"
    assert "3221.00" not in [bar["amount"] for bar in result["deductions"]]


def test_model_that_fails_leaves_no_block(client: TestClient, model: FakeProvider, case: int) -> None:
    change = {"key": DAYS, "value": "210"}
    model.replies = [model.calls(("what_if", {"changes": [change]}))]
    answer = ask(client, "Was fehlt noch?", case)
    assert answer["origin"] == "catalogue"
    assert "compare" not in kinds(answer)


def test_no_case_yet(client: TestClient) -> None:
    empty = new_assessment(client)
    assert ask(client, "Was fehlt noch?", empty)["blocks"] == []


def test_a_model_that_knows_the_result_still_shows_it(
    client: TestClient, case: int, model: FakeProvider
) -> None:
    model.replies = [model.answer("Du musst noch etwas zahlen.")]
    client.put("/assistant/consent", json={"case_data": True, "sensitive": False})
    assert kinds(ask(client, "Wie viel bekomme ich zurück?", case))[0] == "result"


@pytest.mark.parametrize(("days", "reason"), [("140", True), ("210", False)])
def test_says_why_more_days_change_nothing(
    client: TestClient, case: int, model: FakeProvider, days: str, reason: bool
) -> None:
    put_all(client, case, {DAYS: "110"})
    client.put("/assistant/consent", json={"case_data": True, "sensitive": False})
    change = {"changes": [{"key": DAYS, "value": days}]}
    model.replies = [model.calls(("what_if", change)), model.answer("Fertig.")]
    block = ask(client, "Was wäre bei mehr Homeoffice?", case)["blocks"][0]
    assert block["kind"] == "compare"
    assert ("1.230 €" in (block["reason"] or "")) == reason
    assert ("Grund: Für die Arbeit" in model.results()[-1]) == reason
