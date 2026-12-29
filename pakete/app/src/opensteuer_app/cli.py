"""Command line: `opensteuer-app serve` starts the program, by default for this computer only.

On any other address the program asks for a password (access.py).
"""

from __future__ import annotations

import argparse
import ipaddress
import os
from getpass import getpass
from pathlib import Path

import uvicorn

from opensteuer_app.access import MIN_LENGTH, Door
from opensteuer_app.api import create_app

__all__ = ["main"]


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="opensteuer-app")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="Start the API server")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--database", default=os.environ.get("OPENSTEUER_DATABASE", "sqlite:///opensteuer.db"))
    serve.add_argument(
        "--allowed-host", action="append", default=[], help="Accept this Host header too (repeatable)"
    )
    serve.add_argument(
        "--web", type=Path, help="Directory of the built web app; serves it at / and the API at /api"
    )
    serve.add_argument(
        "--password",
        action="store_true",
        help="Ask for a password on this computer as well, e.g. behind a reverse proxy",
    )
    serve.add_argument(
        "--password-file", type=Path, default=os.environ.get("OPENSTEUER_PASSWORD_FILE", "password.json")
    )
    renew = commands.add_parser("set-password", help="Choose a new password, e.g. a forgotten one")
    renew.add_argument(
        "--password-file", type=Path, default=os.environ.get("OPENSTEUER_PASSWORD_FILE", "password.json")
    )
    args = parser.parse_args(argv)
    if args.command == "set-password":
        password = getpass("New password: ")
        if len(password) < MIN_LENGTH:
            raise SystemExit(f"At least {MIN_LENGTH} characters, nothing was changed.")
        Door(args.password_file).replace_password(password)
        print("The new password counts from now on.")
        return
    file = args.password_file if args.password or not _is_loopback(args.host) else None
    app = create_app(args.database, args.allowed_host, args.web, password_file=file)
    # Only the scheme of a proxy on this computer is believed; it decides whether the cookie needs https.
    uvicorn.run(app, host=args.host, port=args.port)
