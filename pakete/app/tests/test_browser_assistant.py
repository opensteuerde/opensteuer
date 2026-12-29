"""The assistant without sockets: Python builds the request and reads the answer, the page sends it."""

from __future__ import annotations

import asyncio
import io
import json
import logging
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from assistant_fake import KEY, VARIABLES, FakeProvider, running
from opensteuer_app import browser
from opensteuer_app.assist import network, providers
from test_browser import _prepared, ask, employee  # noqa: F401

QUESTION = {"year": 2026, "message": "Wie viel bekomme ich zurück?"}


class Page:
    """Sends what Python built, like the page does with `fetch`."""

    def __init__(self) -> None:
        self.calls: list[network.Call] = []
        self.failure: str | None = None
        self.on_next: Callable[[], None] = lambda: None
        self.closed = 0
        self._pieces: Iterator[bytes] = iter(())

    async def open(self, call: network.Call) -> int | str:
        if call.url.startswith("device:"):
            return "unreachable"  # this page is in no app shell
        self.calls.append(call)
        if self.failure:
            return self.failure
        answer = httpx.request(call.method, call.url, headers=call.headers, content=call.content)
        self._pieces = iter([answer.content[i : i + 5] for i in range(0, len(answer.content), 5)])
        return answer.status_code

    async def next(self) -> bytes | str | None:
        self.on_next()
        return self.failure or next(self._pieces, None)

    def close(self) -> None:
        self.closed += 1


@pytest.fixture
def page(monkeypatch: pytest.MonkeyPatch) -> Page:
    for name in VARIABLES:
        monkeypatch.delenv(f"OPENSTEUER_ASSISTANT_{name}", raising=False)
    monkeypatch.setattr(providers, "_known_way", {})
    monkeypatch.setattr(providers, "_known_local", {})
    return Page()


@pytest.fixture
def server() -> Iterator[FakeProvider]:
    with running("compatible") as fake:
        # An Ollama that has not installed the model: the data would leave this computer.
        fake.pages["/api/tags"] = {"models": []}
        fake.pages["/v1/models"] = {"data": [{"id": "big"}]}
        yield fake


def call(device: browser.Device, page: Page, method: str, target: str, body: Any = None) -> Any:
    raw = b"" if body is None else json.dumps(body).encode()
    status, _, content = asyncio.run(device.request(method, target, "application/json", raw, None, page))
    assert status < 300, (target, content)
    return json.loads(content)


def choose(device: browser.Device, page: Page, server: FakeProvider) -> Any:
    body = {"provider": "compatible", "url": server.url, "model": "big", "key": KEY}
    return call(device, page, "PUT", "/assistant/settings", body)


def stream(device: browser.Device, page: Page, **extra: Any) -> tuple[list[Any], list[bytes]]:
    pieces: list[bytes] = []
    body = json.dumps({**QUESTION, **extra}).encode()
    asyncio.run(
        device.request(
            "POST",
            "/assistant/stream",
            "application/json",
            body,
            None,
            page,
            lambda _s, _h, p: pieces.append(p),
        )
    )
    return [json.loads(line) for line in b"".join(pieces).splitlines()], pieces


def test_the_answer_arrives_in_pieces_and_sees_the_case_only_after_a_yes(
    tmp_path: Path, page: Page, server: FakeProvider
) -> None:
    device = browser.Device(str(tmp_path / "one"))
    case = employee(device)
    view = choose(device, page, server)
    assert (view["configured"], view["local"], view["case_data"]) == (True, False, False)
    assert server.requests == []  # choosing a model asks it nothing

    events, pieces = stream(device, page, assessment_id=case)
    assert [e["type"] for e in events][-2:] == ["sources", "done"]
    assert events[-1]["origin"] == "model"
    assert len(pieces) > 5
    sent = server.requests[-1]
    assert sent["auth"] == f"Bearer {KEY}"
    assert "548" not in json.dumps(sent["body"])
    assert "Kim" not in json.dumps(sent["body"])

    call(device, page, "PUT", "/assistant/consent", {"case_data": True, "sensitive": False})
    stream(device, page, assessment_id=case)
    assert "548" in server.system_of()
    assert "Kim" not in json.dumps(server.requests[-1]["body"])


