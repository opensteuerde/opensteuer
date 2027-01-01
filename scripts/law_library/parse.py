"""Turns the pages of the handbooks, the XML of the statutes and the headnotes into plain lines.

The words are never changed. Sentence numbers become superscript digits as in print, so "²Dies gilt nicht" is
sentence 2. What is left out: menus, file plan numbers and, in the law, the footnotes of the editors.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from html.parser import HTMLParser
from xml.etree import ElementTree

SUPERSCRIPT = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
VOID = {"br", "img", "hr", "col", "input", "meta", "link"}


@dataclass
class Node:
    tag: str
    attributes: dict[str, str] = field(default_factory=dict)
    children: list[Node | str] = field(default_factory=list)

    @property
    def classes(self) -> set[str]:
        return set(self.attributes.get("class", "").split())

    def nodes(self) -> list[Node]:
        return [child for child in self.children if isinstance(child, Node)]

    def find(self, tag: str = "", name: str = "") -> list[Node]:
        found = []
        for child in self.nodes():
            if (not tag or child.tag == tag) and (not name or name in child.classes):
                found.append(child)
            found += child.find(tag, name)
        return found

    def text(self) -> str:
        return " ".join("".join(c if isinstance(c, str) else c.text() for c in self.children).split())


class _Builder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self._open = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = Node(tag, {name: value or "" for name, value in attrs})
        self._open[-1].children.append(node)
        if tag not in VOID:
            self._open.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._open[-1].children.append(Node(tag, {name: value or "" for name, value in attrs}))

    def handle_endtag(self, tag: str) -> None:
        for depth in range(len(self._open) - 1, 0, -1):
            if self._open[depth].tag == tag:
                del self._open[depth:]
                return

    def handle_data(self, data: str) -> None:
        self._open[-1].children.append(data)


def tree(page: str) -> Node:
    builder = _Builder()
    builder.feed(page)
    return builder.root


@dataclass
class Line:
    """`level` 0 is a paragraph, 1 a number, 2 a letter, 3 a double letter; a heading has level -1."""

    level: int
    label: str
    text: str
    # Footnotes this line refers to.
    notes: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        return f"{self.label} {self.text}".strip()


@dataclass
class Block:
    """A piece of a page: the law itself, a guideline ("R 33.1"), notes ("H 33.1") or a section of the
    EStDV."""

    kind: str
    label: str
    title: str
    lines: list[Line]


def clean(text: str) -> str:
    text = text.replace("\u00ad", "").replace("\u2011", "-").replace("\u200b", "")
    text = re.sub(r"[ \t\r\n\u00a0\u2009\u202f]+", " ", text)
    return re.sub(r" ([,;.:)])", r"\1", text).strip()


class _Lines:
    def __init__(self, footnotes: dict[str, str] | None = None, margins: bool = False) -> None:
        self.lines: list[Line] = []
        # Number to text; empty where they are left out.
        self.footnotes = footnotes or {}
        # The paragraph numbers of letters stand in the margin.
        self.margins = margins
        self._notes: list[str] = []
        self._text = ""
        self._label = ""
        self._level = 0

    def add(self, text: str) -> None:
        self._text += text

    def flush(self) -> None:
        text = clean(self._text)
        # A label waits for its text: between both there can be the start of a table.
        if text:
            self.lines.append(Line(self._level, self._label, text, self._notes))
            self._label = ""
            self._notes = []
        self._text = ""

    def refer(self, note: str) -> None:
        if note in self.footnotes and self.footnotes[note] not in self._notes:
            self._notes.append(self.footnotes[note])

    def start(self, level: int, label: str = "") -> None:
        self.flush()
        self._level = level
        if label:
            self._label = f"{self._label} {label}".strip()

    def heading(self, text: str) -> None:
        self.flush()
        if clean(text):
            self.lines.append(Line(-1, "", clean(text)))


def _letters(number: int) -> str:
    return chr(ord("a") + (number - 1) % 26)


def _list_label(node: Node, number: int, parent: str) -> str:
    classes = node.classes
    if "richtext-list-style-lower-alpha1" in classes:
        return _letters(number) + ")"
    if "richtext-list-style-lower-alpha2" in classes:
        return _letters(number) * 2 + ")"
    if "richtext-list-style-mixed-subcounter" in classes and parent.rstrip(".").isdigit():
        return f"{parent.rstrip('.')}{_letters(number)}."
    return f"{number}."


def _without_references(node: Node) -> str:
    parts = (
        c if isinstance(c, str) else "" if "dropdown" in c.classes else _without_references(c)
        for c in node.children
    )
    return "".join(parts)


def _footnotes(node: Node) -> dict[str, str]:
    found = {}
    for note in node.find("dd"):
        for name in note.classes:
            if name.startswith("footnote-value-"):
                found[name.removeprefix("footnote-value-")] = clean(note.text())
    return found


def _rows(table: Node) -> Iterator[Node]:
    """The rows of this table, not those of tables inside its cells."""
    for child in table.nodes():
        if child.tag == "tr":
            yield child
        elif child.tag in ("tbody", "thead", "tfoot"):
            yield from _rows(child)


def _layout(table: Node) -> bool:
    """A table that only indents a text, as opposed to one with values."""
    return all(sum(1 for cell in row.nodes() if cell.text()) <= 1 for row in _rows(table))


def _cell(node: Node, out: _Lines) -> str:
    inside = _Lines(out.footnotes, out.margins)
    _render(node, inside)
    inside.flush()
    return " ".join(str(line) for line in inside.lines)


def _render(node: Node, out: _Lines, level: int = 0, parent: str = "") -> None:
    for child in node.children:
        if isinstance(child, str):
            out.add(child)
            continue
        classes = child.classes
        for reference in (
            child.find("a", "richtext-footnote-ref")
            if "dropdown" in classes or "richtext-margin-label" in classes
            else []
        ):
            out.refer(reference.attributes.get("data-ref", ""))
        if child.tag in ("script", "style", "aside") or classes & {"dropdown", "toc-toggle"}:
            continue
        if out.margins and "richtext-margin-label" in classes:
            number = clean(" ".join(n.text() for n in child.find("span", "richtext-margin-number")))
            if re.fullmatch(r"\d+[a-z]*(\.\d+)*", number):
                out.start(level, f"Rz. {number}")
        if classes & {"richtext-margin-label", "richtext-file-plan-number"}:
            continue
        if "richtext-phrase-number" in classes:
            out.add(" " + child.text().translate(SUPERSCRIPT))
        elif "richtext-clause-number" in classes:
            out.start(0, f"({child.text()})")
        elif "richtext-reference" in classes:
            # The page draws the sign of a reference with its style sheet.
            if not child.text().startswith(">"):
                out.add(">")
            _render(child, out, level, parent)
        elif child.tag == "br":
            out.add(" ")
        elif child.tag in ("h1", "h2", "h3", "h4", "h5", "h6") or "editor-heading" in classes:
            out.heading(_without_references(child))
        elif child.tag == "ol":
            first = int(child.attributes.get("start") or 1)
            for number, item in enumerate((n for n in child.nodes() if n.tag == "li"), first):
                label = _list_label(child, number, parent)
                out.start(level + 1, label)
                _render(item, out, level + 1, label)
            out.start(level)
        elif child.tag == "ul":
            for item in child.nodes():
                out.start(level + 1, "\u2013")
                _render(item, out, level + 1)
            out.start(level)
        elif child.tag == "table" and not _layout(child):
            out.start(level)
            for row in _rows(child):
                cells = [(cell, _cell(cell, out)) for cell in row.nodes() if cell.tag in ("td", "th")]
                cells = [(cell, text) for cell, text in cells if text]
                if len(cells) == 2 and re.fullmatch(r"\d+[a-z]*\.|[a-z]{1,2}\)", cells[0][1]):
                    # A numbered list set as a table.
                    out.start(level + 1, cells[0][1])
                    _render(cells[1][0], out, level + 1, cells[0][1])
                    continue
                out.start(level)
                out.add(" | ".join(text for _, text in cells))
            out.start(level)
        elif child.tag in ("p", "td", "table", "blockquote") or "subheadline" in classes:
            out.flush()
            _render(child, out, level, parent)
            out.flush()
        else:
            _render(child, out, level, parent)


def _plain_lines(node: Node, footnotes: bool, margins: bool = False) -> list[Line]:
    out = _Lines(_footnotes(node) if footnotes else None, margins)
    _render(node, out)
    out.flush()
    return out.lines


def _take_boxes(node: Node, boxes: list[Node]) -> None:
    """Takes the guidelines and notes out of the text of the law around them."""
    for child in node.nodes():
        if "toc-container" in child.classes:
            boxes.append(child)
            node.children.remove(child)
        else:
            _take_boxes(child, boxes)


def handbook_page(page: str) -> tuple[str, str, list[Block]]:
    """Number and heading of the section, then its blocks: the law first."""
    root = tree(page)
    head = root.find("h1")[0]
    number = next((n.text() for n in head.find("span", "paragraph-nr")), "")
    title = clean(head.text()).removeprefix(clean(number)).strip()
    boxes: list[Node] = []
    body = root.find("div", "article-text")[0]
    _take_boxes(body, boxes)
    law = [
        line
        for line in _plain_lines(body, False)
        if not re.fullmatch(r"§§? ?\d+[a-z]*( .*\.\.\.)?", line.text)
    ]
    blocks = [Block("law", number, title, law)]
    while boxes:
        box = boxes.pop(0)
        inner: list[Node] = []
        _take_boxes(box, inner)
        boxes = inner + boxes
        label = next((clean(n.text()) for n in box.find("span", "richtext-margin-number")), "")
        heads = [n for n in box.find("h3", "toc-subheadline")]
        content = box.find("div", "toc")
        if not content:
            continue
        kind = "law" if "law" in box.classes else "hint" if label.startswith("H") else "guideline"
        heading = clean(" ".join(n.text() for n in heads))
        lines = [line for node in content for line in _plain_lines(node, kind != "law")]
        if lines:
            blocks.append(Block(kind, label, heading, lines))
    return number, title, blocks


@dataclass
class Appendix:
    title: str
    # "BMF vom 09.11.2016 (BStBl I S. 1213)", empty for a law.
    origin: str
    # Years in which the letter was written or changed.
    written: set[int]
    lines: list[Line]


def appendix_page(page: str) -> Appendix:
    root = tree(page)
    head = clean(root.find("div", "article-header")[0].text())
    origin = re.search(r"(BMF |Länder .*?)?\bvom (\d\d\.\d\d\.\d{4}) ?\(BStBl", head)
    # What follows in the heading is the letter itself, so only the changes named right behind the date count.
    change = r"(?:BMF )?vom \d\d\.\d\d\.(\d{4}) ?\(BStBl"
    dates = {int(year) for year in re.findall(change, head.split(" Im Einvernehmen")[0])}
    body = root.find("div", "article-text")[0]
    _take_boxes(body, [])
    title = clean(_without_references(root.find("h1")[0]))
    kind = "Erlass der Länder" if origin and (origin[1] or "").startswith("Länder") else "BMF-Schreiben"
    return Appendix(
        title,
        f"{kind} vom {origin[2]}" if origin else "",
        dates,
        _plain_lines(body, True, True),
    )


def sections_of(lines: list[Line]) -> Iterator[tuple[str, str, list[Line]]]:
    """A whole law on one page: number, heading and lines of each section."""
    number = title = ""
    found: list[Line] = []
    for line in [*lines, Line(-1, "", "§ 0")]:
        head = (
            re.match(r"§ ?(\d+[a-z]*)\b(?!\s*(?:Abs|bis|und|,))\s*(.*)", line.text)
            if line.level < 0
            else None
        )
        if head:
            if number and found:
                yield number, title, found
            number, title, found = head[1], head[2], []
        elif number:
            found.append(line)


# -- statutes -----------------------------------------------------------------------------------------------


@dataclass
class Norm:
    number: str
    title: str
    lines: list[Line]
    notes: str


@dataclass
class Statute:
    built: str
    status: list[str]
    norms: list[Norm]


def _xml(node: ElementTree.Element, out: _Lines, level: int) -> None:
    def tail(child: ElementTree.Element) -> None:
        out.add(child.tail or "")

    out.add(node.text or "")
    for child in node:
        tag = child.tag
        if tag == "SUP" and child.get("class", child.get("Class")) == "Rec":
            out.add(" " + (child.text or "").translate(SUPERSCRIPT))
        elif tag == "DL":
            label = ""
            for item in child:
                if item.tag == "DT":
                    label = clean("".join(item.itertext()))
                else:
                    out.start(level + 1, label or "\u2013")
                    _xml(item, out, level + 1)
            out.start(level)
        elif tag in ("P", "LA", "Title"):
            out.flush()
            _xml(child, out, level)
            out.flush()
        elif tag == "table":
            for row in child.iter("row"):
                cells = []
                for entry in row.iter("entry"):
                    inside = _Lines()
                    _xml(entry, inside, 0)
                    inside.flush()
                    cells.append(" ".join(map(str, inside.lines)))
                out.start(level)
                out.add(" | ".join(cell for cell in cells if cell))
            out.start(level)
        elif tag in ("BR", "SP"):
            out.add(" ")
            _xml(child, out, level)
        elif tag in ("FnR", "Footnotes"):
            pass
        else:
            _xml(child, out, level)
        tail(child)


def statute(content: bytes) -> Statute:
    root = ElementTree.fromstring(content)
    norms = []
    first = root.find("norm/metadaten")
    assert first is not None
    status = [clean(node.text or "") for node in first.iter("standkommentar")]
    for norm in root.iter("norm"):
        number = clean(norm.findtext("metadaten/enbez") or "")
        text = norm.find("textdaten/text/Content")
        if not number.startswith("§") or text is None:
            continue
        out = _Lines()
        _xml(text, out, 0)
        out.flush()
        lines = []
        for line in out.lines:
            clause = re.match(r"\((\d+[a-z]*)\) ?", line.text) if line.level == 0 else None
            lines.append(Line(0, clause[0].strip(), line.text[clause.end() :]) if clause else line)
        title = norm.find("metadaten/titel")
        notes = norm.find("textdaten/fussnoten")
        norms.append(
            Norm(
                number,
                clean("".join(title.itertext())) if title is not None else "",
                lines,
                clean(" ".join(notes.itertext())) if notes is not None else "",
            )
        )
    return Statute(root.get("builddate", ""), status, norms)


def headnotes(page: str) -> tuple[str, str, list[str]]:
    """Kind, date and file number in one line, the subject, and the official headnotes."""
    root = tree(page)
    head = clean(root.find("h1")[0].text())
    intro = root.find("div", "m-article__intro")
    found = root.find("div", "m-decisions")
    titles = [n.text() for n in root.find("h2")]
    if not found or not any(title.startswith("Leits") for title in titles):
        raise ValueError(f"{head} has no headnotes")
    paragraphs = [clean(p.text()) for p in found[0].find("p")]
    return head, clean(intro[0].text()) if intro else "", [p for p in paragraphs if p]


def dropped(line: Line) -> bool:
    """One edition lists the numbers that no longer exist, the other leaves them out."""
    return bool(re.fullmatch(r"\W*(weggefallen|aufgehoben|unbesetzt)?\W*", line.text))


def same(lines: list[Line]) -> str:
    """For comparing two editions: without the differences of typesetting."""
    text = "".join(str(line) for line in lines if not dropped(line)).lower()
    text = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹]+", "", text).replace("prozent", "%").replace("euro", "€").replace("eur", "€")
    text = re.sub(r"(?<=\d)[. ](?=\d{3})", "", text)
    text = re.sub(r"[^\w%€§]", "", text)
    return text.replace("_", "")
