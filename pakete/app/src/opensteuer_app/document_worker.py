"""Child process for an untrusted file: `python -I -m opensteuer_app.document_worker pdf|long_pdf|image`.

Reads the file from stdin and writes one JSON line and then the raw pictures it announces to stdout. It runs
apart from the server with limits on memory and processor time, because the decoders are native code.
Nothing is written to disk.
"""

from __future__ import annotations

import io
import json
import sys
import warnings
from itertools import pairwise
from typing import Any

MAX_PAGES = 3
MAX_PIXELS = 50_000_000
MAX_WORDS = 3_000
# A tax certificate of a bank fills several pages.
LONG_PAGES, LONG_WORDS = 8, 8_000
# No word on a certificate is longer; a longer run is a drawing or an attack.
MAX_WORD_LENGTH = 100
# Below this a text layer is a stamp or a scanner's footer, not the document.
MIN_WORDS = 30
# Long side of the two pictures of a page for the text recognition (A4 at about 240 and 200 dpi).
PICTURE_SIDES = (2_800, 2_400)
# Long side of the picture in which the slope of the text lines is measured.
_SLOPE_SIDE = 1_200
_SLOPE_CELL = 4
_MEMORY_BYTES = 1_500_000_000
_CPU_SECONDS = 60
# Page coordinates are whole numbers: tenths of a point.
_UNITS = 10
# Text render modes without paint: the text layer of a scanner, which nobody has checked.
_INVISIBLE = {3, 7}
# A stroke without a gap over so many cells of so many pixels is a rule of the table, not a digit.
_RULE_CELL, _RULE_CELLS = 10, 9
# About four times the long side of A4; larger pages would need too many pixels.
_MAX_PAGE_POINTS = 3_500


class Refused(Exception):
    """The file is refused; the text is the stable code of the API."""


def _limit_resources() -> None:
    try:
        import resource
    except ImportError:  # not available on Windows; the time limit of the parent still holds
        return
    resource.setrlimit(resource.RLIMIT_AS, (_MEMORY_BYTES, _MEMORY_BYTES))
    resource.setrlimit(resource.RLIMIT_CPU, (_CPU_SECONDS, _CPU_SECONDS))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def _page_words(page: Any, number: int, most: int) -> list[list[Any]]:
    """Visible words as [page, left, top, right, bottom, text], in the orientation the page is shown."""
    import ctypes

    import pypdfium2.raw as pdfium_c

    width, height = (int(side * _UNITS) for side in page.get_size())
    textpage = page.get_textpage()
    words: list[list[Any]] = []
    current: list[Any] | None = None
    x, y = ctypes.c_int(), ctypes.c_int()
    for index in range(textpage.count_chars()):
        char = chr(pdfium_c.FPDFText_GetUnicode(textpage, index))
        if char.isspace() or not char.isprintable():
            # Soft hyphens and control characters end no word, white space does.
            current = None if char.isspace() else current
            continue
        shape = pdfium_c.FPDFText_GetTextObject(textpage, index)
        if shape and pdfium_c.FPDFTextObj_GetTextRenderMode(shape) in _INVISIBLE:
            current = None
            continue
        left, bottom, right, top = textpage.get_charbox(index, loose=True)
        corners = []
        for corner in ((left, top), (right, bottom)):
            pdfium_c.FPDF_PageToDevice(page, 0, 0, width, height, 0, *corner, x, y)
            corners.append((x.value, y.value))
        x0, x1 = sorted(corner[0] for corner in corners)
        y0, y1 = sorted(corner[1] for corner in corners)
        size = y1 - y0
        if (
            current is not None
            and abs((y0 + y1) - (current[2] + current[4])) < size
            and -size < 3 * (x0 - current[3]) < size
        ):
            current[3], current[4] = max(current[3], x1), max(current[4], y1)
            current[2] = min(current[2], y0)
            current[5] += char
            if len(current[5]) > MAX_WORD_LENGTH:
                raise Refused("not_a_certificate")
            continue
        current = [number, x0, y0, x1, y1, char]
        words.append(current)
        if len(words) > most:
            raise Refused("not_a_certificate")
    return words


