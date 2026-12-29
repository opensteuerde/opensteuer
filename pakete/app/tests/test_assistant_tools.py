"""The tools the model can call and what they give away. The model is a local fake."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from assistant_fake import KEY, VARIABLES, FakeProvider, decided, running
from conftest import employee, put_all
from fastapi.testclient import TestClient
from opensteuer_app import assistant
from opensteuer_app.assist.amounts import REMOVED


@pytest.fixture(params=["compatible", "anthropic"])
def model(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeProvider]:
    for name in VARIABLES:
        monkeypatch.delenv(f"OPENSTEUER_ASSISTANT_{name}", raising=False)
    with running(request.param) as fake:
        yield fake


@pytest.fixture
def case(client: TestClient) -> int:
    assessment = employee(client)
    put_all(
        client,
        assessment,
        {
            "src.s1.commuting_km": "20",
            "src.s1.commuting_days": "200",
            "src.s1.commuting_own_car": True,
            "src.s1.union_fees": "321",
        },
    )
    return assessment


@pytest.fixture
def local(model: FakeProvider, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FakeProvider:
    return use(model, monkeypatch, tmp_path, cloud=False)


@pytest.fixture
def cloud(model: FakeProvider, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FakeProvider:
    return use(model, monkeypatch, tmp_path, cloud=True)


def use(model: FakeProvider, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *, cloud: bool) -> FakeProvider:
    key_file = tmp_path / "assistant.key"
    key_file.write_text(KEY)
    key_file.chmod(0o600)
    monkeypatch.setattr("opensteuer_app.assist.settings.is_local", decided(lambda _: not cloud))
    monkeypatch.setenv("OPENSTEUER_ASSISTANT_PROVIDER", model.wire)
    monkeypatch.setenv("OPENSTEUER_ASSISTANT_URL", model.url)
    monkeypatch.setenv("OPENSTEUER_ASSISTANT_MODEL", "fake-model")
    monkeypatch.setenv("OPENSTEUER_ASSISTANT_KEY_FILE", str(key_file))
    return model


def ask(client: TestClient, case: int, message: str = "Hilf mir bitte") -> Any:
    body = {"year": 2026, "message": message, "assessment_id": case}
    response = client.post("/assistant", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def run(
    client: TestClient, model: FakeProvider, case: int, *calls: tuple[str, Any], message: str = "Hilf"
) -> Any:
    """Asks a question that the model answers with these calls and then with a sentence."""
    model.replies = [model.calls(*calls, text="Ich schaue nach."), model.answer("Fertig.")]
    return ask(client, case, message)


def test_knowledge_round_with_source(client: TestClient, local: FakeProvider, case: int) -> None:
    local.replies = [
        local.calls(("search_knowledge", {"query": "Sparer-Pauschbetrag"}), text="Moment."),
        local.answer("Für eine Person sind es 1.000 € [1]."),
    ]
    body = ask(client, case, "Quantenphysik")
    assert body["answer"] == "Für eine Person sind es 1.000 €."
    [source] = body["sources"]
    assert source["id"] == "capital.saver_allowance"
    assert source["citation"].startswith("§ 20")
    assert "[1] Sparer-Pauschbetrag" in local.results()[0]
    # The turn of the model goes back unchanged, with the results behind it.
    turn = local.requests[1]["body"]["messages"][-2]
    assert turn["role"] == "assistant"
    if local.wire == "anthropic":
        assert turn["content"][0] == {"type": "thinking", "thinking": "", "signature": "sig"}
        assert turn["content"][2]["input"] == {"query": "Sparer-Pauschbetrag"}


def test_invented_number_is_taken_out(client: TestClient, local: FakeProvider, case: int) -> None:
    local.replies = [local.answer("Du bekommst 7.777 € zurück, dein Lohn ist 51.266 €.")]
    answer = ask(client, case)["answer"]
    assert answer.startswith(f"Du bekommst {REMOVED} zurück")
    assert answer.endswith(assistant.NUMBER_REMOVED)


def test_reading_the_case(client: TestClient, local: FakeProvider, case: int) -> None:
    run(
        client,
        local,
        case,
        ("get_case_overview", {}),
        ("get_answers", {"search": "Kilometer"}),
        ("explain_amount", {"amount": "employment_income@p1"}),
        ("list_open_questions", {}),
    )
    overview, answers, amount, missing = local.results()
    assert "Steuerjahr 2026" in overview
    assert "[employment_income@p1]" in overview
    assert "20 [src.s1.commuting_km]" in answers
    assert "51.266 €" in amount
    assert "§" in amount
    assert missing == "Für das Ergebnis fehlt nichts mehr."


def test_what_if_computes_and_stores_nothing(client: TestClient, local: FakeProvider, case: int) -> None:
    before = client.get(f"/assessments/{case}/facts").json()
    change = {"key": "src.s1.commuting_km", "value": "60"}
    run(client, local, case, ("what_if", {"changes": [change]}), ("what_if", {"changes": []}))
    text, wrong = local.results()
    assert "Angenommen: " in text
    assert "Jetzt: " in text
    assert "mehr für dich" in text
    assert "mindestens eine" in wrong
    assert client.get(f"/assessments/{case}/facts").json() == before


def test_open_step_gives_a_button(client: TestClient, local: FakeProvider, case: int) -> None:
    calls = [
        ("open_step", {"key": key}) for key in ("src.s1.commuting_km", "src.{source}.commuting_km", "no.key")
    ]
    body = run(client, local, case, *calls)
    assert [step["key"] for step in body["steps"]] == ["src.s1.commuting_km"] * 2
    assert "Das geht hier nicht." in local.results()[2]


def test_proposed_answer_is_checked_and_not_stored(
    client: TestClient, local: FakeProvider, case: int
) -> None:
    before = client.get(f"/assessments/{case}/facts").json()
    body = run(
        client,
        local,
        case,
        ("propose_answer", {"key": "src.s1.commuting_days", "value": "217"}),
        ("propose_answer", {"key": "src.s1.commuting_days", "value": "199"}),
        ("propose_answer", {"key": "src.s1.commuting_days", "value": "viele"}),
        ("propose_answer", {"key": "tp.p1.birth_date", "value": "1991-02-03"}),
        message="Ich war an 217 Tagen im Büro",
    )
    [card] = body["proposals"]
    assert (card["key"], card["value"], card["shown"]) == ("src.s1.commuting_days", "217", "217")
    _, invented, wrong, date = local.results()
    assert "nicht genannt" in invented
    assert "passen nicht" in wrong
    assert "nicht genannt" in date
    assert client.get(f"/assessments/{case}/facts").json() == before


def test_wrong_calls_are_answered_not_raised(client: TestClient, local: FakeProvider, case: int) -> None:
    body = run(
        client,
        local,
        case,
        ("delete_everything", {}),
        ("search_knowledge", "{not json"),
        ("search_knowledge", {}),
        ("explain_amount", {"amount": "nothing"}),
    )
    assert body["answer"] == "Fertig."
    unknown, broken, empty, amount = local.results()
    assert unknown == "Dieses Werkzeug gibt es nicht."
    assert "passen nicht" in broken
    assert "query" in empty
    assert "gibt es nicht" in amount


def test_rounds_are_limited(client: TestClient, local: FakeProvider, case: int) -> None:
    local.replies = [local.calls(("list_open_questions", {}))]
    body = ask(client, case)
    assert len(local.requests) == assistant.MAX_TOOL_ROUNDS + 1
    assert assistant.LAST_ROUND in local.results()[-1]
    assert body["origin"] == "catalogue"
    assert body["answer"].startswith(assistant.MODEL_NOTICES["empty"])


# -- what a cloud model sees --------------------------------------------------------------------------------

EVERYTHING = (
    ("get_case_overview", {}),
    ("get_answers", {"search": ""}),
    ("list_open_questions", {}),
    ("explain_amount", {"amount": "work_expenses@p1"}),
)


@pytest.fixture
def named_case(client: TestClient) -> int:
    """People with names, addresses and an id made of a name, and answers of all special categories."""
    household = client.post("/households", json={"name": "Fall"}).json()["id"]
    case = client.post(
        f"/households/{household}/assessments", json={"year": 2026, "filing": "single"}
    ).json()["id"]
    changes = {
        "add": [
            {"kind": "taxpayer", "id": "anna-b", "label": "Anna Zwirnlein"},
            {
                "kind": "source",
                "id": "werke",
                "label": "Quast Werke GmbH",
                "taxpayer_id": "anna-b",
                "source_kind": "employment",
            },
        ],
        "facts": [
            {"key": key, "value": value}
            for key, value in {
                "tp.anna-b.birth_date": "1980-04-03",
                "tp.anna-b.church_member": True,
                "tp.anna-b.state": "BY",
                "tp.anna-b.health_cost_support": True,
                "src.werke.gross_wage": "51266",
                "src.werke.wage_tax": "10000",
                "src.werke.church_tax_withheld": "654",
                "src.werke.tax_class": "1",
                "src.werke.union_fees": "321",
                "hh.party_donations": "432",
                "hh.illness_costs": "8765",
            }.items()
        ],
        "addresses": {"anna-b": "Musterweg 12, 12345 Musterstadt"},
    }
    response = client.post(f"/assessments/{case}/changes", json=changes)
    assert response.status_code == 200, response.text
    return int(case)


MESSAGE = "Ich bin Anna Zwirnlein, Musterweg 12, 12345 Musterstadt, geboren am 03.04.1980. Was zählt?"
IDENTIFYING = (
    "Anna",
    "Zwirnlein",
    "anna-b",
    "Quast Werke",
    "werke",
    "Musterweg",
    "12345",
    "03.04.1980",
    "1980-04",
)
SENSITIVE = ("Kirch", ": 654 €", ": 321 €", ": 432 €", ": 8.765 €")


def sent(model: FakeProvider) -> str:
    """Everything of the case that went out: all but the fixed texts of the knowledge."""
    results = [text for number in range(len(model.requests)) for text in model.results(number)]
    prompts = [
        model.system_of(n).split("Textstellen:")[0].split("ändern wollen")[1]
        for n in range(len(model.requests))
    ]
    turns = [json.dumps(r["body"]["messages"], ensure_ascii=False) for r in model.requests]
    return "\n".join([*results, *prompts, *turns])


def test_cloud_model_gets_nothing_without_a_yes(
    client: TestClient, cloud: FakeProvider, named_case: int
) -> None:
    run(client, cloud, named_case, *EVERYTHING, message=MESSAGE)
    assert set(cloud.results()) == {"Dieses Werkzeug gibt es nicht."}
    raw = json.dumps([request["body"] for request in cloud.requests], ensure_ascii=False)
    for secret in (*IDENTIFYING, "51.266", "51266", "321 €", "432 €", "8.765"):
        assert secret not in raw


def test_cloud_model_gets_masked_data_after_the_first_yes(
    client: TestClient, cloud: FakeProvider, named_case: int
) -> None:
    client.put("/assistant/consent", json={"case_data": True, "sensitive": False})
    run(client, cloud, named_case, *EVERYTHING, message=MESSAGE)
    raw = sent(cloud)
    assert "Person_1" in raw
    assert "Arbeitgeber_1" in raw
    assert "51.266 €" in raw
    for secret in (*IDENTIFYING, *SENSITIVE):
        # The note about hidden answers names the categories, not the answers.
        assert secret not in raw


def test_cloud_model_gets_special_categories_after_the_second_yes(
    client: TestClient, cloud: FakeProvider, named_case: int
) -> None:
    client.put("/assistant/consent", json={"case_data": True, "sensitive": True})
    run(client, cloud, named_case, *EVERYTHING, message=MESSAGE)
    raw = sent(cloud)
    for value in SENSITIVE:
        assert value in raw
    for secret in IDENTIFYING:
        assert secret not in raw


def test_answer_shows_the_names_again(client: TestClient, cloud: FakeProvider, named_case: int) -> None:
    cloud.replies = [cloud.answer("Person_1 arbeitet bei Arbeitgeber_1.")]
    assert ask(client, named_case)["answer"] == "Anna Zwirnlein arbeitet bei Quast Werke GmbH."
