"""The program inside a browser: requests without a server, keeping and restoring the data (browser.py)."""

from __future__ import annotations

import asyncio
import io
import json
import sqlite3
import sys
import zipfile
from base64 import b64encode
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import anyio.to_thread
import pytest
from opensteuer_app import browser, calendar_worker, crypto_worker, document_worker, documents, rule_data
from opensteuer_app.assist import network, providers
from opensteuer_app.assist.history import AnswerMarks
from PIL import Image
from test_bank_certificate import sample

Json = Any


@pytest.fixture(autouse=True)
def _prepared(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """`prepare` changes the whole process; everything is put back for the other tests."""
    monkeypatch.setattr(anyio.to_thread, "run_sync", anyio.to_thread.run_sync)
    monkeypatch.setattr(documents, "run_worker", documents.run_worker)
    for module in (calendar_worker, crypto_worker, document_worker):
        monkeypatch.setattr(module, "_limit_resources", module._limit_resources)
    monkeypatch.setattr(network, "result", network.result)
    monkeypatch.setattr(network, "stream", network.stream)
    monkeypatch.setattr(providers, "FROM_BROWSER", False)
    monkeypatch.setattr(providers, "LIST_TIMEOUT_SECONDS", providers.LIST_TIMEOUT_SECONDS)
    for name in ("GEOCODER", "ROUTER", "RULES"):
        monkeypatch.setenv(f"OPENSTEUER_{name}_URL", "https://example.org")
    browser.prepare()
    yield


def ask(device: browser.Device, method: str, target: str, body: Json = None) -> Json:
    raw = b"" if body is None else json.dumps(body).encode()
    status, _, content = asyncio.run(device.request(method, target, "application/json", raw))
    assert status < 300, (target, content)
    return json.loads(content, parse_float=Decimal) if content else None


def employee(device: browser.Device, year: int = 2026) -> int:
    household = ask(device, "POST", "/households", {"name": "Erfunden"})["id"]
    case = ask(device, "POST", f"/households/{household}/assessments", {"year": year, "filing": "single"})[
        "id"
    ]
    facts = {
        "tp.a.birth_date": "1990-01-01",
        "tp.a.church_member": False,
        "tp.a.health_cost_support": True,
        "src.s1.gross_wage": "51266",
        "src.s1.wage_tax": "10000",
        "src.s1.tax_class": "1",
    }
    changes = {
        "add": [
            {"kind": "taxpayer", "id": "a", "label": "Kim"},
            {"kind": "source", "id": "s1", "taxpayer_id": "a", "source_kind": "employment"},
        ],
        "facts": [{"key": key, "value": value} for key, value in facts.items()],
    }
    ask(device, "POST", f"/assessments/{case}/changes", changes)
    return case


def balance(device: browser.Device, case: int) -> str:
    return ask(device, "GET", f"/assessments/{case}/result")["balance"]["total"]


def test_the_state_brings_the_same_case_back(tmp_path: Path) -> None:
    device = browser.Device(str(tmp_path / "one"))
    assert device.state() is None
    case = employee(device)
    assert balance(device, case) == "548.00"
    state = device.state()
    assert state is not None
    assert device.state() is None  # nothing new since then
    ask(device, "GET", f"/assessments/{case}/overview")
    assert device.state() is None  # reading changes nothing

    other = browser.Device(str(tmp_path / "two"))
    other.open(*state)
    assert balance(other, case) == "548.00"
    assert other.state() is None


def test_the_app_goes_on_with_other_data(tmp_path: Path) -> None:
    """A start comes from a picture of the memory: the app is there, the files are not (snapshot.mjs)."""
    source = browser.Device(str(tmp_path / "one"))
    case = employee(source)
    state = source.state()
    assert state is not None

    device = browser.Device(str(tmp_path / "two"))
    employee(device, 2025)
    app = device._app
    device.open(None, None)
    assert ask(device, "GET", "/households") == []
    device.rest()
    for file in (tmp_path / "two").rglob("*"):
        if file.is_file():
            file.unlink()
    device._folder.rmdir()
    device.open(*state)
    assert device._app is app
    assert balance(device, case) == "548.00"
    assert device.state() is None


def test_rules_that_were_kept_never_count_for_other_data(tmp_path: Path) -> None:
    device = browser.Device(str(tmp_path / "one"))
    case = employee(device, 2025)
    ask(device, "PUT", f"/assessments/{case}/submission", {"sent_on": "2026-03-01", "route": "paper"})
    app, folder = device._app, device._folder
    device.open(None, None)
    # What was read from the old folder is remembered by its path.
    assert device._app is not app and device._folder != folder


def test_no_two_starts_share_the_secret_for_answers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    made: list[AnswerMarks] = []
    renew = AnswerMarks.renew
    monkeypatch.setattr(AnswerMarks, "renew", lambda marks: (made.append(marks), renew(marks))[1])
    device = browser.Device(str(tmp_path / "one"))
    before = made[-1]._key
    device.open(None, None)
    assert made[-1] is made[0]
    assert made[-1]._key != before


def test_only_what_a_backup_holds_makes_it_old(tmp_path: Path) -> None:
    device = browser.Device(str(tmp_path / "one"))
    ask(device, "POST", "/disclaimer", {"version": 1})
    assert device.state() is not None and not device.backup_differs
    ask(
        device,
        "PUT",
        "/assistant/settings",
        {"provider": "compatible", "url": "http://127.0.0.1:9", "model": "m"},
    )
    assert device.state() is not None and not device.backup_differs
    employee(device)
    assert device.state() is not None and device.backup_differs
    ask(device, "PUT", "/assistant/settings", {"provider": "off"})
    assert device.state() is not None and not device.backup_differs
    device.restore(device.backup())
    assert device.state() is not None and device.backup_differs


def test_a_backup_replaces_everything(tmp_path: Path) -> None:
    device = browser.Device(str(tmp_path / "one"))
    case = employee(device)
    other = browser.Device(str(tmp_path / "two"))
    ask(other, "POST", "/households", {"name": "Vorher"})
    other.restore(device.backup())
    assert [h["name"] for h in ask(other, "GET", "/households")] == ["Erfunden"]
    assert balance(other, case) == "548.00"
    assert other.state() is not None  # has to be kept


def test_a_filed_return_keeps_its_rules_in_state_and_backup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    device = browser.Device(str(tmp_path / "one"))
    case = employee(device, 2025)
    before = balance(device, case)
    ask(device, "PUT", f"/assessments/{case}/submission", {"sent_on": "2026-03-01", "route": "paper"})
    state, backup = device.state(), device.backup()
    assert state is not None and state[1] is not None
    version = rule_data.BUNDLED_VERSION
    monkeypatch.setattr(rule_data, "BUNDLED_VERSION", "2027.12.31")
    for name in ("state", "backup"):
        other = browser.Device(str(tmp_path / name))
        if name == "state":
            other.open(*state)
        else:
            other.restore(backup)
        kept = next(tmp_path.joinpath(name).glob(f"*/rules/{version}/regeln/2025"))
        assert list(kept.glob("*.yaml"))
        assert balance(other, case) == before


def _zip(**files: bytes) -> bytes:
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as archive:
        for name, content in files.items():
            archive.writestr(name.replace("__", "/").replace("_db", ".db"), content)
    return packed.getvalue()


def _database(*statements: str) -> bytes:
    connection = sqlite3.connect(":memory:")
    for statement in statements:
        connection.execute(statement)
    content = connection.serialize()
    connection.close()
    return content


@pytest.mark.parametrize(
    ("packed", "code"),
    [
        (b"no zip", "damaged"),
        (_zip(), "damaged"),
        (_zip(opensteuer_db=b"no database"), "damaged"),
        (_zip(opensteuer_db=_database("CREATE TABLE assessment (id)"))[:-40], "damaged"),
        (_zip(opensteuer_db=_database("CREATE TABLE assessment (id)"), other__file=b"x"), "damaged"),
        (_zip(opensteuer_db=_database("CREATE TABLE fact (id)")), "damaged"),
        (_zip(opensteuer_db=_database("CREATE TABLE assessment (id)", "CREATE TABLE later (id)")), "newer"),
        (
            _zip(
                opensteuer_db=_database(
                    "CREATE TABLE assessment (id)",
                    "CREATE TRIGGER t AFTER INSERT ON assessment BEGIN DELETE FROM assessment; END",
                )
            ),
            "damaged",
        ),
    ],
)
def test_a_wrong_file_leaves_the_data_as_they_were(tmp_path: Path, packed: bytes, code: str) -> None:
    device = browser.Device(str(tmp_path / "one"))
    case = employee(device)
    with pytest.raises(browser.BackupRefused, match=code):
        device.restore(packed)
    assert balance(device, case) == "548.00"


def test_nothing_asks_another_server(tmp_path: Path) -> None:
    device = browser.Device(str(tmp_path / "one"))
    assert ask(device, "GET", "/commute/status") == {"distance": False}
    assert ask(device, "GET", "/updates")["server"] is False


def test_a_picture_waits_for_what_the_page_loads(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    device = browser.Device(str(tmp_path / "one"))
    monkeypatch.setitem(sys.modules, "PIL", None)
    status, _, body = asyncio.run(
        device.request("POST", "/documents/wage-certificate?year=2026", "image/png", b"\x89PNG\r\n\x1a\n")
    )
    assert (status, json.loads(body)) == (422, {"detail": "no_photos"})


def test_a_picture_is_prepared_for_the_reader_of_the_page() -> None:
    photo = io.BytesIO()
    Image.new("RGB", (400, 300), "white").save(photo, "JPEG")
    head, _, pixels = browser.open_document("image", photo.getvalue()).partition(b"\n")
    assert json.loads(head) == {"code": None, "words": [], "pictures": [[2800, 2100], [2400, 1800]]}
    assert len(pixels) == 2800 * 2100 + 2400 * 1800


def test_a_calendar_is_read_without_a_process(tmp_path: Path) -> None:
    device = browser.Device(str(tmp_path / "one"))
    file = Path(__file__).with_name("calendar-2025.ics").read_bytes()
    body = {"year": 2025, "state": "BW", "file": b64encode(file).decode()}
    assert ask(device, "POST", "/documents/calendar", body)["unread"] is not None


def test_the_disclaimer_is_confirmed_once_per_device(tmp_path: Path) -> None:
    device = browser.Device(str(tmp_path / "one"))
    employee(device)
    device.state()
    version = ask(device, "GET", "/disclaimer")["version"]
    assert ask(device, "POST", "/disclaimer", {"version": version})["confirmed"] is True
    state = device.state()
    assert state is not None  # has to be kept

    again = browser.Device(str(tmp_path / "two"))
    again.open(*state)
    assert ask(again, "GET", "/disclaimer")["confirmed"] is True
    again.restore(device.backup())
    assert ask(again, "GET", "/disclaimer")["confirmed"] is True

    other = browser.Device(str(tmp_path / "three"))
    other.restore(device.backup())
    assert ask(other, "GET", "/disclaimer")["confirmed"] is False


def test_a_bank_pdf_is_opened_apart_from_the_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    device = browser.Device(str(tmp_path / "one"))
    case = employee(device, 2025)
    file = sample.bank_certificate(sample.SAMPLE, 2025, "table")
    opened = browser.open_document("long_pdf", file)

    def never(name: str) -> None:
        raise AssertionError(name)

    # With the data at hand the file itself is not touched any more.
    monkeypatch.setattr(browser, "import_module", never)
    status, _, body = asyncio.run(
        device.request(
            "POST", f"/assessments/{case}/bank-certificates/read?person=a", "application/pdf", file, opened
        )
    )
    assert (status, json.loads(body)["year"]) == (200, 2025)
