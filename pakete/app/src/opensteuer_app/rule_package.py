"""Builds and signs rule packages (docs/app/e5b-rule-updates.md).

`python -m opensteuer_app.rule_package key FILE` writes a new private key and prints its public part,
`… build --version V --notes NOTES --key FILE --out DIR` writes the package and the list of the server.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import sys
import zipfile
from base64 import b64decode, b64encode
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from steuerkern.regeln import CHECKED_MARKER
from steuerkern.yaml_loader import load_file

from opensteuer_app.catalogue import available_years
from opensteuer_app.rule_data import LEVEL, DataSet, bundled, using
from opensteuer_app.updates import Check, Manifest, Note, check_data, example_values, load_all

__all__ = ["build_package", "example_cases", "main", "write_package"]

_SUFFIXES = {".yaml", ".json", ".md"}


def example_cases(years: tuple[int, ...]) -> list[tuple[str, dict[str, Any]]]:
    """Invented people for every year: an employee, a couple with a child, a pensioner."""
    cases = []
    for year in years:
        people: dict[str, dict[str, Any]] = {
            "employee": {
                "filing": "single",
                "taxpayers": [{"id": "a"}],
                "sources": [{"id": "s1", "taxpayer_id": "a", "kind": "employment"}],
                "facts": {
                    "tp.a.birth_date": "1990-01-01",
                    "tp.a.church_member": False,
                    "tp.a.health_cost_support": True,
                    "src.s1.gross_wage": "51266",
                    "src.s1.wage_tax": "7000",
                    "src.s1.tax_class": "1",
                    "src.s1.commuting_km": "28",
                    "src.s1.commuting_days": "180",
                },
            },
            "couple": {
                "filing": "joint",
                "taxpayers": [{"id": "a"}, {"id": "b"}],
                "children": [{"id": "k1"}],
                "child_links": [
                    {"child_id": "k1", "taxpayer_id": "a", "relation": "own"},
                    {"child_id": "k1", "taxpayer_id": "b", "relation": "own"},
                ],
                "sources": [
                    {"id": "s1", "taxpayer_id": "a", "kind": "employment"},
                    {"id": "s2", "taxpayer_id": "b", "kind": "employment"},
                ],
                "facts": {
                    "tp.a.birth_date": "1986-02-01",
                    "tp.b.birth_date": "1987-03-01",
                    "tp.a.church_member": False,
                    "tp.b.church_member": False,
                    "tp.a.health_cost_support": True,
                    "tp.b.health_cost_support": True,
                    "src.s1.gross_wage": "92000",
                    "src.s1.wage_tax": "14000",
                    "src.s1.tax_class": "4",
                    "src.s2.gross_wage": "41000",
                    "src.s2.wage_tax": "5000",
                    "src.s2.tax_class": "4",
                    "child.k1.birth_date": "2018-05-01",
                    "child.k1.child_benefit_months": 12,
                },
            },
            "pensioner": {
                "filing": "single",
                "taxpayers": [{"id": "a"}],
                "sources": [{"id": "s1", "taxpayer_id": "a", "kind": "pension"}],
                "facts": {
                    "tp.a.birth_date": "1955-01-11",
                    "tp.a.church_member": False,
                    "tp.a.health_cost_support": True,
                    "src.s1.pension_kind": "statutory",
                    "src.s1.pension_annual": "24000",
                    "src.s1.pension_start_year": 2020,
                    "src.s1.pension_reference_annual": "20000",
                },
            },
        }
        for name, case in people.items():
            facts = [{"key": key, "value": value, "origin": "user"} for key, value in case["facts"].items()]
            cases.append((f"{name} {year}", {"year": year, **case, "facts": facts}))
    return cases


def build_package(
    data: DataSet, version: str, notes: list[Note], key: Ed25519PrivateKey
) -> tuple[Manifest, bytes]:
    """The signed zip file of a data set. The same input gives the same bytes on every day."""
    files: dict[str, bytes] = {}
    for top, folder in (("regeln", data.rules), ("catalogue", data.catalogue)):
        for path in sorted(folder.rglob("*")):
            if path.is_file() and path.suffix in _SUFFIXES:
                files[f"{top}/{path.relative_to(folder).as_posix()}"] = path.read_bytes()
    with using(data):
        years = available_years()
    checks = []
    for name, case in example_cases(years):
        values = example_values(data, case)
        if "balance" not in values:
            raise ValueError(f"The example {name} has no result")
        checks.append(Check(name=name, assessment=case, values=values))
    manifest = Manifest(
        format=1,
        version=version,
        level=LEVEL,
        created=datetime.now(UTC).date(),
        years=years,
        notes=tuple(notes),
        checks=tuple(checks),
        files={name: hashlib.sha256(content).hexdigest() for name, content in files.items()},
    )
    check_data(data, manifest)
    raw = manifest.model_dump_json(indent=1).encode()
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in {"manifest.json": raw, "manifest.sig": key.sign(raw), **files}.items():
            archive.writestr(zipfile.ZipInfo(name), content, zipfile.ZIP_DEFLATED)
    return manifest, out.getvalue()


def write_package(folder: Path, manifest: Manifest, package: bytes) -> Path:
    """Adds the package to the folder of the server and to its list; the list is replaced last."""
    folder.mkdir(parents=True, exist_ok=True)
    name = f"opensteuer-rules-{manifest.version}.zip"
    folder.joinpath(name).write_bytes(package)
    index = folder.joinpath("index.json")
    known = (
        json.loads(index.read_text(encoding="utf-8"), parse_float=Decimal)["packages"]
        if index.is_file()
        else []
    )
    entry = {"version": manifest.version, "level": manifest.level, "file": name}
    packages = [item for item in known if item["version"] != manifest.version] + [entry]
    part = folder.joinpath("index.json.part")
    part.write_text(json.dumps({"packages": packages}, indent=1), encoding="utf-8")
    part.replace(index)
    return folder.joinpath(name)


def _new_key(path: Path) -> str:
    key = Ed25519PrivateKey.generate()
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as file:
        file.write(b64encode(key.private_bytes_raw()))
    return b64encode(key.public_key().public_bytes_raw()).decode()


def _check_bundled() -> None:
    """For an image or installer: the files no longer change, so every start can skip the schemas."""
    data = bundled()
    if data.rules.name != "_regeln":
        raise SystemExit(f"{data.rules} is a source tree; its files can still change")
    load_all(data)
    data.rules.joinpath(CHECKED_MARKER).touch()


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="opensteuer_app.rule_package")
    commands = parser.add_subparsers(dest="command", required=True)
    new = commands.add_parser("key", help="write a new private key, print the public one")
    new.add_argument("file", type=Path)
    commands.add_parser("check-bundled", help="check the rules of an installed program once")
    build = commands.add_parser("build", help="write a signed package of the rules in this source tree")
    build.add_argument("--version", required=True)
    build.add_argument("--notes", type=Path, required=True, help="YAML list of {year, text}, in German")
    build.add_argument("--key", type=Path, required=True)
    build.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(arguments)
    if args.command == "check-bundled":
        _check_bundled()
        return 0
    if args.command == "key":
        print(_new_key(args.file))
        return 0
    notes = [Note(**item) for item in load_file(args.notes)]
    key = Ed25519PrivateKey.from_private_bytes(b64decode(args.key.read_bytes()))
    print(write_package(args.out, *build_package(bundled(), args.version, notes, key)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
