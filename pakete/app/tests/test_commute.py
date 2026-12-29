"""Distance between two addresses with a fake map service; no test reaches the network."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from conftest import new_assessment
from fastapi.testclient import TestClient
from opensteuer_app import commute, database
from opensteuer_app.api import create_app
from sqlalchemy import create_engine, text

HOME, WORK = "Beispielstraße 2, 12345 Musterstadt", "Beispielweg 1, 54321 Beispielhausen"
GEOCODER, ROUTER = "http://map.example.org/geo", "http://map.example.org/roads"


def _item(road: str, number: str, postcode: str, town: str, **more: Any) -> dict[str, Any]:
    address = {"road": road, "house_number": number, "postcode": postcode, "town": town}
    place = {"lat": "48.1", "lon": "9.1", "address": address | {"ISO3166-2-lvl4": "DE-BW"}}
    place["address"] |= more.pop("address", {})
    return place | more


class FakeMap:
    def __init__(self) -> None:
        self.places: dict[str, Any] = {
            HOME: [_item("Beispielstraße", "2", "12345", "Musterstadt")],
            WORK: [
                _item(
                    "Beispielweg",
                    "1",
                    "54321",
                    "Beispielhausen",
                    lat="48.2",
                    address={"ISO3166-2-lvl4": "DE-BY"},
                )
            ],
        }
        self.route: httpx.Response | Exception = httpx.Response(
            200, json={"trip": {"summary": {"length": 12.96}}}
        )
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == "/geo/search":
            found = self.places.get(request.url.params["q"], [])
            if isinstance(found, Exception):
                raise found
            return found if isinstance(found, httpx.Response) else httpx.Response(200, json=found)
        assert request.url.path == "/roads/route"
        if isinstance(self.route, Exception):
            raise self.route
        return self.route


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeMap]:
    service = FakeMap()
    transport = httpx.MockTransport(service)

    def stream(method: str, url: str, **options: Any) -> Any:
        return httpx.Client(transport=transport).stream(method, url, **options)

    monkeypatch.setattr(commute.httpx, "stream", stream)
    monkeypatch.setattr(commute, "PAUSE_SECONDS", 0)
    monkeypatch.setenv("OPENSTEUER_GEOCODER_URL", GEOCODER)
    monkeypatch.setenv("OPENSTEUER_ROUTER_URL", ROUTER)
    yield service


def _ask(client: TestClient, **more: Any) -> httpx.Response:
    return client.post("/commute/distance", json={"home": HOME, "work": WORK} | more)


def test_full_kilometres_of_the_shortest_road(client: TestClient, fake: FakeMap) -> None:
    answer = _ask(client)
    assert answer.status_code == 200, answer.text
    assert answer.json() == {
        "km": 12,
        "state": "BY",
        "home": {"places": [HOME], "chosen": 0},
        "work": {"places": [WORK], "chosen": 0},
    }
    search, _, route = fake.requests
    assert search.url.params["countrycodes"] == "de"
    assert {request.headers["user-agent"] for request in fake.requests} == {"opensteuer"}
    sent = json.loads(route.content)
    assert (sent["costing"], sent["costing_options"]) == ("auto", {"auto": {"shortest": True}})
    assert HOME not in route.content.decode()
    # Asked again, nothing is sent again.
    assert _ask(client, home=f"  {HOME.upper()} ").json()["km"] == 12
    assert len(fake.requests) == 3


def test_several_places_are_offered(client: TestClient, fake: FakeMap) -> None:
    fake.places[HOME] = [
        _item("Beispielstraße", "2", "12345", "Musterstadt", address={"suburb": "Nord"}),
        _item("Beispielstraße", "2", "12345", "Musterstadt", lat="48.1001"),
        _item("Beispielstraße", "2", "12345", "Musterstadt", lat="48.3", address={"suburb": "Süd"}),
        # The same street in another postcode, although one was given.
        _item("Beispielstraße", "2", "12399", "Musterstadt", lat="48.4"),
    ]
    answer = _ask(client).json()
    assert answer["home"] == {"places": [f"{HOME} (Nord)", f"{HOME} (Süd)"], "chosen": None}
    assert (answer["km"], answer["state"]) == (None, "BY")
    chosen = _ask(client, home_choice=1).json()
    assert (chosen["km"], chosen["home"]["chosen"]) == (12, 1)
    assert json.loads(fake.requests[-1].content)["locations"][0]["lat"] == "48.3"


def test_a_place_with_another_postcode_is_only_offered(client: TestClient, fake: FakeMap) -> None:
    fake.places[HOME] = [_item("Beispielstraße", "2", "12399", "Musterstadt")]
    assert _ask(client).json()["home"]["chosen"] is None


def test_a_town_without_a_street_is_not_an_address(client: TestClient, fake: FakeMap) -> None:
    fake.places[WORK] = [
        {"lat": "48", "lon": "9", "address": {"town": "Beispielhausen", "postcode": "54321"}}
    ]
    answer = _ask(client)
    assert (answer.status_code, answer.json()) == (422, {"detail": "work_not_found"})


@pytest.mark.parametrize(
    ("broken", "status", "code"),
    [
        (httpx.Response(200, json=[]), 422, "home_not_found"),
        (httpx.ConnectTimeout("no answer"), 503, "unavailable"),
        (httpx.Response(500, text="sorry"), 503, "unavailable"),
        (httpx.Response(302, headers={"location": "http://127.0.0.1/"}), 503, "unavailable"),
        (httpx.Response(200, text="<html>"), 503, "unavailable"),
        (httpx.Response(200, json=[{"lat": "48"}]), 503, "unavailable"),
        (httpx.Response(200, content=b" " * (commute.MAX_ANSWER_BYTES + 1)), 503, "unavailable"),
    ],
)
def test_the_search_fails(
    client: TestClient, fake: FakeMap, broken: httpx.Response | Exception, status: int, code: str
) -> None:
    fake.places[HOME] = broken
    answer = _ask(client)
    assert (answer.status_code, answer.json()) == (status, {"detail": code})


@pytest.mark.parametrize(
    ("broken", "status", "code"),
    [
        (httpx.Response(400, json={"error_code": 442}), 422, "no_route"),
        (httpx.Response(200, json={"trip": {}}), 503, "unavailable"),
        (httpx.ReadTimeout("slow"), 503, "unavailable"),
    ],
)
def test_the_road_fails(
    client: TestClient, fake: FakeMap, broken: httpx.Response | Exception, status: int, code: str
) -> None:
    fake.route = broken
    answer = _ask(client)
    assert (answer.status_code, answer.json()) == (status, {"detail": code})


def test_addresses_stay_out_of_logs_and_errors(
    client: TestClient, fake: FakeMap, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    _ask(client)
    fake.places["Geheimweg 7, 99999 Nirgends"] = httpx.Response(500)
    failed = _ask(client, home="Geheimweg 7, 99999 Nirgends")
    invalid = _ask(client, home="Geheimweg 7 " * 50)
    assert (failed.status_code, invalid.status_code) == (503, 422)
    assert "OPENSTEUER_GEOCODER_URL failed (HTTPStatusError)" in caplog.text
    for shown in (caplog.text, failed.text, invalid.text):
        for secret in ("Geheimweg", "Beispiel", "Musterstadt", "Nirgends"):
            assert secret not in shown


def test_a_client_cannot_choose_the_service(client: TestClient, fake: FakeMap) -> None:
    assert _ask(client, url="http://127.0.0.1/").status_code == 422
    assert fake.requests == []


@pytest.mark.parametrize("value", ["", "ftp://map.example.org", "nonsense"])
def test_switched_off(client: TestClient, monkeypatch: pytest.MonkeyPatch, fake: FakeMap, value: str) -> None:
    assert client.get("/commute/status").json() == {"distance": True}
    monkeypatch.setenv("OPENSTEUER_ROUTER_URL", value)
    assert client.get("/commute/status").json() == {"distance": False}
    assert _ask(client).status_code == 404
    assert fake.requests == []


def test_a_second_request_waits(monkeypatch: pytest.MonkeyPatch, client: TestClient, fake: FakeMap) -> None:
    waits: list[object] = []
    monkeypatch.setattr(commute, "PAUSE_SECONDS", 60)
    monkeypatch.setattr(commute.time, "sleep", waits.append)
    _ask(client)
    # Two searches at the same service; the road is asked at another one.
    assert waits == [60]


# -- addresses of the case ----------------------------------------------------------------------------------


def _case(client: TestClient) -> int:
    case = new_assessment(client, year=2026)
    body = {
        "add": [
            {"kind": "taxpayer", "id": "p1", "label": "Jana"},
            {
                "kind": "source",
                "id": "s1",
                "taxpayer_id": "p1",
                "source_kind": "employment",
                "label": "Muster GmbH",
            },
        ],
        "addresses": {"p1": f"  {HOME}\n", "s1": WORK},
    }
    answer = client.post(f"/assessments/{case}/changes", json=body)
    assert answer.status_code == 200, answer.text
    return case


def _addresses(assessment: dict[str, Any]) -> dict[str, str | None]:
    return {entity["id"]: entity["address"] for entity in assessment["entities"]}


def test_addresses_travel_with_the_case(client: TestClient) -> None:
    case = _case(client)
    known = {"p1": HOME, "s1": WORK}
    assert _addresses(client.get(f"/assessments/{case}").json()) == known
    file = client.get(f"/assessments/{case}/export").json()
    assert _addresses(client.post("/import", json=file).json()) == known
    assert _addresses(client.post(f"/assessments/{case}/years", json={"year": 2025}).json()) == known
    # A file of an older version has none.
    del file["labels"]["addresses"]
    assert _addresses(client.post("/import", json=file).json()) == {"p1": None, "s1": None}


def test_addresses_are_checked_and_removed(client: TestClient) -> None:
    case = _case(client)
    url = f"/assessments/{case}/changes"
    assert client.post(url, json={"addresses": {"p1": "x" * 201}}).status_code == 422
    assert client.post(url, json={"addresses": {"p9": HOME}}).status_code == 404
    child = {"kind": "child", "id": "k1", "links": [{"taxpayer_id": "p1"}]}
    assert client.post(url, json={"add": [child], "addresses": {"k1": HOME}}).status_code == 422
    changed = client.post(url, json={"addresses": {"p1": None}}).json()["assessment"]
    assert _addresses(changed) == {"p1": None, "s1": WORK}


def test_a_database_of_an_older_version_keeps_working(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'old.db'}"
    with TestClient(create_app(url)) as client:
        case = new_assessment(client)
        client.post(f"/assessments/{case}/entities", json={"kind": "taxpayer", "id": "p1", "label": "Jana"})
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE entity DROP COLUMN address"))
    engine.dispose()
    for _ in range(2):
        database.make_session_factory(url)
    with TestClient(create_app(url)) as client:
        assert _addresses(client.get(f"/assessments/{case}").json()) == {"p1": None}
        changed = client.post(f"/assessments/{case}/changes", json={"addresses": {"p1": HOME}})
        assert _addresses(changed.json()["assessment"]) == {"p1": HOME}
