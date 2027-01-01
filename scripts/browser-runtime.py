"""Collects what the browser edition runs on: Pyodide, the Python packages and our own wheels.

Usage: uv run python scripts/browser-runtime.py

Writes static files to web/.browser/public/python-<hash>/ and their list to web/.browser/runtime.json. The
packages are the ones of uv.lock with the hashes written there. Three of them have no build for the browser
on PyPI; those come from Pyodide in its own version (PYODIDE_WHEELS). What reads the text in photos has a
folder of its own, reading-<hash>, because it stays the same when the program changes. Downloads are kept in
~/.cache/opensteuer-browser and checked against their hash at every use (docs/app/e5e-browser-edition.md).
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import tomllib
import urllib.request
import zipfile
from collections.abc import Set
from pathlib import Path

from opensteuer_app.disclaimer import disclaimer_page

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT.joinpath("web", ".browser")
BROWSER = ROOT.joinpath("web", "browser")
USED = ("compile.mjs", "snapshot.mjs", "opensteuer_start.py", "manifest.webmanifest", "icon.svg")
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home().joinpath(".cache")), "opensteuer-browser")

PYODIDE = "314.0.8"
PYODIDE_CORE = (
    f"https://github.com/pyodide/pyodide/releases/download/{PYODIDE}/pyodide-core-{PYODIDE}.tar.bz2",
    "ff3e5f9d9bc8e98ff30b99515535fc24d375994f47a978c61975d653e162ca37",
)
# Name to file; the hash stands in pyodide-lock.json, which is part of the checked archive above.
PYODIDE_WHEELS = f"https://cdn.jsdelivr.net/pyodide/v{PYODIDE}/full/"
FROM_PYODIDE = ("pyyaml", "rpds-py", "pillow")
PLATFORM = "pyemscripten_2026_0_wasm32"

# Text recognition for photos and scans (BSD-2-Clause; holds Tesseract and Leptonica) and its German model.
TESSERACT = (
    "https://registry.npmjs.org/tesseract-wasm/-/tesseract-wasm-0.11.0.tgz",
    "0d1b399a55028330a3779c331725993ad727db219b9112a899e7bf215ca55014",
)
GERMAN = (
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/deu.traineddata",
    "19d219bbb6672c869d20a9636c6816a81eb9a71796cb93ebe0cb1530e2cdb22d",
)
# Their licences want to be handed on: Tesseract with its model (Apache-2.0) and Leptonica (BSD-2-Clause).
LICENCES = (
    (
        "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/LICENSE",
        "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
    ),
    (
        "https://raw.githubusercontent.com/DanBloomberg/leptonica/1.83.0/leptonica-license.txt",
        "87829abb5bbb00b55a107365da89e9a33f86c4250169e5a1e5588505be7d5806",
    ),
)

# Not in the browser: a server (uvicorn), signed rule packages (cryptography) and the way in for other
# assistants (mcp), which only the command line imports.
LEFT_OUT = {"uvicorn", "cryptography", "mcp"}
# Loaded when they are needed, each into its own archive.
LATER = {
    "documents": ("pypdfium2", "icalendar", "recurring-ical-events"),
    "pdf": ("typst",),
    "pictures": ("pillow",),
}
OWN = ("steuerkern", "opensteuer-app")


def fetch(url: str, sha256: str) -> Path:
    target = CACHE.joinpath(sha256, url.rsplit("/", 1)[1])
    if not target.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_name(f"{target.name}.{os.getpid()}")
        request = urllib.request.Request(url, headers={"User-Agent": "opensteuer-build"})
        with urllib.request.urlopen(request, timeout=300) as answer, part.open("wb") as file:
            shutil.copyfileobj(answer, file)
        part.replace(target)
    if hashlib.sha256(target.read_bytes()).hexdigest() != sha256:
        target.unlink()
        raise SystemExit(f"Wrong checksum: {url}")
    return target


def closure(packages: dict[str, dict], names: tuple[str, ...], without: Set[str] = frozenset()) -> set[str]:
    found: set[str] = set()
    waiting = list(names)
    while waiting:
        name = waiting.pop()
        if name in found or name in LEFT_OUT or name in without:
            continue
        found.add(name)
        waiting += [d["name"] for d in packages[name].get("dependencies", [])]
    return found


def wheel(package: dict, pyodide: dict[str, dict]) -> Path:
    if package["name"] in FROM_PYODIDE:
        entry = pyodide[package["name"]]
        print(f"  {package['name']} {entry['version']} from Pyodide (uv.lock: {package['version']})")
        return fetch(PYODIDE_WHEELS + entry["file_name"], entry["sha256"])
    for suffix in (f"{PLATFORM}.whl", "none-any.whl"):
        for candidate in package.get("wheels", []):
            if candidate["url"].endswith(suffix) and (
                "cp314-" in candidate["url"] or "cp3" not in candidate["url"] or "abi3" in candidate["url"]
            ):
                return fetch(candidate["url"], candidate["hash"].removeprefix("sha256:"))
    raise SystemExit(f"No wheel of {package['name']} {package['version']} for the browser")


def own_wheels(folder: Path) -> list[Path]:
    for name in OWN:
        subprocess.run(
            ["uv", "build", "--quiet", "--wheel", "--package", name, "--out-dir", folder],
            cwd=ROOT,
            check=True,
        )
    return sorted(folder.glob("*.whl"))


def _unused(parts: list[str]) -> bool:
    """Tests, and what SQLAlchemy brings for databases that our tables do not mention."""
    dialects = parts[:2] == ["sqlalchemy", "dialects"] and parts[2] in ("mssql", "mysql", "oracle")
    return dialects or "tests" in parts or parts[:2] == ["sqlalchemy", "testing"]


def unpack(wheels: list[Path], target: Path) -> None:
    """Without what is only there for editors, for a rebuild or for tests."""
    for path in wheels:
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                name = info.filename
                parts = name.split("/")
                metadata = parts[0].endswith(".dist-info")
                if (
                    info.is_dir()
                    or name.endswith((".pyi", ".pyx", ".pxd", ".c", ".h", "py.typed"))
                    or _unused(parts)
                ):
                    continue
                if metadata and parts[-1] != "METADATA" and "licen" not in name.lower():
                    continue
                archive.extract(info, target)


def pack(source: Path, target: Path) -> None:
    """The same content gives the same bytes and so the same name."""
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(p for p in source.rglob("*") if p.is_file()):
            info = zipfile.ZipInfo(path.relative_to(source).as_posix(), (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes())


def keep(name: str, content: bytes, folder: Path, unpacked: dict[str, int]) -> None:
    """Packed, so that it is small on every host; the page unpacks it while it arrives."""
    folder.joinpath(f"{name}.gz").write_bytes(gzip.compress(content, 9, mtime=0))
    unpacked[name] = len(content)


def reading(folder: Path, pictures: Path) -> dict[str, int]:
    """What turns a photo into words: Pillow for Python, Tesseract and its model."""
    unpacked: dict[str, int] = {}
    pack(pictures, folder.joinpath("pictures.zip"))
    with tarfile.open(fetch(*TESSERACT)) as archive:

        def member(name: str) -> bytes:
            found = archive.extractfile(f"package/{name}")
            assert found
            return found.read()

        keep("tesseract.wasm", member("dist/tesseract-core.wasm"), folder, unpacked)
        folder.joinpath("tesseract.mjs").write_bytes(member("dist/lib.js"))
        texts = [member("LICENSE.md"), *(fetch(*licence).read_bytes() for licence in LICENCES)]
    keep("deu.traineddata", fetch(*GERMAN).read_bytes(), folder, unpacked)
    folder.joinpath("LICENSES.txt").write_bytes((b"\n\n" + b"-" * 80 + b"\n\n").join(texts))
    return unpacked


def named(folder: Path) -> tuple[str, dict[str, int]]:
    """Puts the hash of the content into the name of the folder. Returns the name and all sizes."""
    digest, files = hashlib.sha256(), {}
    for path in sorted(folder.iterdir()):
        content = path.read_bytes()
        digest.update(path.name.encode() + hashlib.sha256(content).digest())
        files[path.name] = len(content)
    name = f"{folder.name}-{digest.hexdigest()[:12]}"
    folder.rename(folder.with_name(name))
    return name, files


def inputs() -> str:
    """Hash of everything the result depends on, so that a build without changes is quick."""
    digest = hashlib.sha256()
    sources = [
        Path(__file__).resolve(),
        ROOT.joinpath("uv.lock"),
        *(BROWSER.joinpath(name) for name in USED),
        ROOT.joinpath("web", "src", "browser", "image.ts"),
    ]
    for folder in ("pakete/steuerkern", "pakete/app", "regeln", "tipps"):
        found = ROOT.joinpath(folder).rglob("*")
        sources += [path for path in found if not {"tests", "__pycache__"} & set(path.parts)]
    for path in sorted(path for path in sources if path.is_file()):
        digest.update(path.relative_to(ROOT).as_posix().encode() + hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def main() -> None:
    done = inputs()
    listed = OUT.joinpath("runtime.json")
    if listed.is_file():
        known = json.loads(listed.read_text(encoding="utf-8"))
        if known.get("inputs") == done and OUT.joinpath("public", known["folder"]).is_dir():
            print(f"{known['folder']} is up to date")
            return
    lock = tomllib.loads(ROOT.joinpath("uv.lock").read_text(encoding="utf-8"))
    packages = {package["name"]: package for package in lock["package"]}
    with tempfile.TemporaryDirectory(prefix="opensteuer-browser-") as temporary:
        work = Path(temporary)
        with tarfile.open(fetch(*PYODIDE_CORE)) as archive:
            archive.extractall(work, filter="data")
        core = work.joinpath("pyodide")
        core_lock = json.loads(core.joinpath("pyodide-lock.json").read_text(encoding="utf-8"))
        pyodide = core_lock["packages"]

        parts = {name: closure(packages, roots) for name, roots in LATER.items()}
        # Time zones come with the system elsewhere, here with a package.
        base = closure(
            packages, (*OWN, "tzdata"), without={name for roots in LATER.values() for name in roots}
        )
        for name, members in {"site": base, **{n: m - base for n, m in parts.items()}}.items():
            print(f"{name}: {' '.join(sorted(members))}")
            unpack(
                [wheel(packages[m], pyodide) for m in sorted(members) if m not in OWN],
                work.joinpath("in", name),
            )
        unpack(own_wheels(work.joinpath("own")), work.joinpath("in", "site"))
        # Loaded with the first question about the law, and with a name that stays when only the program
        # changes.
        law = Path("opensteuer_app", "law", "library.json.gz")
        work.joinpath("in", "law", law.parent).mkdir(parents=True)
        shutil.move(work.joinpath("in", "site", law), work.joinpath("in", "law", law))
        start = "opensteuer_start.py"
        shutil.copyfile(BROWSER.joinpath(start), work.joinpath("in", "site", start))
        with zipfile.ZipFile(core.joinpath("python_stdlib.zip")) as archive:
            archive.extractall(work.joinpath("in", "stdlib"))

        # Compiled by the very interpreter that will run them, which also checks the rules once. Then it runs
        # up to the first request, and the memory at that point is what a browser starts with.
        subprocess.run(["node", BROWSER.joinpath("compile.mjs"), core, work.joinpath("in")], check=True)
        subprocess.run(
            ["node", BROWSER.joinpath("snapshot.mjs"), core, work.joinpath("in"), work], check=True
        )

        shutil.rmtree(OUT, ignore_errors=True)
        unpacked: dict[str, int] = {}
        python = OUT.joinpath("public", "python")
        python.mkdir(parents=True)
        reader = python.with_name("reading")
        reader.mkdir()
        read_unpacked = reading(reader, work.joinpath("in", "pictures"))
        pack(work.joinpath("in", "law"), reader.joinpath("law.zip"))
        for name in ("documents", "pdf"):
            pack(work.joinpath("in", name), python.joinpath(f"{name}.zip"))
        for name in ("pyodide.mjs", "pyodide.asm.mjs"):
            shutil.copyfile(core.joinpath(name), python.joinpath(name))
        for path in (
            core.joinpath("pyodide.asm.wasm"),
            work.joinpath("memory.bin"),
            work.joinpath("files.bin"),
        ):
            keep(path.name, path.read_bytes(), python, unpacked)

    # One folder per build: Pyodide looks for its files under their own names.
    folder, files = named(python)
    read_folder, read_files = named(reader)
    runtime = {
        "info": core_lock["info"],
        "inputs": done,
        "folder": folder,
        "files": files,
        "unpacked": unpacked,
        # The first thing a new visitor reads; the page shows it while Python still loads.
        "disclaimer": disclaimer_page(confirmed=False),
        "reading": {"folder": read_folder, "files": read_files, "unpacked": read_unpacked},
    }
    for name in ("manifest.webmanifest", "icon.svg"):
        shutil.copyfile(BROWSER.joinpath(name), OUT.joinpath("public", name))
    listed.write_text(json.dumps(runtime, indent=1) + "\n", encoding="utf-8")
    for name, size in (files | read_files).items():
        print(f"{size:>12,}  {name}")


if __name__ == "__main__":
    main()
