"""Writes the data of an invented person for the pictures in the App Store and for App Review.

    uv run python store/make_case.py FOLDER [--year 2025]

`state` is the file the app keeps (web/src/browser/vault-native.ts), `beispiel.opensteuer` a backup that
anybody can open in the app.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import json
import tempfile
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from opensteuer_app.browser import Device
from opensteuer_app.catalogue import load_catalogue
from opensteuer_app.disclaimer import disclaimer_version

PERSON = "Mara"
# The amounts are those of scripts/sample-certificate.py, which is read in one of the pictures.
FACTS: dict[str, str | bool] = {
    "tp.a.birth_date": "1990-03-15",
    "tp.a.church_member": True,
    "tp.a.state": "NW",
    "tp.a.health_cost_support": True,
    "tp.a.church_denomination": "ev",
    "src.s1.gross_wage": "51266",
    "src.s1.wage_tax": "8013",
    "src.s1.solidarity_withheld": "0",
    "src.s1.church_tax_withheld": "721.17",
    "src.s1.tax_class": "1",
    "src.s1.pension_employee": "4767.74",
    "src.s1.pension_employer": "4767.74",
    "src.s1.health_employee": "4383.24",
    "src.s1.care_employee": "1230.38",
    "src.s1.unemployment_employee": "666.46",
    "src.s1.health_sick_pay": True,
    "src.s1.employer_subsidy": False,
    "src.s1.commuting_km": "24",
    "src.s1.commuting_days": "150",
    "src.s1.commuting_own_car": True,
    "src.s1.commuting_tax_free_reimbursement": "0",
    "src.s1.commuting_flat_taxed_reimbursement": "0",
    "src.s1.home_office_days": "60",
    "src.s1.company_car": False,
    "hh.donations": "250",
    "hh.craftsmen_labour": "1180",
}
CHOSEN = {"employment", "commute", "home_office", "donations", "craftsmen"}


class Api:
    def __init__(self, device: Device) -> None:
        self._device = device

    def __call__(self, method: str, path: str, body: Any = None) -> Any:
        content = b"" if body is None else json.dumps(body).encode()
        status, _, answer = asyncio.run(self._device.request(method, path, "application/json", content))
        if status >= 300:
            raise SystemExit(f"{method} {path}: {status} {answer.decode()}")
        return json.loads(answer) if answer else None


def fill(api: Api, year: int) -> int:
    api("POST", "/disclaimer", {"version": disclaimer_version()})
    household = api("POST", "/households", {"name": PERSON})["id"]
    case = {"year": year, "filing": "single", "label": PERSON}
    number: int = api("POST", f"/households/{household}/assessments", case)["id"]
    employer = {"kind": "source", "id": "s1", "taxpayer_id": "a", "source_kind": "employment"}
    for entity in ({"kind": "taxpayer", "id": "a", "label": PERSON}, {**employer, "label": "Muster GmbH"}):
        api("POST", f"/assessments/{number}/entities", entity)
    for key, value in FACTS.items():
        api("PUT", f"/assessments/{number}/facts/{key}", {"value": value})
    topics: dict[str, dict[str, bool]] = {"a": {}, "hh": {}}
    for topic in load_catalogue(year).topics:
        # Unusual things are asked once for everybody.
        of_person = topic.entity == "taxpayer" and topic.group != "special"
        topics["a" if of_person else "hh"][topic.id] = topic.id in CHOSEN
    api("POST", f"/assessments/{number}/changes", {"interview": {"topics": topics}})
    return number


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("folder", type=Path)
    parser.add_argument("--year", type=int, default=2025)
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory() as folder:
        device = Device(folder)
        api = Api(device)
        number = fill(api, args.year)
        print(api("GET", f"/assessments/{number}/result")["balance"])
        kept, backup = device.state(), device.backup()
        device.rest()
    if kept is None:
        raise SystemExit("nothing was stored")
    database, rules = kept
    args.folder.mkdir(parents=True, exist_ok=True)
    revision = str(uuid.uuid4())
    head = {
        "layout": "opensteuer-vault 1",
        "revision": revision,
        "content": revision,
        "build": "pictures",
        "database": len(database),
        "rules": None if rules is None else len(rules),
    }
    args.folder.joinpath("state").write_bytes(json.dumps(head).encode() + b"\n" + database + (rules or b""))
    now = datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    # So the overview does not ask for a backup on the picture.
    args.folder.joinpath("backup").write_text(json.dumps({"at": now, "revision": revision}) + "\n")
    checksum = base64.b64encode(hashlib.sha256(backup).digest()).decode()
    line = json.dumps({"format": 1, "created": now, "sha256": checksum})
    args.folder.joinpath("beispiel.opensteuer").write_bytes(f"opensteuer-backup\n{line}\n".encode() + backup)


if __name__ == "__main__":
    main()