def _tilted(image: Any, falls: tuple[int, int]) -> Any:
    """Levels text lines that fall by so many pixels at the top and at the bottom of the picture."""
    from PIL import Image

    width, height = image.size
    top, bottom = falls
    corners = (0, -(top // 2), 0, height - bottom // 2, width, height + bottom - bottom // 2, width)
    return image.transform(
        image.size, Image.Transform.QUAD, (*corners, top - top // 2), Image.Resampling.BICUBIC
    )


def _slope(image: Any) -> tuple[int, int]:
    """How far the text lines fall from the left to the right edge, at the top and at the bottom."""
    from PIL import Image, ImageChops, ImageFilter, ImageOps

    small = image.copy()
    small.thumbnail((_SLOPE_SIDE, _SLOPE_SIDE))
    # Only what is darker than its surroundings, so that a shadow on the paper does not count.
    ink = ImageOps.autocontrast(ImageChops.subtract(small.filter(ImageFilter.BoxBlur(6)), small))
    width, height = ink.size
    # The sum over each line counts, so narrow cells do as well as pixels and take a fraction of the time.
    ink = ink.resize((width // _SLOPE_CELL, height), Image.Resampling.BOX)

    def level(part: Any, slopes: range) -> int:
        """The slope with the sharpest change between text lines and the space between them."""

        def sharpness(slope: int) -> int:
            column = _tilted(part, (slope, slope)).resize((1, part.height), Image.Resampling.BOX).tobytes()
            return sum((a - b) ** 2 for a, b in pairwise(column))

        return max(slopes, key=sharpness)

    most = width // 14
    whole = level(ink, range(-most, most + 1, 3))
    halves = [
        level(ink.crop((0, upper, ink.width, upper + height // 2)), range(whole - 20, whole + 21))
        for upper in (0, height // 2)
    ]
    # The halves are measured at their middle, a quarter of the page from the edges.
    change = (halves[1] - halves[0]) // 2
    return tuple(s * image.width // width for s in (halves[0] - change, halves[1] + change))


def _even(image: Any) -> Any:
    """White paper without the shadows of a photo."""
    from PIL import Image, ImageChops, ImageFilter, ImageOps

    small = image.resize((max(1, image.width // 8), max(1, image.height // 8)), Image.Resampling.BOX)
    paper = small.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.BoxBlur(5))
    paper = paper.resize(image.size, Image.Resampling.BICUBIC)
    return ImageOps.autocontrast(ImageOps.invert(ImageChops.subtract(paper, image)), cutoff=(1, 0))


def _without_rules(image: Any) -> Any:
    """Paints over the upright rules of a table, which text recognition reads as a digit beside an amount.

    Only strokes without a gap over `_RULE_CELLS` cells go: digits above each other are always interrupted.
    """
    from PIL import Image, ImageChops, ImageFilter

    ground = image.filter(ImageFilter.BoxBlur(10))
    dark = ImageChops.subtract(ground, image).point([255 if level > 35 else 0 for level in range(256)])
    width, height = image.size
    cells = dark.resize((width, max(1, height // _RULE_CELL)), Image.Resampling.BOX)
    cells = cells.point([255 if level > 150 else 0 for level in range(256)])
    # A rule may lean by a few pixels.
    wide = cells
    for shift in (-2, -1, 1, 2):
        wide = ImageChops.lighter(wide, ImageChops.offset(cells, shift, 0))
    runs = wide
    for step in range(1, _RULE_CELLS):
        runs = ImageChops.darker(runs, ImageChops.offset(wide, 0, -step))
    rules = runs
    for step in range(1, _RULE_CELLS):
        rules = ImageChops.lighter(rules, ImageChops.offset(runs, 0, step))
    mask = rules.resize(image.size, Image.Resampling.NEAREST)
    # The lightest of 9 by 9 pixels, in steps because `MaxFilter(9)` takes seconds.
    paper = ground
    for step in (1, 2, 4, 1):
        paper = ImageChops.lighter(paper, ImageChops.offset(paper, step, 0))
        paper = ImageChops.lighter(paper, ImageChops.offset(paper, 0, step))
    return Image.composite(ImageChops.offset(paper, -4, -4), image, mask)


def _picture(image: Any) -> list[tuple[int, int, bytes]]:
    from PIL import Image, ImageOps

    gray = ImageOps.autocontrast(image.convert("L"), cutoff=1)
    pictures = []
    slope: tuple[int, int] | None = None
    for side in PICTURE_SIDES:
        longest = max(gray.size)
        size = tuple(max(1, length * side // longest) for length in gray.size)
        scaled = gray.resize(size, Image.Resampling.LANCZOS)
        if slope is None:
            slope, measured = _slope(scaled), scaled.width
        level = _tilted(scaled, tuple(s * scaled.width // measured for s in slope))
        level = _without_rules(_even(level))
        pictures.append((*level.size, level.tobytes()))
    return pictures


def read_pdf(
    data: bytes, most_pages: int = MAX_PAGES, most_words: int = MAX_WORDS
) -> tuple[list[list[Any]], list[tuple[int, int, bytes]]]:
    import pypdfium2 as pdfium
    import pypdfium2.raw as pdfium_c

    try:
        document = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as error:
        encrypted = getattr(error, "err_code", None) in {
            pdfium_c.FPDF_ERR_PASSWORD,
            pdfium_c.FPDF_ERR_SECURITY,
        }
        raise Refused("encrypted" if encrypted else "unsupported_type") from None
    if len(document) > most_pages:
        raise Refused("too_large")
    has_form = document.get_formtype() != pdfium_c.FORMTYPE_NONE
    if has_form:
        document.init_forms()
    pages = []
    for number in range(len(document)):
        page = document[number]
        if has_form:
            # Values typed into form fields become part of the page.
            page.flatten()
            page = document[number]
        pages.append(page)
    words = [word for number, page in enumerate(pages) for word in _page_words(page, number, most_words)]
    if len(words) >= MIN_WORDS:
        return words, []
    pictures = []
    for page in pages:
        longest = int(max(page.get_size())) + 1
        if longest > _MAX_PAGE_POINTS:
            raise Refused("too_large")
        scale = max(1, max(PICTURE_SIDES) // longest + 1)
        pictures += _picture(page.render(scale=scale, grayscale=True).to_pil())
    return [], pictures


def read_image(data: bytes) -> list[tuple[int, int, bytes]]:
    from PIL import Image, ImageOps, UnidentifiedImageError

    warnings.simplefilter("error", Image.DecompressionBombWarning)
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        with Image.open(io.BytesIO(data), formats=("JPEG", "PNG")) as image:
            if image.width * image.height > MAX_PIXELS:
                raise Refused("too_large")
            # Only the brightness counts. A JPEG is unpacked without its colours and a very large one smaller,
            # which takes 12 MB for a photo of 12 megapixels instead of 100.
            image.draft("L", (max(PICTURE_SIDES),) * 2)
            # Phones store the picture as the sensor saw it and note the rotation beside it.
            return _picture(ImageOps.exif_transpose(image))
    except (Image.DecompressionBombWarning, Image.DecompressionBombError):
        raise Refused("too_large") from None
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise Refused("unsupported_type") from None


def main() -> None:
    _limit_resources()
    data = sys.stdin.buffer.read()
    words: list[list[Any]] = []
    pictures: list[tuple[int, int, bytes]] = []
    code = None
    try:
        if sys.argv[1] == "pdf":
            words, pictures = read_pdf(data)
        elif sys.argv[1] == "long_pdf":
            words, pictures = read_pdf(data, LONG_PAGES, LONG_WORDS)
        else:
            pictures = read_image(data)
    except Refused as refusal:
        code = str(refusal)
    header = {"code": code, "words": words, "pictures": [[w, h] for w, h, _ in pictures]}
    sys.stdout.buffer.write(json.dumps(header).encode() + b"\n")
    for _, _, pixels in pictures:
        sys.stdout.buffer.write(pixels)


if __name__ == "__main__":
    main()
