"""Draws the mark of the start screen of the native app from the logo (web/public/icon.svg).

The icon itself is a document of Icon Composer, `native/App/Resources/AppIcon.icon`: one ring on one
ground, with its own colours for dark and tinted. The system makes every size and look from it, also
for the Mac.

Run it with `uv run python scripts/native-icons.py`. The results are checked in, because Xcode takes
pictures and no drawing instructions. Colours: web/src/tokens.css.
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw

ASSETS = Path(__file__).resolve().parents[1].joinpath("native", "App", "Resources", "Assets.xcassets")
MARKER, INK = "#ffdd2d", "#17181c"
# Drawn larger and made smaller again for smooth edges.
FINE = 4
AUTHOR = {"author": "xcode", "version": 1}


def ring(size: int, ground: str | None, line: str) -> Image.Image:
    """The ring of the logo; its measures are those of the drawing, 64 units wide."""
    unit = size * FINE
    picture = Image.new("RGBA", (unit, unit), ground or (0, 0, 0, 0))
    draw = ImageDraw.Draw(picture)
    outer, middle = unit * 39 // 128, unit // 2
    draw.ellipse(
        [middle - outer, middle - outer, middle + outer, middle + outer], outline=line, width=unit * 10 // 64
    )
    return picture.resize((size, size), Image.Resampling.LANCZOS)


def tile(size: int) -> Image.Image:
    """The icon as a round tile with a margin."""
    unit = 1024 * FINE
    edge, radius = unit * 100 // 1024, unit * 185 // 1024
    mask = Image.new("L", (unit, unit), 0)
    ImageDraw.Draw(mask).rounded_rectangle([edge, edge, unit - edge, unit - edge], radius, fill=255)
    inner = unit - 2 * edge
    ground = Image.new("RGBA", (unit, unit), (0, 0, 0, 0))
    ground.paste(ring(inner // FINE, MARKER, INK).resize((inner, inner)), (edge, edge))
    result = Image.new("RGBA", (unit, unit), (0, 0, 0, 0))
    result.paste(ground, (0, 0), mask)
    return result.resize((size, size), Image.Resampling.LANCZOS)


def write(name: str, contents: dict, pictures: dict[str, Image.Image] | None = None) -> None:
    folder = ASSETS.joinpath(name)
    folder.mkdir(parents=True, exist_ok=True)
    folder.joinpath("Contents.json").write_text(json.dumps({**contents, "info": AUTHOR}, indent=2) + "\n")
    for file, picture in (pictures or {}).items():
        picture.save(folder.joinpath(file), optimize=True)


def main() -> None:
    write(".", {})
    write(
        "LaunchMark.imageset",
        {
            "images": [
                {"idiom": "universal", "scale": f"{scale}x", "filename": f"mark@{scale}x.png"}
                for scale in (2, 3)
            ]
        },
        {f"mark@{scale}x.png": tile(128 * scale) for scale in (2, 3)},
    )

    def color(value: str) -> dict:
        parts = {name: f"0x{value[i : i + 2]}" for name, i in (("red", 1), ("green", 3), ("blue", 5))}
        return {"color-space": "srgb", "components": {**parts, "alpha": "1.000"}}

    dark = [{"appearance": "luminosity", "value": "dark"}]
    write(
        "Ground.colorset",
        {
            "colors": [
                {"idiom": "universal", "color": color("#f1f2f4")},
                {"idiom": "universal", "appearances": dark, "color": color("#111216")},
            ]
        },
    )


if __name__ == "__main__":
    main()
