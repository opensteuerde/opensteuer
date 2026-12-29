"""The endpoint of the voice interview: which model is asked, what it gets, and what comes back.

The browser edition and the model of the device are in test_browser_assistant.py and test_device_model.py,
what may count of a sentence in test_interview_sentences.py.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import pytest
from assistant_fake import FakeProvider, decided
from fastapi.testclient import TestClient
from opensteuer_app import assistant
from opensteuer_app.assist import settings, writing
from test_assistant import any_wire, case_with_facts, no_model, provider  # noqa: F401

KM, DAYS, HOME = "src.firma.commuting_km", "src.firma.commuting_days", "src.firma.home_office_days"
SENTENCE = "Ich fahre 24 Kilometer zur Arbeit und hatte 30 Homeoffice-Tage und 28 Tage Urlaub."
NOTHING = {"understood": False, "answers": [], "unused": []}


def found(*answers: tuple[str, str]) -> str:
    return json.dumps({"antworten": [{"frage": number, "wert": text} for number, text in answers]})


GOOD = found(("F1", "24 Kilometer"), ("F3", "30 Homeoffice-Tage"))


@pytest.fixture(autouse=True)
def own_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """The fake server counts as one in the own network."""
    monkeypatch.setattr(settings, "is_local", decided(lambda _: True))


def outside(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "is_local", decided(lambda _: False))


def say(client: TestClient, case: int, sentence: str = SENTENCE, **extra: Any) -> Any:
    body = {"assessment_id": case, "sentence": sentence, "screen": [KM, DAYS], "area": [HOME], "asked": KM}
    return client.post("/assistant/sentence", json={**body, **extra})


def test_several_questions_are_answered_by_one_sentence(client: TestClient, any_wire: FakeProvider) -> None:  # noqa: F811
    case = case_with_facts(client)
    any_wire.replies = [any_wire.answer(GOOD)]
    assert say(client, case).json() == {
        "understood": True,
        "answers": [{"key": KM, "value": "24", "sure": True}, {"key": HOME, "value": "30", "sure": True}],
        "unused": ["28 Tage"],
    }
    [sent] = any_wire.requests
    assert "tools" not in sent["body"]
    raw = json.dumps(sent["body"], ensure_ascii=False)
    # Only the questions and the sentence, nothing else of the case.
    for secret in ("Anna", "firma", "51266", "6543"):
        assert secret not in raw
    # It only reads: the page stores what the person said.
    facts = client.get(f"/assessments/{case}/facts").json()
    assert "commuting_km" not in json.dumps(facts)


def test_a_model_without_strict_answers_is_asked_in_words(client: TestClient, provider: FakeProvider) -> None:  # noqa: F811
    provider.replies = [provider.answer(f"Gern! ```json\n{GOOD}\n``` Hilft das?")]
    assert len(say(client, case_with_facts(client)).json()["answers"]) == 2


@pytest.mark.parametrize(
    "text",
    [
        "Das weiß ich nicht.",
        '{"antworten": "alle"}',
        '{"antworten": [1, null, {"frage": 7}]}',
        '{"antworten": [{"frage": "F99", "wert": "24"}]}',
        found(("F1", "99 Kilometer"), ("F2", "200 Tage"), ("F3", "0")),
        "[]",
        "{",
    ],
)
def test_a_broken_answer_gives_no_value(client: TestClient, provider: FakeProvider, text: str) -> None:  # noqa: F811
    provider.replies = [provider.answer(text)]
    response = say(client, case_with_facts(client))
    assert response.status_code == 200
    assert response.json()["answers"] == []


def test_a_slow_model_is_not_waited_for(
    client: TestClient,
    provider: FakeProvider,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(writing, "TIMEOUT_SECONDS", 0.2)
    provider.delay = 1.0
    provider.replies = [provider.answer(GOOD)]
    assert say(client, case_with_facts(client)).json() == NOTHING


def test_without_a_model_nothing_happens(client: TestClient) -> None:
    assert say(client, case_with_facts(client)).json() == NOTHING


def test_a_service_outside_gets_nothing_without_a_yes(
    client: TestClient,
    provider: FakeProvider,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    outside(monkeypatch)
    case = case_with_facts(client)
    provider.replies = [provider.answer(GOOD)]
    assert say(client, case).json() == NOTHING
    assert provider.requests == []


def agree(monkeypatch: pytest.MonkeyPatch, sensitive: bool) -> None:
    def access(self: settings.Settings, _: Any) -> Any:
        yield from ()
        return settings.Access(case_data=True, sensitive=sensitive, masked=True)

    monkeypatch.setattr(settings.Settings, "access", access)


def test_names_are_masked_and_private_topics_need_the_second_yes(
    client: TestClient,
    provider: FakeProvider,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    agree(monkeypatch, sensitive=False)
    case = case_with_facts(client)
    provider.replies = [provider.answer(found(("F1", "24 Kilometer")))]
    told = say(client, case, "Ich, Anna Beispiel, fahre 24 Kilometer zur Arbeit.").json()
    assert [a["value"] for a in told["answers"]] == ["24"]
    assert "Beispiel" not in json.dumps(provider.requests[-1]["body"], ensure_ascii=False)

    provider.requests.clear()
    union = "src.firma.union_fees"
    church = "Ich habe 200 Euro an die Gewerkschaft gezahlt und war krank."
    assert say(client, case, church, screen=[union], area=[], asked=union).json() == NOTHING
    # The question itself is private, whatever is said.
    assert say(client, case, "Es waren 200 Euro.", screen=[union], area=[], asked=union).json() == NOTHING
    assert provider.requests == []

    agree(monkeypatch, sensitive=True)
    provider.replies = [provider.answer(found(("F1", "200 Euro")))]
    told = say(client, case, "Gewerkschaft 200 Euro.", screen=[union], area=[], asked=union).json()
    assert told["answers"] == [{"key": union, "value": "200.00", "sure": True}]


def test_the_limits_of_the_assistant_hold(
    client: TestClient,
    provider: FakeProvider,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = case_with_facts(client)
    provider.replies = [provider.answer(GOOD)]
    monkeypatch.setenv("OPENSTEUER_ASSISTANT_DAILY_LIMIT", "2")
    assert [say(client, case).json()["understood"] for _ in range(3)] == [True, True, False]
    assert len(provider.requests) == 2
    for _ in range(assistant.RATE_LIMIT_CALLS - 3):
        say(client, case)
    assert say(client, case).status_code == 429


@pytest.mark.parametrize(
    ("extra", "status"),
    [
        ({"screen": ["src.firma.unknown"]}, 422),
        ({"screen": ["src.somebody.commuting_km"]}, 422),
        ({"assessment_id": 99}, 404),
        ({"sentence": ""}, 422),
        ({"sentence": "x" * 1001}, 422),
        ({"facts": {}}, 422),
    ],
)
def test_wrong_requests_never_reach_the_model(
    client: TestClient,
    provider: FakeProvider,  # noqa: F811
    extra: dict[str, Any],
    status: int,
) -> None:
    case = case_with_facts(client)
    assert (
        client.post(
            "/assistant/sentence",
            json={"assessment_id": case, "sentence": SENTENCE, "screen": [KM], "asked": None, **extra},
        ).status_code
        == status
    )
    assert provider.requests == []


def test_the_sentence_is_neither_logged_nor_stored(
    client: TestClient,
    provider: FakeProvider,  # noqa: F811
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    caplog.set_level(logging.DEBUG)
    case = case_with_facts(client)
    for reply in (GOOD, "kaputt"):
        provider.replies = [provider.answer(reply)]
        say(client, case, "Zebrastreifen, 24 Kilometer zur Arbeit.")
    assert "Zebrastreifen" not in caplog.text
    stored = b"".join(path.read_bytes() for path in tmp_path.rglob("*") if path.is_file())
    assert b"Zebrastreifen" not in stored
