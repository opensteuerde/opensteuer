"""Rule packages: signature, checks, switching, going back, filed returns (docs/app/e5b-rule-updates.md)."""

from __future__ import annotations

import io
import json
import shutil
import zipfile
from base64 import b64encode
from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path

import httpx
import pytest
from conftest import new_assessment, put_all
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from opensteuer_app import updates
from opensteuer_app.api import create_app
from opensteuer_app.rule_data import BUNDLED_VERSION, LEVEL, DataSet, activate, bundled, current
from opensteuer_app.rule_package import build_package, main, write_package
from opensteuer_app.updates import Manifest, Note, Store

KEY = Ed25519PrivateKey.generate()
NEWER = "2099.01.15"
FACTS = {
    "tp.a.birth_date": "1990-01-01",
    "tp.a.church_member": False,
    "tp.a.health_cost_support": True,
    "src.s1.gross_wage": "51266",
    "src.s1.wage_tax": "7000",
    "src.s1.tax_class": "1",
    "src.s1.commuting_km": "28",
    "src.s1.commuting_days": "180",
}


def _change_rate(root: Path, rate: str) -> None:
    """Another commuting allowance: the smallest change of a value that shows in a result."""
    path = root.joinpath("regeln", "2026", "employment.yaml")
    text = path.read_text(encoding="utf-8")
    assert '"1": "0.38"' in text
    path.write_text(text.replace('"1": "0.38"', f'"1": "{rate}"'), encoding="utf-8")


def _copy(root: Path) -> DataSet:
    """The data of the program with 2026 as the only year, which keeps these tests quick."""
    data = bundled()
    shutil.copytree(data.rules, root.joinpath("regeln"))
    shutil.copytree(data.catalogue, root.joinpath("catalogue"))
    for year in (2023, 2024, 2025):
        for path in root.joinpath("catalogue").rglob(f"{year}.yaml"):
            path.unlink()
    return DataSet(NEWER, root.joinpath("regeln"), root.joinpath("catalogue"))


@pytest.fixture(scope="module")
def package(tmp_path_factory: pytest.TempPathFactory) -> bytes:
    root = tmp_path_factory.mktemp("newer")
    data = _copy(root)
    _change_rate(root, "0.50")
    notes = [Note(year=2026, text="Für den Weg zur Arbeit gibt es mehr Geld.")]
    return build_package(data, NEWER, notes, KEY)[1]


