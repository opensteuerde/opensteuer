"""Loads the sources of the law library into ~/.cache/opensteuer-law, politely and only what is missing.

Usage: uv run python scripts/law_library/fetch.py [--again]

One request at a time with a pause. Of a handbook page only the article is kept, without the menus around it.
`--again` asks for everything once more, for a new edition. What is read from where stands in sources.yaml.
"""

from __future__ import annotations

import argparse
import gzip
import html
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home().joinpath(".cache")), "opensteuer-law")
AGENT = "Mozilla/5.0 (compatible; law-library-import/1.0)"
PAUSE_SECONDS = 1


def sources() -> dict[str, Any]:
    return yaml.safe_load(HERE.joinpath("sources.yaml").read_text(encoding="utf-8"))


def kept(url: str) -> Path:
    return CACHE.joinpath(*url.removeprefix("https://").split("/")).with_name(url.rsplit("/", 1)[1] + ".gz")


def read(url: str) -> bytes:
    """A page from the cache. Its date is the day it was loaded."""
    return gzip.decompress(kept(url).read_bytes())


def _asked(url: str) -> str:
    """The pages of the court have no file name; "index.html" is only the name in the cache."""
    return url.removesuffix("index.html") if "/entscheidungen-online/" in url else url


def load(url: str, again: bool, pause: int = PAUSE_SECONDS) -> bytes:
    target = kept(url)
    if target.is_file() and not again:
        return read(url)
    request = urllib.request.Request(_asked(url), headers={"User-Agent": AGENT, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(request, timeout=120) as answer:
        content = answer.read()
        if answer.headers.get("Content-Encoding") == "gzip":
            content = gzip.decompress(content)
    time.sleep(pause)
    if url.endswith(".html"):
        content = article(content, url)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(gzip.compress(content, 9, mtime=0))
    return content


def article(page: bytes, url: str) -> bytes:
    if url.endswith("/home.html"):
        # Of the start page only the addresses are needed, with their headings.
        links = re.findall(r'href="([^"#]+/inhalt\.html)"[^>]*>(.*?)</a>', page.decode(), re.S)
        headings: dict[str, str] = {}
        for path, heading in links:
            plain = html.unescape(re.sub(r"<[^>]+>", "", heading)).replace("\u00ad", "")
            headings.setdefault(path, " ".join(plain.split()))
        return "\n".join(f"{path}\t{heading}" for path, heading in headings.items()).encode()
    if "/entscheidungen-online/" in url:
        start = page.find(b'<div class="m-article__header">')
        end = page.find(b">Tenor</h2>", start)
        if start < 0 or end < 0:
            raise ValueError(f"{url} is not built as before")
        return page[start:end]
    start = page.find(b'<div class="article-wrapper')
    end = page.find(b"</main>", start)
    if start < 0 or end < 0:
        raise ValueError(f"{url} is not built as before")
    return page[start:end]


def handbook_pages(book: dict[str, Any], year: int, again: bool = False) -> dict[str, str]:
    """Section of the law -> address, in the order of the handbook."""
    home = load(f"{book['base']}{book['path']}/{year}/home.html", again).decode()
    found = re.findall(rf"^({book['path']}/{year}/\S*/Paragraf-(\d+[a-z]*)/inhalt\.html)\t", home, re.M)
    pages = {
        number: book["base"] + path
        for path, number in found
        if not re.search("nhang|Einfuehrungsgesetz", path)
    }
    if book["sections"] == "all":
        return pages
    return {number: pages[number] for number in book["sections"] if number in pages}


def appendix_pages(listed: dict[str, Any], again: bool = False) -> Iterator[tuple[str, str, int, str]]:
    """Kind ("letters" or "laws"), name, year and address."""
    bases = {book["name"]: book for book in listed["handbooks"]}
    for part in listed["appendices"]:
        book = bases[part["book"]]
        for year in part["years"]:
            home = load(f"{book['base']}{book['path']}/{year}/home.html", again).decode()
            pages = [line.split("\t") for line in home.splitlines() if "nhaenge/" in line]
            for kind in ("letters", "laws"):
                for name, heading in part.get(kind, {}).items():
                    # A group and its only member can have the same heading: the innermost one has the text.
                    found = [path for path, title in pages if re.search(heading, title)]
                    for path in found:
                        if not any(other != path and other.startswith(path[:-11]) for other in found):
                            yield kind, name, year, book["base"] + path


def decision_pages(listed: dict[str, Any]) -> dict[str, str]:
    """File number -> address."""
    part = listed["decisions"]
    return {file["number"]: f"{part['base']}{file['id']}/index.html" for file in part["files"]}


def addresses(again: bool) -> list[str]:
    listed = sources()
    statutes = listed["statutes"]
    urls = [f"{statutes['base']}{law['path']}/xml.zip" for law in statutes["laws"]]
    for book in listed["handbooks"]:
        for year in book["years"]:
            urls += handbook_pages(book, year, again).values()
    urls += [url for *_, url in appendix_pages(listed, again)]
    urls += decision_pages(listed).values()
    return list(dict.fromkeys(urls))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--again", action="store_true", help="load everything once more")
    again = parser.parse_args().again
    failed = 0
    urls = addresses(again)
    slow = sources()["decisions"]
    for number, url in enumerate(urls, 1):
        try:
            load(url, again, slow["pause_seconds"] if url.startswith(slow["base"]) else PAUSE_SECONDS)
        except (urllib.error.URLError, ValueError, TimeoutError) as error:
            failed += 1
            print(f"{url}: {error}", file=sys.stderr)
        if number % 100 == 0:
            print(f"{number} of {len(urls)}", flush=True)
    print(f"{len(urls)} sources, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
