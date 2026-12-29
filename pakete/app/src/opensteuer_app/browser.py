"""The program inside a browser: the same API without a server (docs/app/e5e-browser-edition.md).

Pyodide runs this module in a web worker. There are no threads, processes or sockets, so the routes run in
line, a document is read in this process (the page gives each document a worker of its own and ends it
afterwards) and everything that asks another server stays switched off. The exceptions are the language model
and the speech service somebody sets up for the assistant: Python builds the request and reads the answer
(assist/network.py), the page sends it (`Sender`).

`Device` holds the data. The page keeps `state()` after every change and gives it back at the next start. A
backup is the same content as one zip file; the page adds the password.
"""

from __future__ import annotations

import io
import logging
import os
import re
import shutil
import sqlite3
import sys
import zipfile
import zlib
from collections.abc import AsyncIterator, Callable
from contextlib import closing
from contextvars import ContextVar, copy_context
from importlib import import_module
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from typing import Any, Protocol
from urllib.parse import unquote

import anyio.to_thread

from opensteuer_app import documents, service
from opensteuer_app.api import create_app
from opensteuer_app.assist import device, network, providers
from opensteuer_app.assist.settings import Store
from opensteuer_app.database import Base

__all__ = ["BackupRefused", "Device", "Sender", "open_document", "prepare"]

_log = logging.getLogger(__name__)

_DATABASE = "opensteuer.db"
_RULES = "rules"
# Belong to this device and never to a backup: what disclaimer.py writes, and the model with its key.
_ASSISTANT = "opensteuer.assistant.json"
_DEVICE_ONLY = ("opensteuer.disclaimer.json", _ASSISTANT)
_MAX_UNPACKED = 200_000_000
_MAX_FILES = 5_000
# What updates.Store writes below its folder.
_RULE_FILE = re.compile(r"rules/(?:[A-Za-z0-9][A-Za-z0-9_.-]*/)*[A-Za-z0-9][A-Za-z0-9_.-]*\.(?:yaml|json|md)")
_SQLITE_HEAD = b"SQLite format 3\x00"


def _without_log(database: bytes) -> bytes:
    """The two bytes that say "write-ahead log" set back: a copy in memory has no log and would not open."""
    return database[:18] + b"\x01\x01" + database[20:]


class BackupRefused(Exception):
    """The file is no backup, or damaged; the text is a stable code."""


async def _in_line(function: Callable[..., Any], *args: Any, **_: Any) -> Any:
    return copy_context().run(function, *args)


# What the worker of the page found in the document that comes with the current request.
_opened: ContextVar[bytes | None] = ContextVar("opened", default=None)


def open_document(kind: str, data: bytes) -> bytes:
    """Opens an untrusted document. The page does this in a worker without data, then asks with the output."""
    return _run_worker(kind, data)


def _run_worker(kind: str, data: bytes, module: str = "document_worker") -> bytes:
    """`documents.run_worker` without a process: the same program with its input and output in memory."""
    opened = _opened.get()
    if module == "document_worker" and opened is not None:
        return opened
    output = io.BytesIO()
    before = sys.argv, sys.stdin, sys.stdout
    sys.argv = [module, kind]
    sys.stdin = SimpleNamespace(buffer=io.BytesIO(data))  # type: ignore[assignment]
    sys.stdout = io.TextIOWrapper(output, encoding="utf-8", write_through=True)
    try:
        import_module(f"opensteuer_app.{module}").main()
        sys.stdout.flush()
        return output.getvalue()
    except ImportError:
        # Pillow is loaded only when the page can read the text in a picture (web/src/browser/pictures.ts).
        raise service.Problem(422, "no_photos") from None
    except Exception:
        return b""
    finally:
        # Detached, so that closing the wrapper does not close the bytes that were just returned.
        sys.stdout.detach()
        sys.argv, sys.stdin, sys.stdout = before


class Sender(Protocol):
    """The page, for one request to the program. A text says why there is no answer."""

    async def open(self, call: network.Call) -> int | str: ...

    async def next(self) -> bytes | str | None: ...

    def close(self) -> None: ...


class _Cancelled(Exception):
    """The person does not want the answer any more."""


# Who sends the calls of the current request.
_sender: ContextVar[Sender | None] = ContextVar("sender", default=None)


async def _stream[T](steps: network.Steps[T, Any]) -> AsyncIterator[T]:
    """`network.stream` with the page as the sender."""
    sender, open_call = _sender.get(), None
    try:
        for step in steps:
            if not isinstance(step, network.Call):
                yield step
                continue
            if sender is None:
                step.failure = "unreachable"
                continue
            found = await (sender.next() if step is open_call else sender.open(step))
            open_call = step
            if found == "cancelled":
                raise _Cancelled
            if isinstance(found, str):
                step.failure = found  # type: ignore[assignment]
            elif isinstance(found, int):
                step.status = found
            else:
                step.piece, step.ended = found or b"", found is None
    finally:
        if sender is not None:
            sender.close()


