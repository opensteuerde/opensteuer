"""Uploaded documents: a wage certificate is read on this machine and answered as proposals, never stored.

`POST /documents/wage-certificate` takes the raw bytes of a PDF or a photo. The file goes through a child
process with limits (document_worker.py), photos and scans through a local `tesseract` as well, both by
stdin and stdout only. Errors are 422 with one stable code as `detail`; neither the file nor its text is
logged. What the lines mean is in wage_certificate.py.

`POST /documents/wage-certificate/words` takes the words of a picture that the app has read on the device
(native/, docs/app/e6-native-app.md). They pass the same checks as those of `tesseract`.
"""

from __future__ import annotations

import csv
import io
import json
import os
import shutil
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from itertools import cycle
from typing import Annotated, Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from opensteuer_app import service
from opensteuer_app.document_worker import MAX_PAGES, MAX_WORD_LENGTH, MAX_WORDS
from opensteuer_app.wage_certificate import Word, read_certificate

__all__ = ["BUSY", "create_router", "extract_words", "read_body", "run_worker"]

MAX_BYTES = 10 * 1024 * 1024
WORKER_SECONDS = 60
OCR_SECONDS = 60
_TYPES = {"application/pdf": "pdf", "image/jpeg": "image", "image/png": "image"}
_MAGIC = {"application/pdf": b"%PDF-", "image/jpeg": b"\xff\xd8\xff", "image/png": b"\x89PNG\r\n\x1a\n"}
# The PDF header may stand after a few other bytes.
_PDF_HEADER_WITHIN = 1024
# Page segmentation modes of tesseract for the two readings: whole page, and scattered text.
_SEGMENTATIONS = ("3", "11")
# One document at a time: decoding and text recognition need a lot of memory.
BUSY = threading.Lock()

_Edge = Annotated[int, Field(ge=0, le=100_000)]
# Page, left, top, right, bottom, text, confidence from 0 to 100.
_ReadWord = tuple[
    Annotated[int, Field(ge=0, lt=MAX_PAGES)],
    _Edge,
    _Edge,
    _Edge,
    _Edge,
    Annotated[str, Field(min_length=1, max_length=MAX_WORD_LENGTH)],
    Annotated[int, Field(ge=0, le=100)],
]


class ReadWords(BaseModel):
    """What independent readings of the same picture found."""

    readings: Annotated[
        list[Annotated[list[_ReadWord], Field(max_length=MAX_WORDS)]], Field(min_length=2, max_length=4)
    ]


def _refuse(code: str) -> service.Problem:
    return service.Problem(422, code)


def run_worker(kind: str, data: bytes, module: str = "document_worker") -> bytes:
    """Output of the child process, or empty if it failed. Running out of time says nothing about the file."""
    try:
        done = subprocess.run(
            [sys.executable, "-I", "-m", f"opensteuer_app.{module}", kind],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=WORKER_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise _refuse("too_slow") from None
    return done.stdout if done.returncode == 0 else b""


def _run_ocr(picture: bytes, segmentation: str) -> str | None:
    """Words of one PGM picture as TSV of the local tesseract; None if it is not there or failed."""
    program = shutil.which("tesseract")
    if program is None:
        return None
    environment = {**os.environ, "OMP_THREAD_LIMIT": "1"}
    try:
        listed = subprocess.run(
            [program, "--list-langs"], capture_output=True, timeout=OCR_SECONDS, check=False, env=environment
        )
        languages = (listed.stdout + listed.stderr).decode(errors="replace").split()
        language = ["-l", "deu"] if "deu" in languages else []
        done = subprocess.run(
            [program, "stdin", "stdout", *language, "--psm", segmentation, "tsv"],
            input=picture,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=OCR_SECONDS,
            check=False,
            env=environment,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.decode("utf-8", errors="replace") if done.returncode == 0 else None


def _ocr_words(tsv: str, page: int) -> list[Word]:
    words = []
    for row in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        text = (row.get("text") or "").strip()
        if row.get("level") != "5" or not text:
            continue
        left, top, width, height = (int(row[name]) for name in ("left", "top", "width", "height"))
        words.append(Word(page, left, top, left + width, top + height, text, int(Decimal(row["conf"]))))
    return words


def extract_words(kind: str, data: bytes) -> list[list[Word]]:
    """The words of the file. One reading for a text layer, two independent ones for a picture."""
    output = run_worker(kind, data)
    line, separator, pixels = output.partition(b"\n")
    if not separator:
        raise _refuse("unsupported_type")
    header = json.loads(line, parse_float=Decimal)
    if header["code"]:
        raise _refuse(header["code"])
    if header["words"]:
        return [[Word(*word) for word in header["words"]]]
    pictures = []
    for width, height in header["pictures"]:
        pictures.append(b"P5 %d %d 255\n" % (width, height) + pixels[: width * height])
        pixels = pixels[width * height :]
    with ThreadPoolExecutor(max_workers=2) as pool:
        texts = list(pool.map(_run_ocr, pictures, cycle(_SEGMENTATIONS)))
    if not texts or any(text is None for text in texts):
        raise _refuse("no_text")
    # The worker sends two sizes of every page; both readings get the coordinates of the first size.
    readings: list[list[Word]] = [[], []]
    for index, text in enumerate(texts):
        wanted, actual = header["pictures"][index - index % 2][0], header["pictures"][index][0]
        for word in _ocr_words(text or "", index // 2):
            edges = (edge * wanted // actual for edge in (word.x0, word.y0, word.x1, word.y1))
            readings[index % 2].append(Word(word.page, *edges, word.text, word.confidence))
    if not all(readings):
        raise _refuse("no_text")
    return readings


async def read_body(request: Request, limit: int = MAX_BYTES) -> bytes:
    """The request body, given up as soon as it is over the limit."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise _refuse("too_large")
    return bytes(data)


def _read(year: int, kind: str, data: bytes) -> dict[str, Any]:
    with BUSY:
        readings = extract_words(kind, data)
    return _proposals(year, readings)


def _proposals(year: int, readings: list[list[Word]]) -> dict[str, Any]:
    result = read_certificate(service.catalogue_of(year), readings)
    if result is None:
        raise _refuse("not_a_certificate")
    return result


def create_router() -> APIRouter:
    router = APIRouter(prefix="/documents")

    @router.post("/wage-certificate")
    async def wage_certificate(year: int, request: Request) -> dict[str, Any]:
        """Proposals for the questions about one employer; the client shows all of them for confirmation."""
        service.catalogue_of(year)
        content_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
        if content_type not in _TYPES:
            raise _refuse("unsupported_type")
        data = await read_body(request)
        within = _PDF_HEADER_WITHIN if content_type == "application/pdf" else 0
        if _MAGIC[content_type] not in data[: within + len(_MAGIC[content_type])]:
            raise _refuse("unsupported_type")
        return await run_in_threadpool(_read, year, _TYPES[content_type], data)

    @router.post("/wage-certificate/words")
    async def wage_certificate_words(year: int, read: ReadWords) -> dict[str, Any]:
        """The same proposals for a picture whose words were read on the device."""
        service.catalogue_of(year)
        readings = [[Word(*word) for word in words] for words in read.readings]
        if not all(readings):
            raise _refuse("no_text")
        return await run_in_threadpool(_proposals, year, readings)

    return router
