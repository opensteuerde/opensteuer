"""Draws the pictures of the native app from the logo (web/public/icon.svg).

Run it with `uv run python scripts/native-icons.py`. The results are checked in, because Xcode takes
pictures and no drawing instructions. Colours: web/src/tokens.css.
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw

ASSETS = Path(__file__).resolve().parents[1].joinpath("native", "App", "Resources", "Assets.xcassets")
MARKER, INK, WHITE = "#ffdd2d", "#17181c", "#ffffff"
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
    """An icon for the Mac: a round tile with the margin that all of them have there."""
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
    phone = {"idiom": "universal", "platform": "ios", "size": "1024x1024"}
    looks = [("luminosity", look) for look in ("dark", "tinted")]
    write(
        "AppIcon.appiconset",
        {
            "images": [
                {**phone, "filename": "icon.png"},
                *(
                    {**phone, "filename": f"{look}.png", "appearances": [{"appearance": kind, "value": look}]}
                    for kind, look in looks
                ),
            ]
        },
        {
            # The App Store takes no icon with transparent parts.
            "icon.png": ring(1024, MARKER, INK).convert("RGB"),
            "dark.png": ring(1024, INK, MARKER).convert("RGB"),
            "tinted.png": ring(1024, "#000000", WHITE).convert("L"),
        },
    )
    sizes = [(points, scale) for points in (16, 32, 128, 256, 512) for scale in (1, 2)]
    write(
        "AppIconMac.appiconset",
        {
            "images": [
                {"idiom": "mac", "size": f"{p}x{p}", "scale": f"{s}x", "filename": f"{p * s}.png"}
                for p, s in sizes
            ]
        },
        {f"{size}.png": tile(size) for size in sorted({p * s for p, s in sizes})},
    )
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
