"""Compares what the native app, the browser edition and the server read in photos of a certificate
(docs/app/e6-native-app.md, docs/app/e4a-certificate-import.md).

    # Invented certificates as distorted pictures; another --first gives other people, amounts and pictures:
    uv run python scripts/native-compare.py make FOLDER [--each 4] [--first 0] [--kinds straight dark]
    # The app, on a Mac (native/ReadWords):
    read-words FOLDER/*.jpg > FOLDER/words.jsonl
    # The browser edition, after `pnpm --dir web build:browser`:
    node web/browser/read-words.mjs FOLDER/*.jpg > FOLDER/words.jsonl
    # Right, refused and wrong amounts:
    uv run python scripts/native-compare.py check FOLDER [--server]

What is right stands in the text layer of the undistorted PDF. Nothing here is a real person or a real scan.
"""

from __future__ import annotations

import argparse
import importlib.util
import io
import json
import random
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium
from opensteuer_app import documents, service
from opensteuer_app.documents import ReadWords, _proposals, _read
from PIL import Image, ImageChops, ImageDraw, ImageFilter

YEAR = 2025
KINDS = ("straight", "tilted", "shadow", "blurred", "perspective", "small", "phone", "poor")
# Not part of the numbers in e6-native-app.md.
MORE_KINDS = ("dark", "turned")
_NOTATIONS = ("{euros} {cents}", "{euros},{cents}")


