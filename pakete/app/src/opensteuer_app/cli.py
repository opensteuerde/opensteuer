"""Command line: `opensteuer-app serve` starts the program, by default for this computer only.

On any other address the program asks for a password (access.py). `opensteuer-app mcp` is started by the
person's own AI assistant and talks to it on stdin and stdout.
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
    database = os.environ.get("OPENSTEUER_DATABASE", "sqlite:///opensteuer.db")
    serve.add_argument("--database", default=database)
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
    assistant = commands.add_parser("mcp", help="Let your own AI assistant work on the cases (MCP on stdio)")
    assistant.add_argument("--database", default=database, help="The same as for serve")
    assistant.add_argument("--read-only", action="store_true", help="Offer nothing that changes a case")
    assistant.add_argument(
        "--sensitive",
        action="store_true",
        help="Also show and accept answers about religion, health, disability, trade union and party",
    )
    public = commands.add_parser(
        "mcp-public", help="Tax knowledge for any AI assistant (MCP over HTTP), no cases"
    )
    public.add_argument("--host", default="127.0.0.1")
    public.add_argument("--port", type=int, default=8100)
    public.add_argument(
        "--allowed-host", action="append", default=["127.0.0.1", "localhost"], help="Name it is reached under"
    )
    public.add_argument(
        "--allowed-origin", action="append", default=[], help="Page whose scripts may call it (repeatable)"
    )
    public.add_argument("--each-per-minute", type=int, default=120, help="Requests of one address")
    public.add_argument("--all-per-minute", type=int, default=1200, help="Requests of all together")
    args = parser.parse_args(argv)
    if args.command == "mcp-public":
        from opensteuer_app import mcp_public

        mcp_public.serve(
            args.host,
            args.port,
            args.allowed_host,
            args.allowed_origin,
            each=args.each_per_minute,
            everybody=args.all_per_minute,
        )
        return
    if args.command == "mcp":
        # Only here: neither the browser edition nor the web server needs the package.
        from opensteuer_app import mcp_server

        mcp_server.serve(args.database, read_only=args.read_only, sensitive=args.sensitive)
        return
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