def test_the_key_stays_on_the_device(
    tmp_path: Path, page: Page, server: FakeProvider, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    device = browser.Device(str(tmp_path / "one"))
    case = employee(device)
    choose(device, page, server)
    call(device, page, "PUT", "/assistant/consent", {"case_data": True, "sensitive": True})
    state, backup = device.state(), device.backup()
    assert state is not None
    with zipfile.ZipFile(io.BytesIO(backup)) as archive:
        assert archive.namelist() == ["opensteuer.db"]
        assert KEY.encode() not in archive.read("opensteuer.db")

    again = browser.Device(str(tmp_path / "two"))
    again.open(*state)
    assert call(again, page, "GET", "/assistant/status")["has_key"] is True
    again.restore(backup)
    view = call(again, page, "GET", "/assistant/status")
    # The model stays set up, but the yes was given for the data before.
    assert (view["has_key"], view["case_data"], view["sensitive"]) == (True, False, False)

    other = browser.Device(str(tmp_path / "three"))
    other.restore(backup)
    assert call(other, page, "GET", "/assistant/status")["has_key"] is False

    server.status = 401
    stream(device, page, assessment_id=case)
    assert KEY not in caplog.text
    assert all(KEY not in sent.url and KEY not in repr(sent) for sent in page.calls)
    call(device, page, "PUT", "/assistant/settings", {"provider": "off"})
    state = device.state()
    assert state is not None and state[1] is not None
    with zipfile.ZipFile(io.BytesIO(state[1])) as archive:
        assert all(KEY.encode() not in archive.read(name) for name in archive.namelist())


@pytest.mark.parametrize(
    ("url", "failure", "code"),
    [
        ("http://127.0.0.1:9", "unreachable", "unreachable"),
        # A program on this computer needs no internet.
        ("http://127.0.0.1:9", "offline", "unreachable"),
        ("https://llm.example.org", "offline", "offline"),
        ("https://llm.example.org", "timeout", "timeout"),
    ],
)
def test_no_answer_is_a_code_and_the_built_in_help_answers(
    tmp_path: Path, page: Page, url: str, failure: str, code: str
) -> None:
    device = browser.Device(str(tmp_path / "one"))
    page.failure = failure
    draft = {"provider": "compatible", "url": url}
    assert call(device, page, "POST", "/assistant/models", draft) == {"models": [], "error": code}
    call(device, page, "PUT", "/assistant/settings", {**draft, "model": "m"})
    events, _ = stream(device, page)
    assert [e["type"] for e in events][:2] == ["restart", "notice"]
    assert events[-1]["origin"] == "catalogue"


def test_an_account_that_forbids_pages_is_not_called_a_wrong_key(
    tmp_path: Path, page: Page, server: FakeProvider
) -> None:
    device = browser.Device(str(tmp_path / "one"))
    server.status = 401
    server.pages["/v1/models"] = {"error": {"message": "CORS requests are not allowed for this Organization"}}
    draft = {"provider": "compatible", "url": server.url, "key": KEY}
    assert call(device, page, "POST", "/assistant/models", draft)["error"] == "browser_refused"
    server.pages["/v1/models"] = {"error": {"message": "invalid key"}}
    assert call(device, page, "POST", "/assistant/models", draft)["error"] == "invalid_key"


def test_anthropic_hears_that_the_request_comes_from_a_page(tmp_path: Path, page: Page) -> None:
    device = browser.Device(str(tmp_path / "one"))
    page.failure = "unreachable"
    call(device, page, "POST", "/assistant/models", {"provider": "anthropic", "key": KEY})
    assert page.calls[-1].url == "https://api.anthropic.com/v1/models?limit=1000"
    assert page.calls[-1].headers["anthropic-dangerous-direct-browser-access"] == "true"


def test_an_ended_answer_gets_no_other_one(tmp_path: Path, page: Page, server: FakeProvider) -> None:
    device = browser.Device(str(tmp_path / "one"))
    choose(device, page, server)

    def stop() -> None:
        if len(server.requests) == 1:
            page.failure = "cancelled"

    page.on_next = stop
    closed = page.closed
    events, _ = stream(device, page)
    assert all(event["type"] == "text" for event in events)
    assert page.closed > closed


def test_an_answer_goes_on_while_the_data_are_replaced(
    tmp_path: Path, page: Page, server: FakeProvider
) -> None:
    folder = tmp_path / "one"
    device = browser.Device(str(folder))
    case = employee(device)
    choose(device, page, server)
    state = device.state()
    assert state is not None
    replaced = []

    def replace() -> None:
        if server.requests and not replaced:
            replaced.append(True)
            device.open(*state)

    page.on_next = replace
    events, _ = stream(device, page, assessment_id=case)
    assert replaced
    assert events[-1]["origin"] == "model"
    assert len(list(folder.iterdir())) == 1  # nothing of the data before is left
    assert ask(device, "GET", "/households")


def test_speech_goes_through_the_page_and_its_yes_does_not_outlive_the_data(
    tmp_path: Path, page: Page, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    sound = bytes(range(256)) * 40
    answers = {
        "/apikey/self": b"{}",
        "/v1/asr": b'{"text": "18 Kilometer"}',
        "/v1/tts": sound,
    }

    def answer(method: str, url: str, **_: Any) -> httpx.Response:
        return httpx.Response(200, content=answers[url.removeprefix("https://api.fish.audio")])

    monkeypatch.setattr(httpx, "request", answer)
    device = browser.Device(str(tmp_path / "one"))
    chosen = {"key": KEY, "listen": True, "speak": True, "agreed": True}
    assert call(device, page, "PUT", "/assistant/speech/fish", chosen)["providers"]["fish"]["listens"] is True

    def ask_speech(role: str, kind: str, body: bytes) -> tuple[int, bytes]:
        target = f"/assistant/speech/fish/{role}"
        status, _, content = asyncio.run(device.request("POST", target, kind, body, None, page))
        return status, content

    # Sound is no text in either direction.
    assert ask_speech("listen", "audio/webm;codecs=opus", sound) == (200, b'{"text":"18 Kilometer"}')
    assert sound in page.calls[-1].content
    assert ask_speech("speak", "application/json", b'{"text": "Wie weit?"}') == (200, sound)
    count = len(page.calls)
    assert ask_speech("listen", "audio/webm", b"0" * 5_000_001)[0] == 413
    assert len(page.calls) == count
    assert KEY not in caplog.text
    assert all(KEY not in sent.url and KEY not in repr(sent) for sent in page.calls)

    backup = device.backup()
    with zipfile.ZipFile(io.BytesIO(backup)) as archive:
        assert all(KEY.encode() not in archive.read(name) for name in archive.namelist())
    device.restore(backup)
    view = call(device, page, "GET", "/assistant/speech")["providers"]["fish"]
    assert (view["has_key"], view["listens"], view["speaks"]) == (True, False, False)
    assert ask_speech("speak", "application/json", b'{"text": "Wie weit?"}')[0] == 403
    assert len(page.calls) == count


def test_a_spoken_sentence_goes_through_the_page_and_only_after_a_yes(
    tmp_path: Path, page: Page, server: FakeProvider
) -> None:
    device = browser.Device(str(tmp_path / "one"))
    case = employee(device)
    choose(device, page, server)
    body = {
        "assessment_id": case,
        "sentence": "Ich fahre 24 Kilometer zur Arbeit.",
        "screen": ["src.s1.commuting_km"],
        "asked": None,
    }
    told = call(device, page, "POST", "/assistant/sentence", body)
    assert told == {"understood": False, "answers": [], "unused": []}
    assert server.requests == []
    call(device, page, "PUT", "/assistant/consent", {"case_data": True, "sensitive": False})
    server.replies = [server.answer('{"antworten": [{"frage": "F1", "wert": "24 Kilometer"}]}')]
    told = call(device, page, "POST", "/assistant/sentence", body)
    assert told["answers"] == [{"key": "src.s1.commuting_km", "value": "24", "sure": True}]
    assert page.calls[-1].url.startswith(server.url)
