"""One password for a program that others in the network could reach (docs/app/e5c-home-install.md).

On the own computer (loopback address) nothing is asked. As soon as the server listens on another address,
every part of the API needs a login; whoever opens the page first chooses the password. There are no
accounts: the password guards the door, the people inside are managed in the app.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import threading
import time
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, StringConstraints
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

__all__ = ["COOKIE", "MIN_LENGTH", "Door", "Guard", "create_router", "is_home_name"]

COOKIE = "opensteuer_session"
_SESSION_SECONDS = 30 * 24 * 3600
MIN_LENGTH = 10
_FREE_TRIES = 5
_MAX_PAUSE = 300
_N, _R, _P = 2**15, 8, 1
# Names that only the network at home can give out; nobody can register them for a page of their own.
_HOME_NAMES = (".local", ".lan", ".home", ".internal", ".home.arpa", ".fritz.box", ".localhost")


def is_home_name(host: str | None, allowed: Sequence[str] = ()) -> bool:
    """Whether a page reached under this name can only be this server.

    A foreign page could point its own name to this computer (DNS rebinding) and choose the password before
    its owner does.
    """
    name = (host or "").lower().rstrip(".")
    if not name:
        return False
    try:
        ipaddress.ip_address(name.strip("[]"))
    except ValueError:
        return "." not in name or name.endswith(_HOME_NAMES) or name in allowed
    return True


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, maxmem=2**26, dklen=32)


class Door:
    """The password file and the sessions that depend on it; a new password ends every session."""

    def __init__(self, file: Path) -> None:
        self.file = file
        self._lock = threading.Lock()
        self._failures = 0
        self._closed_until: float = 0

    def _stored(self) -> dict[str, bytes] | None:
        try:
            raw = json.loads(self.file.read_text(encoding="utf-8"), parse_float=Decimal)
        except FileNotFoundError:
            return None
        # A damaged file must not open the door for a new password.
        return {name: base64.b64decode(raw[name]) for name in ("salt", "hash", "secret")}

    def replace_password(self, password: str) -> None:
        """For the owner at the computer itself, who needs no old password."""
        with self._lock:
            self._write(password, replace=True)

    def has_password(self) -> bool:
        return self._stored() is not None

    def set_password(self, password: str) -> bool:
        """Stores the first password; False if there is one already."""
        with self._lock:
            return self._write(password, replace=False)

    def _write(self, password: str, *, replace: bool) -> bool:
        salt = secrets.token_bytes(16)
        parts = {"salt": salt, "hash": _hash(password, salt), "secret": secrets.token_bytes(32)}
        text = json.dumps({name: base64.b64encode(value).decode() for name, value in parts.items()})
        self.file.parent.mkdir(parents=True, exist_ok=True)
        part = self.file.with_suffix(".part")
        part.unlink(missing_ok=True)
        with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
            file.write(text)
        try:
            if replace:
                part.replace(self.file)
            else:
                # Fails if somebody was faster; a plain rename would overwrite their password.
                os.link(part, self.file)
        except FileExistsError:
            return False
        finally:
            part.unlink(missing_ok=True)
        return True

    def pause(self) -> int:
        """Seconds until the next try, 0 while the door can be tried."""
        left = self._closed_until - time.monotonic()
        return int(left) + 1 if left > 0 else 0

    def check(self, password: str) -> bool:
        """Compares a password; after five wrong ones the pause between two tries doubles."""
        with self._lock:
            if self.pause():
                return False
            stored = self._stored()
            right = stored is not None and hmac.compare_digest(
                _hash(password, stored["salt"]), stored["hash"]
            )
            self._failures = 0 if right else self._failures + 1
            if self._failures >= _FREE_TRIES:
                wait = min(_MAX_PAUSE, 5 * 2 ** (self._failures - _FREE_TRIES))
                self._closed_until = time.monotonic() + wait
            return right

    def change(self, old: str, new: str) -> bool:
        if not self.check(old):
            return False
        with self._lock:
            return self._write(new, replace=True)

    def session(self) -> str:
        until = str(int(time.time()) + _SESSION_SECONDS)
        return f"{until}.{self._sign(until)}"

    def _sign(self, until: str) -> str:
        stored = self._stored()
        if stored is None:
            raise RuntimeError("No password is set")
        return hmac.new(stored["secret"], until.encode(), "sha256").hexdigest()

    def knows(self, session: str | None) -> bool:
        until, _, mark = (session or "").partition(".")
        if not until.isascii() or not until.isdigit() or not mark.isascii() or not self.has_password():
            return False
        return hmac.compare_digest(mark, self._sign(until)) and int(until) > time.time()


class Guard:
    """Middleware: without a session only the login itself is reachable."""

    def __init__(self, app: ASGIApp, door: Door) -> None:
        self.app = app
        self.door = door

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            request = Request(scope)
            path = scope["path"].removeprefix(scope.get("root_path", ""))
            free = path in {"/access", "/access/setup", "/access/login"}
            if not free and not self.door.knows(request.cookies.get(COOKIE)):
                refusal = JSONResponse({"detail": "login_required"}, status_code=401)
                return await refusal(scope, receive, send)
        await self.app(scope, receive, send)


Password = Annotated[str, StringConstraints(max_length=200)]
NewPassword = Annotated[str, StringConstraints(min_length=MIN_LENGTH, max_length=200)]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Setup(_Body):
    password: NewPassword


class _Login(_Body):
    password: Password


class _Change(_Body):
    old: Password
    new: NewPassword


def create_router(door: Door | None, allowed_hosts: Sequence[str] = ()) -> APIRouter:
    router = APIRouter()

    @router.get("/access")
    def state(request: Request) -> dict[str, Any]:
        """`open`: no password in use, `setup`: none chosen yet, `login`: asked for, `in`: logged in."""
        if door is None:
            return {"state": "open"}
        if not door.has_password():
            return {"state": "setup"}
        return {"state": "in" if door.knows(request.cookies.get(COOKIE)) else "login"}

    if door is None:
        return router

    def welcome(request: Request, status: int = 200) -> Response:
        response = JSONResponse({"state": "in"}, status_code=status)
        response.set_cookie(
            COOKIE,
            door.session(),
            max_age=_SESSION_SECONDS,
            httponly=True,
            samesite="strict",
            secure=request.url.scheme == "https",
        )
        return response

    def refuse() -> Response:
        if seconds := door.pause():
            return JSONResponse(
                {"detail": "too_many_tries"}, status_code=429, headers={"Retry-After": str(seconds)}
            )
        return JSONResponse({"detail": "wrong_password"}, status_code=403)

    @router.post("/access/setup")
    def setup(body: _Setup, request: Request) -> Response:
        if not is_home_name(request.url.hostname, allowed_hosts):
            return JSONResponse({"detail": "foreign_name"}, status_code=403)
        if not door.set_password(body.password):
            return JSONResponse({"detail": "already_set"}, status_code=409)
        return welcome(request, 201)

    @router.post("/access/login")
    def login(body: _Login, request: Request) -> Response:
        return welcome(request) if door.check(body.password) else refuse()

    @router.post("/access/password")
    def change(body: _Change, request: Request) -> Response:
        return welcome(request) if door.change(body.old, body.new) else refuse()

    @router.post("/access/logout")
    def logout() -> Response:
        response = JSONResponse({"state": "login"})
        response.delete_cookie(COOKIE)
        return response

    return router
