"""New rules, questions and texts without a new program version (docs/app/e5b-rule-updates.md).

A package is a zip file with `manifest.json`, its signature and the files below `regeln/` and `catalogue/`. It
is loaded on request only, from a server of static files or from a file; the request says nothing about the
person. Before a package counts it must carry a valid signature, contain exactly the listed files, load
completely and reproduce its own invented example cases to the cent.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import re
import shutil
import tempfile
import threading
import zipfile
from base64 import b64decode
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal

import httpx
from fastapi import APIRouter, Body, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from steuerkern import calculate
from steuerkern.geld import Euro
from steuerkern.model import Assessment
from steuerkern.parameters import load_parameters
from steuerkern.regeln import CHECKED_MARKER, lade_regeljahr

from opensteuer_app import service
from opensteuer_app.advice import load_advice
from opensteuer_app.assist.knowledge import index_of
from opensteuer_app.bank_certificate import load_bank_lines
from opensteuer_app.catalogue import available_years, load_catalogue
from opensteuer_app.database import AssessmentRow
from opensteuer_app.explanations import explanations_of
from opensteuer_app.forms import load_forms
from opensteuer_app.refusals import load_refusal_texts
from opensteuer_app.rule_data import LEVEL, DataSet, activate, active, bundled, current, using
from opensteuer_app.wage_certificate import load_lines

if TYPE_CHECKING:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

__all__ = ["RELEASE_KEYS", "Store", "UpdateProblem", "create_router", "version_key"]

_log = logging.getLogger(__name__)

# Public keys (Ed25519, base64) whose packages this program accepts; the private key is never in a repository.
RELEASE_KEYS: tuple[str, ...] = ("mNXmjCMjRA38Y0ynBh7aHi4DIAXI2dUyaYE6g4XDHVM=",)
_MAX_PACKAGE = 20_000_000
_MAX_UNPACKED = 100_000_000
_MAX_INDEX = 200_000
_FILE_NAME = re.compile(
    r"(?:regeln|catalogue)(?:/[A-Za-z0-9][A-Za-z0-9_-]*)*/[A-Za-z0-9][A-Za-z0-9_.-]*\.(?:yaml|json|md)"
)
_VERSION = r"\d{4}\.\d{2}\.\d{2}(?:\.\d{1,3})?"
_SECONDS = 30


class UpdateProblem(Exception):
    """`code` is what the web app explains; the English detail goes to the log only."""

    def __init__(self, code: str, detail: str, status: int = 422) -> None:
        super().__init__(detail)
        self.code = code
        self.status = status


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Note(_Model):
    """One change in plain German, bound to a tax year where it has one."""

    year: int | None = None
    text: str = Field(min_length=1, max_length=160)


class Check(_Model):
    name: str
    assessment: dict[str, Any]
    values: dict[str, str]


class Manifest(_Model):
    format: Literal[1]
    version: str = Field(pattern=f"^{_VERSION}$")
    level: int
    created: date
    years: tuple[int, ...]
    notes: tuple[Note, ...]
    checks: tuple[Check, ...]
    files: dict[str, str]


# Read directly from the bytes as a real integer: a number like 1e999999999 would fill the memory otherwise.
Level = Annotated[int, Field(strict=True, ge=0, le=1_000_000)]


class _Lenient(BaseModel):
    # Later fields are no reason to refuse a file.
    model_config = ConfigDict(frozen=True, extra="ignore")


class _Head(_Lenient):
    """What says whether this program can read the rest of a manifest."""

    format: Level
    level: Level


class _Offer(_Lenient):
    version: str = Field(pattern=f"^{_VERSION}$")
    level: Level
    file: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]*\.zip$")


class _Index(_Lenient):
    packages: tuple[_Offer, ...] = Field(max_length=1000)


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def trusted_keys() -> list[Ed25519PublicKey]:
    """The keys of the program and those that the operator added for packages of their own."""
    # Imported here: the edition for the browser takes no packages and goes without the library (browser.py).
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    own = [part for part in os.environ.get("OPENSTEUER_RULES_KEYS", "").split(",") if part.strip()]
    return [Ed25519PublicKey.from_public_bytes(b64decode(key.strip())) for key in (*RELEASE_KEYS, *own)]


# -- reading a package -----------------------------------------------------------------------------


def _signed(manifest: bytes, signature: bytes) -> bool:
    from cryptography.exceptions import InvalidSignature

    for key in trusted_keys():
        try:
            key.verify(signature, manifest)
        except InvalidSignature:
            continue
        return True
    return False


def read_package(data: bytes) -> tuple[Manifest, dict[str, bytes]]:
    """Manifest and files of a package. Nothing is looked at closely before the signature is right."""
    if len(data) > _MAX_PACKAGE:
        raise UpdateProblem("not_a_package", "The package is larger than allowed")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = {info.filename: info for info in archive.infolist()}
            if sum(info.file_size for info in infos.values()) > _MAX_UNPACKED:
                raise UpdateProblem("not_a_package", "The unpacked package is larger than allowed")
            raw = archive.read("manifest.json")
            if not _signed(raw, archive.read("manifest.sig")):
                raise UpdateProblem("not_genuine", "No trusted key fits the signature")
            files = {
                name: archive.read(name) for name in infos if name not in {"manifest.json", "manifest.sig"}
            }
    except (zipfile.BadZipFile, KeyError, NotImplementedError, RuntimeError, EOFError) as error:
        raise UpdateProblem("not_a_package", f"Unreadable package: {type(error).__name__}") from None
    try:
        # Only the level is read first: a later format may look different.
        head = _Head.model_validate_json(raw)
        if head.format != 1 or head.level > LEVEL:
            raise UpdateProblem("program_too_old", f"Level {head.level}, the program has {LEVEL}")
        if head.level < LEVEL:
            raise UpdateProblem("not_newer", f"Level {head.level}, the program has {LEVEL}")
        manifest = Manifest.model_validate_json(raw)
    except ValueError as error:
        raise UpdateProblem("damaged", f"Invalid manifest: {type(error).__name__}") from None
    if set(files) != set(manifest.files):
        raise UpdateProblem("damaged", "The files differ from those in the manifest")
    for name, content in files.items():
        if not _FILE_NAME.fullmatch(name):
            raise UpdateProblem("damaged", f"File name not allowed: {name!r}")
        if hashlib.sha256(content).hexdigest() != manifest.files[name]:
            raise UpdateProblem("damaged", f"{name} was changed")
    return manifest, files


def example_values(data: DataSet, check: dict[str, Any]) -> dict[str, str]:
    """All results of one invented case with this data set, as text."""
    with using(data):
        outcome = calculate(Assessment.model_validate(check), trace=False)
    values = {name: str(value.betrag) for name, value in outcome.values.items() if isinstance(value, Euro)}
    total = _total(outcome.values)
    return values | ({"balance": total} if total is not None else {})


def _total(values: Mapping[str, Any]) -> str | None:
    """Payment (positive) or refund (negative) of a result, None as long as there is none."""
    balance = values.get("balance")
    return None if balance is None else str(balance.total.betrag)


def load_all(data: DataSet) -> tuple[int, ...]:
    """Loads every year completely, so that nothing breaks later in the middle of a case."""
    with using(data):
        years = available_years()
        for year in years:
            load_catalogue(year)
            load_forms(year)
            load_advice(year)
            load_lines(year)
            load_bank_lines(year)
            explanations_of(year)
            load_parameters(year)
            lade_regeljahr(year)
        load_refusal_texts()
        for year in years[-1:]:  # slow, and the years share its texts
            index_of(year)
    return years


def check_data(data: DataSet, manifest: Manifest) -> None:
    try:
        years = load_all(data)
        if years != manifest.years:
            raise ValueError(f"The package holds {years}, its manifest says {manifest.years}")
        if not manifest.checks:
            raise ValueError("The package holds no example")
        for check in manifest.checks:
            found = example_values(data, check.assessment)
            wrong = {name for name, value in check.values.items() if found.get(name) != value}
            if wrong or not check.values:
                raise ValueError(f"Example {check.name} differs in {sorted(wrong)}")
    except Exception as error:  # whatever is wrong with foreign files: they do not count
        _log.exception("Rule package %s does not work", manifest.version)
        raise UpdateProblem("damaged", f"The package does not work: {error}") from None


# -- installed packages ----------------------------------------------------------------------------


class Store:
    """Packages below one folder and the note which one counts. The folder lies beside the database."""

    def __init__(self, folder: Path | None) -> None:
        self.folder = folder
        self.lock = threading.Lock()

    def _state(self) -> dict[str, Any]:
        if self.folder is None:
            return {}
        try:
            state = json.loads(
                self.folder.joinpath("state.json").read_text(encoding="utf-8"), parse_float=Decimal
            )
        except (OSError, ValueError):
            return {}
        return state if isinstance(state, dict) else {}

    def _write_state(self, **changes: Any) -> None:
        folder = self._need_folder()
        folder.mkdir(parents=True, exist_ok=True)
        part = folder.joinpath("state.json.part")
        part.write_text(json.dumps(self._state() | changes), encoding="utf-8")
        part.replace(folder.joinpath("state.json"))

    def _need_folder(self) -> Path:
        if self.folder is None:
            raise UpdateProblem(
                "no_folder", "The database is no file and OPENSTEUER_RULES_DIR is not set", 409
            )
        return self.folder

    def manifest(self, version: str) -> Manifest | None:
        if self.folder is None or not re.fullmatch(_VERSION, version):
            return None
        try:
            return Manifest.model_validate_json(self.folder.joinpath(version, "manifest.json").read_bytes())
        except (OSError, ValueError):
            return None

    def data_set(self, version: str | None) -> DataSet | None:
        """An installed package that this program can use, or the data of the program itself."""
        own = bundled()
        if version is None or version == own.version:
            return own
        manifest = self.manifest(version)
        if manifest is None or manifest.level != LEVEL or self.folder is None:
            return None
        root = self.folder.joinpath(version)
        return DataSet(version, root.joinpath("regeln"), root.joinpath("catalogue"))

    def start(self) -> None:
        """At the start of the program: the chosen package, unless the program itself brings later rules."""
        chosen = self._state().get("active")
        data = self.data_set(chosen) if isinstance(chosen, str) else None
        newer = data is not None and version_key(data.version) > version_key(bundled().version)
        activate(data if newer else None)

    def install(self, data: bytes) -> Manifest:
        """Unpacks a package beside the others; it counts only after `switch`."""
        manifest, files = read_package(data)
        if version_key(manifest.version) <= version_key(current().version):
            raise UpdateProblem("not_newer", f"{manifest.version} is not newer than {current().version}")
        folder = self._need_folder()
        folder.mkdir(parents=True, exist_ok=True)
        target = folder.joinpath(manifest.version)
        with tempfile.TemporaryDirectory(dir=folder, prefix=".new-") as temporary:
            root = Path(temporary).joinpath("package")
            for name, content in files.items():
                path = root.joinpath(name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
            root.joinpath("manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")
            check_data(
                DataSet(manifest.version, root.joinpath("regeln"), root.joinpath("catalogue")), manifest
            )
            root.joinpath("regeln", CHECKED_MARKER).touch()
            if target.exists():  # loaded before, but not switched on
                shutil.rmtree(target)
            root.rename(target)
        self._write_state(offered=manifest.version)
        return manifest

    def switch(self, version: str) -> None:
        before = current().version
        data = self.data_set(version)
        if data is None:
            raise UpdateProblem("not_loaded", f"{version} is not installed", 404)
        self._write_state(active=version, previous=before, offered=None, switched_at=_now())
        activate(data)

    def previous(self) -> str | None:
        """The version that counted before, as long as going back changes something."""
        version = self._state().get("previous")
        if not isinstance(version, str) or version == current().version or self.data_set(version) is None:
            return None
        # `start` never takes less than the rules of the program, so going below them would not last.
        return version if version_key(version) >= version_key(bundled().version) else None

    def offered(self) -> Manifest | None:
        version = self._state().get("offered")
        manifest = self.manifest(version) if isinstance(version, str) else None
        fits = manifest is not None and manifest.level == LEVEL
        return manifest if fits and version_key(manifest.version) > version_key(current().version) else None

    def checked_at(self) -> str | None:
        return self._state().get("checked_at")

    def note_check(self) -> None:
        self._write_state(checked_at=_now())

    def keep(self, data: DataSet) -> None:
        """Copies the data a filed return was calculated with, so that a later program still finds them."""
        folder = self._need_folder()
        target = folder.joinpath(data.version)
        if target.exists():
            return
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder, prefix=".keep-") as temporary:
            root = Path(temporary).joinpath("package")
            shutil.copytree(data.rules, root.joinpath("regeln"))
            shutil.copytree(data.catalogue, root.joinpath("catalogue"))
            with using(data):
                years = available_years()
            manifest = Manifest(
                format=1,
                version=data.version,
                level=LEVEL,
                created=datetime.now(UTC).date(),
                years=years,
                notes=(),
                checks=(),
                files={},
            )
            root.joinpath("manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")
            root.rename(target)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


# -- server ----------------------------------------------------------------------------------------


def server_address() -> str | None:
    return os.environ.get("OPENSTEUER_RULES_URL", "").strip().rstrip("/") or None


def _download(client: httpx.Client, address: str, limit: int) -> bytes:
    """A file of the update server. No parameter, no cookie and nothing about the installation is sent."""
    parts: list[bytes] = []
    size = 0
    try:
        with client.stream("GET", address) as response:
            response.raise_for_status()
            for part in response.iter_bytes():
                size += len(part)
                if size > limit:
                    raise UpdateProblem("server_failed", "The answer is larger than allowed", 502)
                parts.append(part)
    except httpx.HTTPError as error:
        raise UpdateProblem("server_failed", f"Update server: {type(error).__name__}", 502) from None
    return b"".join(parts)


def newest_offer(index: bytes) -> tuple[_Offer | None, bool]:
    """The latest package for this program, and whether later ones need a newer program."""
    try:
        offers = _Index.model_validate_json(index).packages
    except ValueError:
        raise UpdateProblem("server_failed", "Unreadable list of packages", 502) from None
    now = version_key(current().version)
    later = [offer for offer in offers if version_key(offer.version) > now]
    fitting = [offer for offer in later if offer.level == LEVEL]
    best = max(fitting, key=lambda offer: version_key(offer.version), default=None)
    return best, any(offer.level > LEVEL for offer in later)


def _client() -> httpx.Client:
    return httpx.Client(timeout=_SECONDS, follow_redirects=False, headers={"User-Agent": "opensteuer"})


# -- API -------------------------------------------------------------------------------------------


class _Switch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str


def _balance(session: Session, row: AssessmentRow, data: DataSet) -> str | None:
    """Result of a stored case with a data set, None where it cannot be calculated."""
    try:
        with using(data):
            return _total(calculate(service.build_assessment(session, row), trace=False).values)
    except Exception as error:  # an unfinished case; the comparison only says that there is no result
        _log.info("No result with rules %s: %s", data.version, type(error).__name__)
        return None


def create_router(store: Store, get_session: Callable[..., Any]) -> APIRouter:
    router = APIRouter()
    Db = Depends(get_session)

    def compare(session: Session, manifest: Manifest) -> list[dict[str, Any]]:
        """Every open return whose result changes with the offered package."""
        new = store.data_set(manifest.version)
        assert new is not None
        changed = []
        rows = session.scalars(select(AssessmentRow).where(AssessmentRow.rules_version.is_(None)))
        for row in rows.all():
            before, after = _balance(session, row, current()), _balance(session, row, new)
            if before != after:
                people = [e.label or "" for e in service.entities_of(session, row.id) if e.kind == "taxpayer"]
                changed.append(
                    {"id": row.id, "year": row.year, "people": people, "before": before, "after": after}
                )
        return changed

    def view(session: Session, *, program_too_old: bool = False) -> dict[str, Any]:
        offered = store.offered()
        installed = store.manifest(current().version)
        with using(current()):
            years = available_years()
        return {
            "version": current().version,
            "years": list(years),
            "notes": [note.model_dump() for note in installed.notes] if installed else [],
            "previous": store.previous(),
            "server": server_address() is not None,
            "checked_at": store.checked_at(),
            "program_too_old": program_too_old,
            "offer": {
                "version": offered.version,
                "notes": [note.model_dump() for note in offered.notes],
                "changed": compare(session, offered),
            }
            if offered
            else None,
        }

    @router.get("/updates")
    def state(session: Session = Db) -> dict[str, Any]:
        return view(session)

    @router.post("/updates/check")
    def check(session: Session = Db) -> dict[str, Any]:
        address = server_address()
        if address is None:
            raise UpdateProblem("no_server", "OPENSTEUER_RULES_URL is not set", 409)
        with store.lock:
            with _client() as client:
                offer, program_too_old = newest_offer(_download(client, f"{address}/index.json", _MAX_INDEX))
                loaded = store.offered()
                if offer and (loaded is None or loaded.version != offer.version):
                    store.install(_download(client, f"{address}/{offer.file}", _MAX_PACKAGE))
            store.note_check()
            return view(session, program_too_old=program_too_old and offer is None)

    @router.post("/updates/file")
    def from_file(
        data: Annotated[bytes, Body(media_type="application/zip")], session: Session = Db
    ) -> dict[str, Any]:
        with store.lock:
            store.install(data)
            return view(session)

    @router.post("/updates/switch")
    def switch(body: _Switch, session: Session = Db) -> dict[str, Any]:
        with store.lock:
            offered = store.offered()
            if body.version not in {offered.version if offered else None, store.previous()}:
                raise UpdateProblem("not_loaded", f"{body.version} is not on offer", 404)
            store.switch(body.version)
            # This request still sees the data set it began with.
            with using(active()):
                return view(session)

    return router


def pin_request(store: Store, factory: Callable[[], Session]) -> Callable[[Request], Any]:
    """Dependency for all routes: one data set per request, for a filed return the one it was filed with."""

    async def pin(request: Request) -> Any:
        data = current()
        number = request.path_params.get("assessment_id", "")
        if str(number).isdigit():
            with factory() as session:
                row = session.get(AssessmentRow, int(number))
                kept = row.rules_version if row is not None else None
            if kept is not None and kept != data.version:
                data = store.data_set(kept) or data
        with using(data):
            yield

    return pin


def freeze(store: Store, row: AssessmentRow) -> None:
    """A filed return keeps the rules it was calculated with; later packages do not change it."""
    data = current()
    store.keep(data)
    row.rules_version = data.version


def unfreeze(row: AssessmentRow) -> None:
    row.rules_version = None


def rules_folder(database_url: str) -> Path | None:
    """`OPENSTEUER_RULES_DIR`, else `rules` beside the SQLite file, else none (no updates possible)."""
    if chosen := os.environ.get("OPENSTEUER_RULES_DIR"):
        return Path(chosen)
    prefix = "sqlite:///"
    if database_url.startswith(prefix) and database_url not in ("sqlite:///", "sqlite:///:memory:"):
        return Path(database_url.removeprefix(prefix)).resolve().parent.joinpath("rules")
    return None
