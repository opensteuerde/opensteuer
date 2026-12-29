"""The container image is not built in CI; at least every folder a wheel bundles has to be copied into it."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_the_image_gets_every_folder_that_the_packages_bundle() -> None:
    copied = set(
        re.findall(r"^COPY (\S+) \S+$", (ROOT / "Dockerfile").read_text(encoding="utf-8"), re.MULTILINE)
    )
    bundled = set()
    for project in ROOT.glob("pakete/*/pyproject.toml"):
        wheel = tomllib.loads(project.read_text(encoding="utf-8"))["tool"]["hatch"]["build"]["targets"][
            "wheel"
        ]
        for source in wheel.get("force-include", {}):
            bundled.add((project.parent / source).resolve().relative_to(ROOT).parts[0])
    assert bundled >= {"regeln", "tipps"}
    assert bundled <= copied
