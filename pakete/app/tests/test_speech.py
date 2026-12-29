"""Speech for the voice interview: what every service has to keep to, with made-up ones on this computer.

A new service joins `ADAPTERS` and one line of `CHOICES`; the contract below then holds for it as well.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from assistant_fake import VARIABLES
from fastapi.testclient import TestClient
from opensteuer_app.assist import included, speech
from opensteuer_app.assist.speech_providers import ADAPTERS, fish

SOUND = b"\x1aE\xdf\xa3 made-up sound"
SPEECH_KEY = "speech-test-key-123"
WEBM = {"Content-Type": "audio/webm;codecs=opus"}


class FakeSpeech:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.checks: list[dict[str, Any]] = []
        self.models = ["chat-model", "whisper-large", "kokoro"]
        self.status = 200
        # Models that cost something and find no credit.
        self.unpaid: tuple[str, ...] = ()
        self.url = ""


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeSpeech]:
    for name in VARIABLES:
        monkeypatch.delenv(f"OPENSTEUER_ASSISTANT_{name}", raising=False)
    fake = FakeSpeech()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            fake.checks.append({"path": self.path, "auth": self.headers.get("Authorization")})
            self._send(json.dumps({"data": [{"id": name} for name in fake.models]}).encode())

        def do_POST(self) -> None:
            content = self.rfile.read(int(self.headers["Content-Length"]))
            fake.requests.append(
                {
                    "path": self.path,
                    "auth": self.headers.get("Authorization"),
                    "model": self.headers.get("model"),
                    "type": self.headers["Content-Type"],
                    "content": content,
                }
            )
            listens = self.path in ("/v1/asr", "/v1/audio/transcriptions")
            unpaid = self.headers.get("model") in fake.unpaid
            self._send(b'{"text": "<|speaker:0|> 18 Kilometer."}' if listens else b"mp3", unpaid)

        def _send(self, content: bytes, unpaid: bool = False) -> None:
            self.send_response(402 if unpaid else fake.status)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *args: Any) -> None:
            return None

    running = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=running.serve_forever, daemon=True).start()
    fake.url = f"http://127.0.0.1:{running.server_address[1]}"
    monkeypatch.setattr(fish, "URL", fake.url)
    try:
        yield fake
    finally:
        running.shutdown()
        running.server_close()


# What a person enters for each service.
CHOICES: dict[str, dict[str, Any]] = {"compatible": {"url": "SERVER"}, "fish": {}}
# The one of the host has no key and is offered only by a page: test_included.py.
every_service = pytest.mark.parametrize("provider", list(CHOICES))


def use(client: TestClient, server: FakeSpeech, provider: str, **extra: Any) -> Any:
    entered = {name: server.url if value == "SERVER" else value for name, value in CHOICES[provider].items()}
    body = {"key": SPEECH_KEY, "listen": True, "speak": True, "agreed": True, **entered, **extra}
    return client.put(f"/assistant/speech/{provider}", json=body)


def view(client: TestClient, provider: str) -> dict[str, Any]:
    return dict(client.get("/assistant/speech").json()["providers"][provider])


def listen(client: TestClient, provider: str) -> Any:
    return client.post(f"/assistant/speech/{provider}/listen", content=SOUND, headers=WEBM)


def speak(client: TestClient, provider: str) -> Any:
    return client.post(f"/assistant/speech/{provider}/speak", json={"text": "Wie weit?"})


def test_every_service_is_in_the_contract() -> None:
    assert {*CHOICES, included.NAME} == set(ADAPTERS)


@every_service
def test_off_until_chosen(client: TestClient, server: FakeSpeech, provider: str) -> None:
    assert client.get("/assistant/speech").json()["offered"] is True
    now = view(client, provider)
    assert (now["host"], now["listens"], now["speaks"], now["has_key"]) == (None, False, False, False)
    assert listen(client, provider).status_code == 403
    assert speak(client, provider).status_code == 403
    assert (server.requests, server.checks) == ([], [])


@every_service
def test_listens_and_speaks_with_its_own_key(client: TestClient, server: FakeSpeech, provider: str) -> None:
    assert use(client, server, provider).status_code == 200
    now = view(client, provider)
    assert (now["listens"], now["speaks"], now["has_key"]) == (True, True, True)
    # Choosing asked whether the key works, without sending a sound or a sentence.
    assert [check["auth"] for check in server.checks] == [f"Bearer {SPEECH_KEY}"]
    assert server.requests == []
    assert listen(client, provider).json() == {"text": "18 Kilometer."}
    said = speak(client, provider)
    assert (said.content, said.headers["content-type"]) == (b"mp3", "audio/mpeg")
    listened, spoken = server.requests
    assert SOUND in listened["content"]
    assert "Wie weit?" in spoken["content"].decode()
    assert {listened["auth"], spoken["auth"]} == {f"Bearer {SPEECH_KEY}"}
    others = [name for name in CHOICES if name != provider]
    assert [view(client, name)["has_key"] for name in others] == [False] * len(others)


@every_service
@pytest.mark.parametrize(("may_listen", "may_speak"), [(True, False), (False, True)])
def test_does_only_what_it_was_chosen_for(
    client: TestClient, server: FakeSpeech, provider: str, may_listen: bool, may_speak: bool
) -> None:
    use(client, server, provider, listen=may_listen, speak=may_speak)
    assert (view(client, provider)["listens"], view(client, provider)["speaks"]) == (may_listen, may_speak)
    assert (listen(client, provider).status_code == 200) is may_listen
    assert (speak(client, provider).status_code == 200) is may_speak
    assert len(server.requests) == 1


@every_service
def test_a_service_outside_needs_a_yes(
    client: TestClient, server: FakeSpeech, provider: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("opensteuer_app.assist.speech_providers.base.is_private_host", lambda host: False)
    refused = use(client, server, provider, agreed=False)
    assert (refused.status_code, refused.json()["detail"]) == (422, "not_agreed")
    assert (view(client, provider)["host"], server.checks) == (None, [])
    assert use(client, server, provider).status_code == 200
    assert view(client, provider)["local"] is False
    assert speak(client, provider).status_code == 200


@every_service
def test_the_key_stays_in_the_file(
    client: TestClient, server: FakeSpeech, provider: str, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    file = tmp_path / "test.assistant.json"
    answers = [use(client, server, provider).text]
    assert SPEECH_KEY in file.read_text()
    assert file.stat().st_mode & 0o777 == 0o600
    # Chosen again without the key, it is still there.
    answers.append(use(client, server, provider, key=None).text)
    assert view(client, provider)["has_key"] is True
    server.status = 401
    answers += [listen(client, provider).text, use(client, server, provider).text]
    answers += [client.get("/assistant/speech").text, client.get("/assistant/settings").text]
    # The language model is another choice.
    client.put("/assistant/settings", json={"provider": "off"})
    assert view(client, provider)["has_key"] is True
    client.delete(f"/assistant/speech/{provider}")
    now = view(client, provider)
    assert (now["host"], now["has_key"]) == (None, False)
    assert SPEECH_KEY not in "".join(answers) + caplog.text + file.read_text()


@every_service
def test_a_wrong_key_is_found_while_choosing(client: TestClient, server: FakeSpeech, provider: str) -> None:
    server.status = 401
    refused = use(client, server, provider)
    assert (refused.status_code, refused.json()) == (422, {"detail": "invalid_key"})
    assert view(client, provider)["has_key"] is False


@every_service
def test_errors_say_nothing_of_the_service(client: TestClient, server: FakeSpeech, provider: str) -> None:
    use(client, server, provider)
    server.status = 401
    assert (listen(client, provider).status_code, listen(client, provider).json()) == (
        502,
        {"detail": "invalid_key"},
    )
    address = f"/assistant/speech/{provider}/listen"
    not_sound = client.post(address, content=b"x", headers={"Content-Type": "text/plain"})
    assert not_sound.status_code == 415
    too_long = client.post(address, content=b"0" * (speech.MAX_AUDIO_BYTES + 1), headers=WEBM)
    assert too_long.status_code == 413


@every_service
def test_not_offered_where_nobody_may_choose(
    client: TestClient, server: FakeSpeech, provider: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    use(client, server, provider)
    monkeypatch.setenv("OPENSTEUER_ASSISTANT_USER_CONFIG", "0")
    assert client.get("/assistant/speech").json() == {"offered": False, "providers": {}}
    assert use(client, server, provider).status_code == 403
    assert speak(client, provider).status_code == 403


def test_services_are_named_only_in_their_own_file() -> None:
    folder = Path(speech.__file__).parent
    others = [file for file in folder.rglob("*.py") if file.name not in ("fish.py", "__init__.py")]
    assert [file.name for file in others if "fish" in file.read_text(encoding="utf-8").lower()] == []


def test_an_unknown_service(client: TestClient, server: FakeSpeech) -> None:
    body = {"listen": True, "speak": True, "agreed": True}
    assert client.put("/assistant/speech/nobody", json=body).status_code == 404
    assert client.delete("/assistant/speech/nobody").status_code == 404


def test_compatible_server_at_home(client: TestClient, server: FakeSpeech) -> None:
    # In the own network neither a yes nor a key is needed.
    assert use(client, server, "compatible", key=None, agreed=False).status_code == 200
    assert view(client, "compatible")["local"] is True
    listen(client, "compatible")
    speak(client, "compatible")
    listened, spoken = server.requests
    assert (listened["path"], listened["auth"]) == ("/v1/audio/transcriptions", None)
    assert b"whisper-large" in listened["content"]
    assert (spoken["path"], json.loads(spoken["content"])["model"]) == ("/v1/audio/speech", "kokoro")
    server.models = ["chat-model"]
    assert use(client, server, "compatible").json()["detail"] == "cannot_listen"
    assert use(client, server, "compatible", listen=False).json()["detail"] == "cannot_speak"
    assert use(client, server, "compatible", url="").json()["detail"] == "missing_url"
    assert use(client, server, "compatible", url="http://speech.example.org").json()["detail"] == (
        "https_required"
    )


def test_a_kept_key_does_not_follow_to_another_address(client: TestClient, server: FakeSpeech) -> None:
    use(client, server, "compatible")
    use(client, server, "compatible", key=None, url=f"{server.url}/")
    assert server.checks[-1]["auth"] is None


def test_fish_audio(client: TestClient, server: FakeSpeech, monkeypatch: pytest.MonkeyPatch) -> None:
    assert use(client, server, "fish", key=None).json()["detail"] == "missing_key"
    assert use(client, server, "fish", url="https://other.example.org").json()["detail"] == "fixed_url"
    use(client, server, "fish", voice="my-voice")
    assert view(client, "fish")["host"] == "api.fish.audio"
    listen(client, "fish")
    speak(client, "fish")
    listened, spoken = server.requests
    assert (listened["path"], listened["model"]) == ("/v1/asr", fish.LISTENS)
    assert (spoken["path"], spoken["model"]) == ("/v1/tts", fish.SPEAKS)
    assert json.loads(spoken["content"])["reference_id"] == "my-voice"
    # Without a choice it is always the same voice, not another one for every sentence.
    use(client, server, "fish")
    speak(client, "fish")
    assert json.loads(server.requests[-1]["content"])["reference_id"] == fish.VOICE


def test_without_credit_the_free_model_reads_aloud_and_listening_says_why(
    client: TestClient, server: FakeSpeech
) -> None:
    use(client, server, "fish", voice="my-voice")
    server.unpaid = (fish.SPEAKS, fish.LISTENS)
    said = speak(client, "fish")
    assert (said.status_code, said.content) == (200, b"mp3")
    assert [asked["model"] for asked in server.requests] == [fish.SPEAKS, fish.SPEAKS_FREE]
    first, second = (json.loads(asked["content"]) for asked in server.requests)
    # The same sentence with the same voice.
    assert first == second
    heard = listen(client, "fish")
    assert (heard.status_code, heard.json()) == (502, {"detail": "no_credit"})
    # Another failure is not tried a second time.
    server.unpaid, server.status, server.requests = (), 429, []
    assert (speak(client, "fish").json(), len(server.requests)) == ({"detail": "limit"}, 1)


@every_service
def test_an_empty_credit_is_named(client: TestClient, server: FakeSpeech, provider: str) -> None:
    use(client, server, provider)
    server.status = 402
    assert speak(client, provider).json() == {"detail": "no_credit"}
    assert listen(client, provider).json() == {"detail": "no_credit"}


def test_what_needs_the_second_yes(client: TestClient) -> None:
    found = client.get("/assistant/speech/private/2025").json()
    assert "tp.{taxpayer}.church_member" in found["questions"]
    assert "tp.{taxpayer}.disability_degree" in found["questions"]
    assert "src.{source}.commuting_km" not in found["questions"]
    assert "disability" in found["topics"]
    assert "commute" not in found["topics"]