async def _result[R](steps: network.Steps[Any, R]) -> R:
    returned: list[R] = []

    def whole() -> network.Steps[Any, None]:
        returned.append((yield from steps))

    async for _ in _stream(whole()):
        pass
    return returned[0]


def prepare() -> None:
    """Replaces what a browser does not have. Once, before the first `Device`."""
    anyio.to_thread.run_sync = _in_line  # type: ignore[assignment]
    documents.run_worker = _run_worker
    for name in ("calendar_worker", "crypto_worker", "document_worker"):
        import_module(f"opensteuer_app.{name}")._limit_resources = lambda: None
    network.result = _result
    network.stream = _stream
    providers.FROM_BROWSER = True
    # The app for phones and the Mac is this edition in a shell that may have a model of its own.
    device.FROM_SHELL = True
    # The browser may first ask the person whether the page may reach a server at home.
    providers.LIST_TIMEOUT_SECONDS = 60
    # No address leaves the device: an empty value switches a service off.
    os.environ.update(OPENSTEUER_GEOCODER_URL="", OPENSTEUER_ROUTER_URL="", OPENSTEUER_RULES_URL="")


def _pack(files: dict[str, bytes]) -> bytes:
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return packed.getvalue()


def _unpack(packed: bytes) -> dict[str, bytes]:
    try:
        with zipfile.ZipFile(io.BytesIO(packed)) as archive:
            infos = archive.infolist()
            names = [info.filename for info in infos]
            if (
                len(infos) > _MAX_FILES
                or len(set(names)) != len(names)
                or sum(info.file_size for info in infos) > _MAX_UNPACKED
                or any(
                    name not in (_DATABASE, *_DEVICE_ONLY) and not _RULE_FILE.fullmatch(name)
                    for name in names
                )
            ):
                raise BackupRefused("damaged")
            return {name: archive.read(name) for name in names}
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError):
        raise BackupRefused("damaged") from None


def _check_database(content: bytes) -> None:
    """Only our own tables: a trigger or a view of a foreign file would run with the next answer."""
    if not content.startswith(_SQLITE_HEAD):
        raise BackupRefused("damaged")
    known = {("table", name) for name in Base.metadata.tables}
    known |= {
        ("index", str(index.name)) for table in Base.metadata.tables.values() for index in table.indexes
    }
    with closing(sqlite3.connect(":memory:")) as connection:
        try:
            connection.deserialize(_without_log(content))
            connection.execute("PRAGMA trusted_schema=OFF")
            found = set(connection.execute("SELECT type, name FROM sqlite_master"))
            foreign = {(kind, name) for kind, name in found if not name.startswith("sqlite_")} - known
            whole = connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            linked = connection.execute("PRAGMA foreign_key_check").fetchall() == []
        except sqlite3.DatabaseError:
            raise BackupRefused("damaged") from None
    if foreign:
        # A table this program does not know comes from a newer one.
        raise BackupRefused("newer" if all(kind in ("table", "index") for kind, _ in foreign) else "damaged")
    if ("table", "assessment") not in found or not whole or not linked:
        raise BackupRefused("damaged")