def _sample() -> Any:
    path = Path(__file__).with_name("sample-certificate.py")
    spec = importlib.util.spec_from_file_location("sample_certificate", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _values(chance: random.Random) -> dict[str, str]:
    """Amounts that fit together, for example contributions below the wage."""
    notation = chance.choice(_NOTATIONS)

    def amount(low: int, high: int) -> str:
        euros = f"{chance.randint(low, high):,}".replace(",", ".")
        return notation.format(euros=euros, cents=f"{chance.randint(0, 99):02}")

    pension = amount(2_000, 7_000)
    values = {
        "1": f"01.01.{YEAR} - 31.12.{YEAR}",
        "3": amount(24_000, 98_000),
        "4": amount(2_000, 19_000),
        "22a": pension,
        "23a": pension,
        "25": amount(2_500, 5_500),
        "26": amount(700, 1_900),
        "27": amount(300, 1_100),
    }
    if chance.random() < 0.4:
        values["5"] = amount(20, 900)
    if chance.random() < 0.6:
        values["6"] = amount(200, 1_700)
    if chance.random() < 0.3:
        values["17"] = amount(100, 900)
    if chance.random() < 0.3:
        values["15"] = amount(500, 1_900)
    return values


def _photo(
    page: Image.Image, chance: random.Random, lean: int, shadow: int, blur: int, wide: int
) -> Image.Image:
    """The page on a table: at an angle (`lean` in thousandths of the width), with a shadow, out of focus."""
    border = page.width // 12
    size = (page.width + 2 * border, page.height + 2 * border)
    table = Image.new("L", size, 90).filter(ImageFilter.GaussianBlur(2))
    corners = [
        (border, border),
        (size[0] - border, border),
        (size[0] - border, size[1] - border),
        (border, size[1] - border),
    ]
    moved = [
        (x + chance.randint(-lean, lean) * border // 1000, y + chance.randint(-lean, lean) * border // 1000)
        for x, y in corners
    ]
    solved = _perspective(moved, [(0, 0), (page.width, 0), (page.width, page.height), (0, page.height)])
    sheet = page.transform(size, Image.Transform.PERSPECTIVE, solved, Image.Resampling.BICUBIC, fillcolor=0)
    mask = Image.new("L", page.size, 255).transform(
        size, Image.Transform.PERSPECTIVE, solved, Image.Resampling.BICUBIC
    )
    picture = Image.composite(sheet, table, mask)
    if shadow:
        dark = Image.new("L", size, 255)
        edge = chance.randint(size[0] // 3, size[0] * 2 // 3)
        ImageDraw.Draw(dark).polygon(
            [(0, 0), (edge, 0), (edge // 2, size[1]), (0, size[1])], fill=255 - shadow
        )
        picture = ImageChops.multiply(picture, dark.filter(ImageFilter.GaussianBlur(size[0] // 25)))
    if wide:
        picture.thumbnail((wide, wide), Image.Resampling.LANCZOS)
    if blur:
        # In thousandths of the height, so that the size of the picture does not matter.
        picture = picture.filter(ImageFilter.GaussianBlur(blur * picture.height / 1_000_000))
    noise = Image.effect_noise(picture.size, 9)
    return ImageChops.add(picture, noise, offset=-128)


def _perspective(target: list[tuple[int, int]], source: list[tuple[int, int]]) -> list[float]:
    """The eight numbers Pillow needs to put `source` on `target`: a linear system, solved by elimination."""
    rows = []
    for (x, y), (u, v) in zip(target, source, strict=True):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y, u])
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y, v])
    for i in range(8):
        best = max(range(i, 8), key=lambda r: abs(rows[r][i]))
        rows[i], rows[best] = rows[best], rows[i]
        rows[i] = [value / rows[i][i] for value in rows[i]]
        for r in range(8):
            if r != i:
                rows[r] = [a - rows[r][i] * b for a, b in zip(rows[r], rows[i], strict=True)]
    return [row[8] for row in rows]


def _picture(page: Image.Image, kind: str, chance: random.Random) -> Image.Image:
    if kind == "straight":
        return page
    if kind in ("tilted", "turned"):
        turn = chance.choice((-1, 1)) * chance.randint(*((8, 30) if kind == "tilted" else (50, 150)))
        return page.rotate(turn / 10, Image.Resampling.BICUBIC, expand=True, fillcolor=255)
    lean, shadow, blur, wide = {
        "shadow": (100, 120, 300, 0),
        "blurred": (100, 0, 1_100, 0),
        "perspective": (900, 40, 300, 0),
        "small": (300, 40, 300, 1_700),
        "phone": (600, 90, 500, 3_000),
        "poor": (900, 140, 900, 1_900),
        "dark": (300, 60, 300, 3_000),
    }[kind]
    picture = _photo(page, chance, lean, shadow, blur, wide)
    if kind != "dark":
        return picture
    # A room without enough light: little contrast, and more noise than in the other pictures.
    dim = picture.point([10 + level * 3 // 10 for level in range(256)])
    return ImageChops.add(dim, Image.effect_noise(dim.size, 12), offset=-128)


def make(folder: Path, each: int, start: int, kinds: Sequence[str]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    sample = _sample()
    truth = {}
    for number in range(start, start + each * len(kinds)):
        chance = random.Random(number)
        kind = kinds[number % len(kinds)]
        pdf = sample.write_pdf(
            *sample.certificate(_values(chance), YEAR, tax_class=str(chance.randint(1, 5)))
        )
        name = f"{number:03}-{kind}.jpg"
        truth[name] = {v["suffix"]: v["value"] for v in _read(YEAR, "pdf", pdf)["values"]}
        page = pdfium.PdfDocument(pdf)[0].render(scale=4, grayscale=True).to_pil()
        buffer = io.BytesIO()
        _picture(page, kind, chance).save(buffer, "JPEG", quality=88)
        folder.joinpath(name).write_bytes(buffer.getvalue())
    folder.joinpath("truth.json").write_text(json.dumps(truth, indent=1))


def check(folder: Path, server: bool) -> int:
    truth = json.loads(folder.joinpath("truth.json").read_text())
    names = sorted(truth)
    sources: dict[str, dict[str, Any]] = {}
    if (read := folder.joinpath("words.jsonl")).is_file():
        lines = zip(names, read.read_text().splitlines(), strict=True)
        found = {name: json.loads(line) for name, line in lines}
        sources["device"] = {
            name: words.get("refused") or _answer_of(lambda w=words: _of_words(w))
            for name, words in found.items()
        }
    if server:
        # The comparison is about reading, not about how busy this machine is.
        documents.WORKER_SECONDS = documents.OCR_SECONDS = 900
        sources["server"] = {
            name: _answer_of(lambda n=name: _read(YEAR, "image", folder.joinpath(n).read_bytes()))
            for name in names
        }
    wrong_at_all = 0
    for source, answers in sources.items():
        print(f"\n{source:12}{'pictures':>9}{'right':>7}{'refused':>9}{'wrong':>7}")
        total: Counter[str] = Counter()
        for kind in (k for k in (*KINDS, *MORE_KINDS) if any(k in name for name in names)):
            count: Counter[str] = Counter()
            for name in (n for n in names if kind in n):
                answer = answers[name]
                found = {} if isinstance(answer, str) else {v["suffix"]: v["value"] for v in answer["values"]}
                count["pictures"] += 1
                for suffix in set(truth[name]) | set(found):
                    if suffix not in found:
                        count["refused"] += 1
                    elif found[suffix] == truth[name].get(suffix):
                        count["right"] += 1
                    else:
                        count["wrong"] += 1
                        print(f"  WRONG {name} {suffix}: {found[suffix]}, printed {truth[name].get(suffix)}")
                if isinstance(answer, str):
                    print(f"  {name}: {answer}")
            total += count
            print(f"{kind:12}{count['pictures']:9}{count['right']:7}{count['refused']:9}{count['wrong']:7}")
        print(f"{'all':12}{total['pictures']:9}{total['right']:7}{total['refused']:9}{total['wrong']:7}")
        wrong_at_all += total["wrong"]
    return min(1, wrong_at_all)


def _of_words(words: dict[str, Any]) -> dict[str, Any]:
    from opensteuer_app.wage_certificate import Word

    return _proposals(YEAR, [[Word(*w) for w in reading] for reading in ReadWords(**words).readings])


def _answer_of(ask: Any) -> dict[str, Any] | str:
    try:
        return ask()
    except service.Problem as problem:
        return str(problem.detail)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("what", choices=("make", "check"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--each", type=int, default=4, help="pictures of each kind")
    parser.add_argument("--first", type=int, default=0, help="number of the first picture")
    parser.add_argument("--kinds", nargs="+", choices=(*KINDS, *MORE_KINDS), default=KINDS)
    parser.add_argument("--server", action="store_true", help="read them with tesseract as well")
    args = parser.parse_args()
    if args.what == "make":
        make(args.folder, args.each, args.first, args.kinds)
        return 0
    return check(args.folder, args.server)


if __name__ == "__main__":
    sys.exit(main())
