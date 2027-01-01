"""The model and the voice the host of the browser edition includes: no key, one gateway on the own origin."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from assistant_fake import KEY, VARIABLES, chat
from fastapi.testclient import TestClient
from opensteuer_app import browser
from opensteuer_app.assist import included, network, providers
from opensteuer_app.assist.speech_providers import fish
from test_browser import _prepared, employee  # noqa: F401

ORIGIN = "https://app.example.org"
ENTRY: dict[str, Any] = {
    "model": {"path": "/ki/llm", "name": "EXAMPLE-1", "operator": "Beispiel"},
    "speech": {"path": "/ki/speech", "operator": "Fish Audio"},
}
QUESTION = {"year": 2026, "message": "Wie viel bekomme ich zurück?"}
SPOKEN = {"listen": True, "speak": True, "agreed": True}


class Gateway:
    """The page and behind it the gateway of the host, which answers without a network."""

    def __init__(self) -> None:
        self.calls: list[network.Call] = []
        self.status = 200
        self.refuses_tools = False
        self._pieces: Iterator[bytes] = iter(())

    def _answer(self, call: network.Call) -> bytes:
        path = call.url.removeprefix(ORIGIN)
        if path == "/ki/llm/v1/models":
            return b'{"data": [{"id": "c1-current"}]}'
        if path == "/ki/llm/v1/chat/completions":
            events = [e if isinstance(e, str) else json.dumps(e) for e in chat("Das steht in der Hilfe.")]
            return "".join(f"data: {event}\n\n" for event in events).encode()
        if path == "/ki/llm/v1/messages":
            events = [
                {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
                {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {"type": "text_delta", "text": "Ja."},
                },
                {"type": "message_delta", "delta": {"stop_reason": "end_turn"}},
            ]
            return "".join(f"data: {json.dumps(event)}\n\n" for event in events).encode()
        return {"/ki/speech/apikey/self": b"{}", "/ki/speech/v1/asr": b'{"text": "Ja."}'}.get(path, b"mp3")

    async def open(self, call: network.Call) -> int | str:
        if call.url.startswith("device:"):
            return "unreachable"
        self.calls.append(call)
        if self.refuses_tools and b'"tools"' in call.content:
            self._pieces = iter(())
            return 400
        self._pieces = iter([self._answer(call) if self.status == 200 else b'{"error": "daily_limit"}'])
        return self.status

    async def next(self) -> bytes | str | None:
        return next(self._pieces, None)

    def close(self) -> None:
        return None

    @property
    def paths(self) -> list[str]:
        assert all(call.url.startswith(f"{ORIGIN}/ki/") for call in self.calls)
        assert all("authorization" not in {name.lower() for name in call.headers} for call in self.calls)
        return [call.url.removeprefix(ORIGIN) for call in self.calls]


@pytest.fixture
def page(monkeypatch: pytest.MonkeyPatch) -> Iterator[Gateway]:
    for name in VARIABLES:
        monkeypatch.delenv(f"OPENSTEUER_ASSISTANT_{name}", raising=False)
    monkeypatch.setattr(providers, "_known_way", {})
    monkeypatch.setattr(providers, "_included_model", {})
    included.offer(ORIGIN, ENTRY)
    yield Gateway()
    included.offer(ORIGIN, None)


@pytest.fixture
def device(tmp_path: Path) -> browser.Device:
    return browser.Device(str(tmp_path / "one"))


def ask(
    device: browser.Device, page: Gateway, method: str, target: str, body: Any = None, kind: str = ""
) -> tuple[int, Any]:
    raw = body if isinstance(body, bytes) else b"" if body is None else json.dumps(body).encode()
    status, _, content = asyncio.run(
        device.request(method, target, kind or "application/json", raw, None, page)
    )
    return status, content if content == b"mp3" else json.loads(content)


def choose(device: browser.Device, page: Gateway) -> tuple[int, Any]:
    return ask(device, page, "PUT", "/assistant/settings", {"provider": "included"})


def answer(device: browser.Device, page: Gateway, **extra: Any) -> dict[str, Any]:
    status, found = ask(device, page, "POST", "/assistant", {**QUESTION, **extra})
    assert status == 200
    return dict(found)


def test_the_model_answers_without_a_key_and_sees_the_case_only_after_a_yes(
    device: browser.Device, page: Gateway
) -> None:
    case = employee(device)
    before = ask(device, page, "GET", "/assistant/status")[1]
    assert (before["configured"], before["included"]) == (
        False,
        {"name": "EXAMPLE-1", "operator": "Beispiel", "new": True},
    )
    assert answer(device, page)["origin"] == "catalogue"
    assert page.paths == []

    status, view = choose(device, page)
    assert status == 200
    assert (view["provider"], view["host"], view["has_key"], view["included"]["new"]) == (
        "included",
        "Beispiel",
        False,
        False,
    )
    # Everything leaves the device, wherever the gateway is.
    assert (view["local"], view["case_data"], view["url"]) == (False, False, "")
    assert answer(device, page, assessment_id=case)["origin"] == "model"
    assert page.paths == ["/ki/llm/v1/models", "/ki/llm/v1/chat/completions"]
    sent = json.loads(page.calls[-1].content)
    assert (sent["model"], sent["stream"], bool(sent["tools"])) == ("c1-current", True, True)
    assert "548" not in json.dumps(sent)

    ask(device, page, "PUT", "/assistant/consent", {"case_data": True, "sensitive": False})
    answer(device, page, assessment_id=case)
    assert "548" in page.calls[-1].content.decode()
    assert "Kim" not in page.calls[-1].content.decode()


def test_the_entry_can_name_the_format_of_anthropic(device: browser.Device, page: Gateway) -> None:
    included.offer(ORIGIN, {"model": {**ENTRY["model"], "format": "anthropic"}})
    choose(device, page)
    assert answer(device, page)["origin"] == "model"
    assert page.paths[-1] == "/ki/llm/v1/messages"
    assert "anthropic-version" in page.calls[-1].headers


def test_a_model_that_refuses_tools_is_asked_without(device: browser.Device, page: Gateway) -> None:
    choose(device, page)
    page.refuses_tools = True
    assert answer(device, page)["origin"] == "model"


@pytest.mark.parametrize(
    ("status", "code", "words"),
    [
        (401, "logged_out", "Deine Anmeldung ist abgelaufen."),
        (402, "no_credit", "Das Guthaben für das Sprachmodell ist leer."),
        (429, "daily_limit", "Das Tageslimit für das Sprachmodell ist erreicht."),
        (502, "unavailable", "Die KI der Beta antwortet gerade nicht."),
        (404, "unavailable", "Die KI der Beta antwortet gerade nicht."),
    ],
)
def test_a_refusal_has_a_sentence_and_the_built_in_help_answers(
    device: browser.Device, page: Gateway, status: int, code: str, words: str
) -> None:
    page.status = status
    assert choose(device, page) == (422, {"detail": code})
    assert ask(device, page, "GET", "/assistant/status")[1]["configured"] is False
    assert ask(device, page, "PUT", "/assistant/speech/included", SPOKEN) == (422, {"detail": code})

    page.status = 200
    choose(device, page)
    ask(device, page, "PUT", "/assistant/speech/included", SPOKEN)
    page.status = status
    found = answer(device, page)
    assert (found["origin"], found["answer"].startswith(words)) == ("catalogue", True)
    spoken = ask(device, page, "POST", "/assistant/speech/included/speak", {"text": "Wie weit?"})
    assert spoken == (502, {"detail": code})


def test_the_voice_needs_its_own_yes_and_has_the_same_voices(device: browser.Device, page: Gateway) -> None:
    listed = ask(device, page, "GET", "/assistant/speech")[1]["providers"]["included"]
    assert (listed["operator"], listed["host"], listed["speaks"]) == ("Fish Audio", None, False)
    refused = ask(device, page, "PUT", "/assistant/speech/included", {**SPOKEN, "agreed": False})
    assert (refused, page.paths) == ((422, {"detail": "not_agreed"}), [])

    ask(device, page, "PUT", "/assistant/speech/included", SPOKEN)
    heard = ask(device, page, "POST", "/assistant/speech/included/listen", b"sound", "audio/webm")
    assert heard == (200, {"text": "Ja."})
    said = ask(device, page, "POST", "/assistant/speech/included/speak", {"text": "Wie weit?"})
    assert said == (200, b"mp3")
    assert page.paths == ["/ki/speech/apikey/self", "/ki/speech/v1/asr", "/ki/speech/v1/tts"]
    assert json.loads(page.calls[-1].content)["reference_id"] == fish.VOICE
    assert page.calls[-1].headers["model"] == fish.SPEAKS
    # A yes for the voice is none for the model.
    assert ask(device, page, "GET", "/assistant/status")[1]["configured"] is False


def test_nothing_can_be_entered(device: browser.Device, page: Gateway) -> None:
    for extra in ({"url": "https://other.example.org"}, {"key": KEY}):
        body = {"provider": "included", **extra}
        assert ask(device, page, "PUT", "/assistant/settings", body) == (422, {"detail": "fixed_url"})
        refused = ask(device, page, "PUT", "/assistant/speech/included", {**SPOKEN, **extra})
        assert refused == (422, {"detail": "fixed_url"})
    assert page.paths == []


def test_without_the_entry_the_built_in_help_goes_on_and_says_so_once(
    device: browser.Device, page: Gateway
) -> None:
    choose(device, page)
    ask(device, page, "PUT", "/assistant/speech/included", SPOKEN)
    calls = len(page.calls)
    included.offer(ORIGIN, None)
    found = answer(device, page)
    assert found["origin"] == "catalogue"
    assert found["answer"].startswith("Die KI der Beta ist hier gerade nicht dabei.")
    turns = [
        {"role": "user", "content": "Homeoffice"},
        {"role": "assistant", "content": found["turn"]["content"], "mark": found["turn"]["mark"]},
    ]
    assert "Beta" not in answer(device, page, history=turns)["answer"]
    view = ask(device, page, "GET", "/assistant/status")[1]
    assert (view["configured"], view["reason"], view["included"]) == (False, "not_included", None)
    assert "included" not in ask(device, page, "GET", "/assistant/speech")[1]["providers"]
    assert ask(device, page, "POST", "/assistant/speech/included/speak", {"text": "Wie weit?"})[0] == 403
    assert len(page.calls) == calls


def test_another_operator_needs_a_new_yes(device: browser.Device, page: Gateway) -> None:
    choose(device, page)
    ask(device, page, "PUT", "/assistant/consent", {"case_data": True, "sensitive": True})
    ask(device, page, "PUT", "/assistant/speech/included", SPOKEN)
    calls = len(page.calls)
    changed = {name: {**service, "operator": "Somebody"} for name, service in ENTRY.items()}
    included.offer(ORIGIN, changed)
    assert answer(device, page)["answer"].startswith("Die KI der Beta kommt jetzt von jemand anderem.")
    assert ask(device, page, "POST", "/assistant/speech/included/speak", {"text": "Wie weit?"})[0] == 403
    assert len(page.calls) == calls
    view = choose(device, page)[1]
    assert (view["configured"], view["case_data"], view["sensitive"]) == (True, False, False)


@pytest.mark.parametrize(
    "path",
    ["https://other.example.org", "//other.example.org", "/ki/../other", "/ki?x", "ki", "", ".evil.org", 7],
)
def test_only_a_path_of_the_own_origin_counts(page: Gateway, path: Any) -> None:
    included.offer(ORIGIN, {"model": {**ENTRY["model"], "path": path}, "speech": "/ki/speech"})
    assert included.current() == included.Offer()


def test_a_server_offers_nothing(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    for name in VARIABLES:
        monkeypatch.delenv(f"OPENSTEUER_ASSISTANT_{name}", raising=False)
    assert client.get("/assistant/status").json()["included"] is None
    assert "included" not in client.get("/assistant/speech").json()["providers"]
    refused = client.put("/assistant/settings", json={"provider": "included"})
    assert (refused.status_code, refused.json()["detail"]) == (422, "not_included")
    assert client.put("/assistant/speech/included", json=SPOKEN).json()["detail"] == "not_included"
    monkeypatch.setenv("OPENSTEUER_ASSISTANT_PROVIDER", "included")
    monkeypatch.setenv("OPENSTEUER_ASSISTANT_MODEL", "m")
    assert client.get("/assistant/status").json()["reason"] == "unknown_provider"