@pytest.fixture(autouse=True)
def _trusted(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("OPENSTEUER_RULES_KEYS", b64encode(KEY.public_key().public_bytes_raw()).decode())
    yield
    activate(None)


def _repacked(
    package: bytes, change: Callable[[dict[str, bytes]], None], *, sign: Ed25519PrivateKey | None = None
) -> bytes:
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    change(files)
    if sign:
        files["manifest.sig"] = sign.sign(files["manifest.json"])
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return out.getvalue()


def _with_manifest(**changes: object) -> Callable[[dict[str, bytes]], None]:
    def change(files: dict[str, bytes]) -> None:
        files["manifest.json"] = json.dumps(json.loads(files["manifest.json"]) | changes).encode()

    return change


def _load(client: TestClient, package: bytes) -> httpx.Response:
    return client.post("/updates/file", content=package, headers={"content-type": "application/zip"})


def _case(client: TestClient) -> int:
    case = new_assessment(client)
    client.post(f"/assessments/{case}/entities", json={"id": "a", "kind": "taxpayer", "label": "Kim"})
    source = {"id": "s1", "kind": "source", "taxpayer_id": "a", "source_kind": "employment"}
    client.post(f"/assessments/{case}/entities", json=source)
    put_all(client, case, FACTS)
    return case


def _balance(client: TestClient, case: int) -> str:
    return client.get(f"/assessments/{case}/result").json()["balance"]["total"]


def test_a_changed_value_reaches_the_program_without_a_new_version(
    client: TestClient, package: bytes, tmp_path: Path
) -> None:
    case = _case(client)
    before = _balance(client, case)
    offer = _load(client, package).json()["offer"]
    assert offer["version"] == NEWER
    assert offer["notes"] == [{"year": 2026, "text": "Für den Weg zur Arbeit gibt es mehr Geld."}]
    (changed,) = offer["changed"]
    assert (changed["id"], changed["people"], changed["before"]) == (case, ["Kim"], before)
    # 180 days x 28 km x 0.12 EUR = 604.80 EUR more to deduct; nothing counts before it is switched on.
    assert float(changed["after"]) < float(before)
    assert _balance(client, case) == before
    assert client.get("/updates").json()["version"] == BUNDLED_VERSION

    state = client.post("/updates/switch", json={"version": NEWER}).json()
    assert (state["version"], state["previous"], state["offer"]) == (NEWER, BUNDLED_VERSION, None)
    assert _balance(client, case) == changed["after"]
    assert client.get("/catalogue").json()["years"] == [2026]

    # The choice outlives the program.
    activate(None)
    with TestClient(create_app(f"sqlite:///{tmp_path / 'test.db'}")) as again:
        assert _balance(again, case) == changed["after"]
        back = again.post("/updates/switch", json={"version": BUNDLED_VERSION}).json()
        assert back["version"] == BUNDLED_VERSION
        assert _balance(again, case) == before


def test_a_sent_return_keeps_its_rules(
    client: TestClient, package: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Later(date):
        @classmethod
        def today(cls) -> date:
            return date(2027, 3, 2)

    monkeypatch.setattr("opensteuer_app.filing.date", Later)
    case = _case(client)
    before = _balance(client, case)
    path = f"/assessments/{case}/submission"
    assert client.put(path, json={"sent_on": "2027-03-01", "route": "online"}).status_code == 200
    assert _load(client, package).json()["offer"]["changed"] == []
    client.post("/updates/switch", json={"version": NEWER})
    assert _balance(client, case) == before
    assert client.post(f"{path}/reopen").status_code == 200
    assert _balance(client, case) != before


def _swap_value(files: dict[str, bytes]) -> None:
    files["regeln/2026/employment.yaml"] = files["regeln/2026/employment.yaml"].replace(b'"0.50"', b'"0.90"')


def _wrong_example(files: dict[str, bytes]) -> None:
    manifest = json.loads(files["manifest.json"])
    manifest["checks"][0]["values"]["balance"] = "1.00"
    files["manifest.json"] = json.dumps(manifest).encode()


def _foreign_path(files: dict[str, bytes]) -> None:
    manifest = json.loads(files["manifest.json"])
    files["regeln/../../evil.yaml"] = b"a: 1"
    manifest["files"]["regeln/../../evil.yaml"] = (
        "0f8b2dd8a7e2e2e4d3c0a5d0a7a6c2f0e6d3e8d1b1d5e8e2c6e2e6a4b1c0d9e8"
    )
    files["manifest.json"] = json.dumps(manifest).encode()


@pytest.mark.parametrize(
    ("change", "key", "code"),
    [
        (_swap_value, None, "damaged"),
        (_with_manifest(version="2099.02.01"), None, "not_genuine"),
        (_with_manifest(), Ed25519PrivateKey.generate(), "not_genuine"),
        (_with_manifest(level=LEVEL + 1), KEY, "program_too_old"),
        (_with_manifest(format=2), KEY, "program_too_old"),
        (_with_manifest(level=LEVEL - 1), KEY, "not_newer"),
        (_with_manifest(version="2020.01.01"), KEY, "not_newer"),
        (_with_manifest(version="../2099"), KEY, "damaged"),
        (_with_manifest(checks=[]), KEY, "damaged"),
        (_with_manifest(years=[2026, 2027]), KEY, "damaged"),
        (_wrong_example, KEY, "damaged"),
        (_foreign_path, KEY, "damaged"),
        (lambda files: files.pop("regeln/2026/loss.yaml"), None, "damaged"),
        (lambda files: files.pop("manifest.sig"), None, "not_a_package"),
    ],
)
def test_a_package_that_is_not_right_changes_nothing(
    client: TestClient,
    package: bytes,
    tmp_path: Path,
    change: Callable[[dict[str, bytes]], None],
    key: Ed25519PrivateKey | None,
    code: str,
) -> None:
    response = _load(client, _repacked(package, change, sign=key))
    assert (response.status_code, response.json()) == (422, {"detail": code})
    assert client.get("/updates").json()["offer"] is None
    folder = tmp_path / "rules"
    assert not folder.exists() or not [path for path in folder.iterdir() if path.is_dir()]


def test_other_files_are_no_package(client: TestClient) -> None:
    assert _load(client, b"not a zip file").json() == {"detail": "not_a_package"}


class _Server:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = self.folder.joinpath(request.url.path.removeprefix("/rules/"))
        return httpx.Response(200, content=path.read_bytes()) if path.is_file() else httpx.Response(404)


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> _Server:
    result = _Server(tmp_path / "server")
    monkeypatch.setenv("OPENSTEUER_RULES_URL", "https://rules.example.org/rules/")
    monkeypatch.setattr(updates, "_client", lambda: httpx.Client(transport=httpx.MockTransport(result)))
    return result


def test_the_server_learns_nothing_and_is_asked_only_on_request(
    client: TestClient, package: bytes, server: _Server
) -> None:
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        manifest = Manifest.model_validate_json(archive.read("manifest.json"))
    write_package(server.folder, manifest, package)
    _case(client)
    client.get("/updates")
    assert server.requests == []
    state = client.post("/updates/check").json()
    assert state["offer"]["version"] == NEWER
    assert state["checked_at"]
    for request in server.requests:
        assert (request.method, request.url.query, request.read()) == ("GET", b"", b"")
        assert "cookie" not in request.headers
    # Loaded already: only the list is asked for again.
    client.post("/updates/check")
    assert [r.url.path.rsplit("/", 1)[1] for r in server.requests] == [
        "index.json",
        f"opensteuer-rules-{NEWER}.zip",
        "index.json",
    ]


@pytest.mark.parametrize(
    ("packages", "too_old"),
    [([], False), ([("2020.01.01", LEVEL)], False), ([("2099.01.01", LEVEL + 1)], True)],
)
def test_nothing_to_load(
    client: TestClient, server: _Server, packages: list[tuple[str, int]], too_old: bool
) -> None:
    server.folder.mkdir()
    entries = [{"version": version, "level": level, "file": "a.zip"} for version, level in packages]
    server.folder.joinpath("index.json").write_text(json.dumps({"packages": entries}), encoding="utf-8")
    state = client.post("/updates/check").json()
    assert (state["offer"], state["program_too_old"]) == (None, too_old)


@pytest.mark.parametrize("level", ["1e999999999", "1.0", "-1", '"1"', "null"])
def test_a_list_with_odd_numbers_is_refused_at_once(client: TestClient, server: _Server, level: str) -> None:
    server.folder.mkdir()
    entry = f'{{"packages": [{{"version": "2099.01.01", "level": {level}, "file": "a.zip"}}]}}'
    server.folder.joinpath("index.json").write_text(entry, encoding="utf-8")
    assert client.post("/updates/check").json() == {"detail": "server_failed"}


def test_trouble_with_the_server(client: TestClient, server: _Server) -> None:
    response = client.post("/updates/check")
    assert (response.status_code, response.json()) == (502, {"detail": "server_failed"})


def test_without_a_server_or_a_folder(client: TestClient) -> None:
    assert client.get("/updates").json()["server"] is False
    assert client.post("/updates/check").json() == {"detail": "no_server"}
    assert client.post("/updates/switch", json={"version": NEWER}).status_code == 404
    with TestClient(create_app("sqlite://")) as memory:
        assert memory.get("/updates").status_code == 200


def test_later_rules_of_the_program_win_over_an_old_package(
    client: TestClient, package: bytes, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _load(client, package)
    client.post("/updates/switch", json={"version": NEWER})
    monkeypatch.setattr("opensteuer_app.rule_data.BUNDLED_VERSION", "2100.01.01")
    Store(tmp_path / "rules").start()
    assert current().version == "2100.01.01"


def test_a_new_key_is_private_and_never_overwritten(tmp_path: Path) -> None:
    path = tmp_path / "key"
    assert main(["key", str(path)]) == 0
    assert path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        main(["key", str(path)])