class Device:
    """The app on a folder in memory. `open` replaces all data, `state` is what has to be kept."""

    def __init__(self, folder: str) -> None:
        self._base = Path(folder)
        self._count = 0
        self._running = 0
        self._app: Any = None
        self._kept: tuple[bytes, dict[str, bytes], tuple[str, ...]] | None = None
        # Whether the last `state` differs in what a backup holds, or only in what belongs to this device.
        self.backup_differs = False
        self.open(None, None)

    @property
    def _folder(self) -> Path:
        return self._base.joinpath(str(self._count))

    def open(self, database: bytes | None, others: bytes | None) -> None:
        """Replaces the data. Building the app takes most of the time, so the same one goes on where it can.

        It cannot while an answer is still being written, which goes on with the data it was asked about. And
        it does not after rules were kept here: what was read from them is known by the name of the folder.
        """
        old, same = self._folder, self._app is not None and not self._running and not self._rule_names()
        if same:
            self.rest()
            if old.exists():  # not at a start from the picture of the memory, which has no files
                shutil.rmtree(old)
        else:
            self._count += 1
        self._folder.mkdir(parents=True)
        if database is not None:
            self._folder.joinpath(_DATABASE).write_bytes(database)
        for name, content in (_unpack(others) if others else {}).items():
            target = self._folder.joinpath(*PurePosixPath(name).parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        if same:
            self._app.state.reopen()
        else:
            self._app = create_app(f"sqlite:///{self._folder.joinpath(_DATABASE)}")
        if not same and not self._running:
            shutil.rmtree(old, ignore_errors=True)
        self._kept = (self._database(), self._device_files(), self._rule_names())

    def rest(self) -> None:
        """Nothing of the database stays open; the next request or `open` opens it again."""
        self._app.state.engine.dispose()

    def _database(self) -> bytes:
        with closing(sqlite3.connect(self._folder.joinpath(_DATABASE))) as connection:
            return _without_log(connection.serialize())

    def _rule_names(self) -> tuple[str, ...]:
        """Versions kept for filed returns; a version never changes once it is there."""
        folder = self._folder.joinpath(_RULES)
        return tuple(sorted(path.name for path in folder.iterdir())) if folder.is_dir() else ()

    def _device_files(self) -> dict[str, bytes]:
        paths = {name: self._folder.joinpath(name) for name in _DEVICE_ONLY}
        return {name: path.read_bytes() for name, path in paths.items() if path.is_file()}

    def _rule_files(self) -> dict[str, bytes]:
        paths = sorted(self._folder.joinpath(_RULES).rglob("*"))
        files = {path.relative_to(self._folder).as_posix(): path for path in paths if path.is_file()}
        return {name: path.read_bytes() for name, path in files.items() if _RULE_FILE.fullmatch(name)}

    def state(self) -> tuple[bytes, bytes | None] | None:
        """Database and the packed other files if something changed since the last call, else None."""
        now = (self._database(), self._device_files(), self._rule_names())
        if now == self._kept:
            return None
        self.backup_differs = self._kept is None or (now[0], now[2]) != (self._kept[0], self._kept[2])
        self._kept = now
        others = {**now[1], **self._rule_files()}
        return now[0], _pack(others) if others else None

    def backup(self) -> bytes:
        return _pack({_DATABASE: self._database(), **self._rule_files()})

    def restore(self, packed: bytes) -> None:
        """Replaces everything by the backup; a refused one leaves the data as they were."""
        files = _unpack(packed)
        database = files.pop(_DATABASE, None)
        if database is None:
            raise BackupRefused("damaged")
        _check_database(database)
        others = {n: content for n, content in files.items() if n not in _DEVICE_ONLY} | self._device_files()
        self.open(database, _pack(others) if others else None)
        # The yes to sending answers to a model or a speech service was given for the data before.
        store = Store(self._folder.joinpath(_ASSISTANT))
        if (chosen := store.read()).case_data or chosen.speech:
            speech = {name: one.model_copy(update={"recipient": ""}) for name, one in chosen.speech.items()}
            store.write(chosen.model_copy(update={"case_data": False, "sensitive": False, "speech": speech}))
        self._kept = None

    async def request(
        self,
        method: str,
        target: str,
        content_type: str,
        body: bytes,
        opened: bytes | None = None,
        sender: Sender | None = None,
        on_piece: Callable[[int, list[tuple[str, str]], bytes], None] | None = None,
    ) -> tuple[int, list[tuple[str, str]], bytes]:
        """One HTTP request to the API, `target` with its query. `on_piece` gets the body as it is written."""
        path, _, query = target.partition("?")
        headers = [(b"host", b"localhost"), (b"content-length", str(len(body)).encode())]
        if content_type:
            headers.append((b"content-type", content_type.encode("latin-1")))
        scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.4"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": unquote(path),
            "raw_path": path.encode(),
            "query_string": query.encode(),
            "root_path": "",
            "headers": headers,
            "client": None,
            "server": ("localhost", 80),
        }
        status = 500
        answered: list[tuple[str, str]] = []
        content = bytearray()

        async def receive() -> dict[str, Any]:
            return {"type": "http.request", "body": body, "more_body": False}

        async def send(message: dict[str, Any]) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                answered.extend(
                    (name.decode("latin-1"), value.decode("latin-1")) for name, value in message["headers"]
                )
            elif on_piece is not None:
                on_piece(status, answered, message.get("body", b""))
            else:
                content.extend(message.get("body", b""))

        tokens = _opened.set(opened), _sender.set(sender)
        self._running += 1
        try:
            await self._app(scope, receive, send)
        except _Cancelled:
            pass
        except Exception as error:
            # Starlette answers 500 and raises again for its server. Messages can hold answers: type only.
            _log.error("%s %s failed (%s)", method, path, type(error).__name__)
        finally:
            _opened.reset(tokens[0])
            _sender.reset(tokens[1])
            self._running -= 1
            if not self._running:
                for folder in self._base.iterdir():
                    if folder != self._folder:
                        shutil.rmtree(folder, ignore_errors=True)
        return status, answered, bytes(content)
