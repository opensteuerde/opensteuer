"""`opensteuer-app mcp-public`: what opensteuer knows about German income tax, for everybody's assistant
(docs/app/e9-assistants.md, "The public server").

Speaks the Model Context Protocol over HTTP. It reads the files of the program and nothing else: no
database, no account, no cookie, nothing is stored, and no log line holds what was asked. Every request
stands alone. What somebody earned or paid has no field here; the return itself is filled in with
`opensteuer-app mcp` at home.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import threading
import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable, Sequence
from datetime import date
from decimal import Decimal
from importlib.metadata import version
from typing import Annotated, Any, Literal

import uvicorn
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send
from steuerkern.geld import kaufmaennisch_cent

from opensteuer_app.assist.guides import matching, source_url, surely
from opensteuer_app.assist.knowledge import Passage, index_of
from opensteuer_app.assist.law import law_passages
from opensteuer_app.assist.worked import commute_row, home_office_row
from opensteuer_app.catalogue import available_years
from opensteuer_app.explanations import value_of
from opensteuer_app.overview import filing_state
from opensteuer_app.refusals import load_refusal_texts

__all__ = ["create_public_app", "create_public_server", "serve"]

INSTRUCTIONS = """\
Checked facts about the German income tax return of an employee, a family, a pensioner or a landlord, for \
the years 2023 to 2026, each with its paragraph and an official link. Texts are in German.

- Use search_tax_help first. search_tax_law gives the official wording; its hits share words with the topic, \
so check whether one answers the question, and say so if none does.
- Send topics, never anything about a person: no names, addresses, tax numbers, amounts from a certificate.
- Take numbers only from these tools, name the year, the paragraph and the link. Never calculate tax.
- This is general information and no tax advice. Do not promise a refund.
- It cannot see or change anybody's return. For that, opensteuer is installed on the person's own computer.
"""

WEBSITE = "https://app.opensteuer.de"
MAX_BODY_BYTES = 16_384
MAX_RESULTS = 5
_CENT = kaufmaennisch_cent("Anzeige")
LICENSE_NOTE = "General information, no tax advice."
# Somebody put something about a person into a topic: an e-mail address, an IBAN, a tax or phone number.
_PERSONAL = re.compile(r"@|\b[A-Z]{2}\d{2}[ \d]{10,}|(?:\d[ ./-]?){8,}", re.IGNORECASE)

Year = Annotated[
    Literal[2023, 2024, 2025, 2026], Field(description="The tax year, the year the money was earned")
]
Words = Annotated[
    str,
    Field(
        min_length=2,
        max_length=80,
        description="A tax topic in a few German words, for example 'Homeoffice' or 'Handwerker Rechnung'. "
        "No personal data.",
    ),
]
Area = Literal[
    "employment", "children", "household", "pensions", "capital", "rental", "burdens", "business", "filing"
]
_AREAS: dict[str, tuple[str, ...]] = {
    "employment": ("employment.",),
    "children": ("children.",),
    "household": ("reductions.",),
    "pensions": ("pensions.", "provisions.", "retirement-savings."),
    "capital": ("capital.", "crypto.", "other-income."),
    "rental": ("rental.",),
    "burdens": ("burdens.", "special-expenses."),
    "business": ("business.",),
    "filing": ("filing.", "procedure.", "tariff."),
}


class Source(BaseModel):
    citation: str | None = Field(description="The paragraph, in German")
    url: str | None = Field(description="The official page")


class Help(BaseModel):
    title: str
    text: str
    source: Source


class HelpFound(BaseModel):
    year: int
    found: list[Help] = Field(description="Empty if nothing fits; then say that you do not know")
    note: str


class Quote(BaseModel):
    title: str
    citation: str
    text: str = Field(description="Verbatim, '[…]' marks a cut; a last line may say why words are missing")
    url: str


class LawFound(BaseModel):
    year: int
    found: list[Quote]
    note: str


class TaxValue(BaseModel):
    name: str
    text: str
    source: Source


class Values(BaseModel):
    year: int
    values: list[TaxValue]


class Places(BaseModel):
    year: int
    found: list[str] = Field(description="What is entered, with form and line, in German")


class Deadlines(BaseModel):
    year: int
    mandatory: date = Field(description="Last day for whoever has to file, without an adviser")
    voluntary: date = Field(description="Last day for whoever files of their own accord")
    mandatory_over: bool
    voluntary_over: bool
    source: Source


class Coverage(BaseModel):
    years: list[int]
    does: list[str]
    cannot: list[str]
    website: str


class Part(BaseModel):
    name: str
    how: str
    amount_eur: Decimal


class WorkCosts(BaseModel):
    year: int
    parts: list[Part]
    total_eur: Decimal
    lump_sum_eur: Decimal = Field(description="Counts anyway, without any receipt")
    above_lump_sum_eur: Decimal = Field(description="Only this part lowers the income further")
    sources: list[Source]
    note: str


def _about_nobody(topic: str) -> str:
    if _PERSONAL.search(topic):
        raise ToolError("Send only the topic, nothing about a person. Nothing was looked up.")
    return topic


def _source(passage: Passage) -> Source:
    return Source(citation=passage.citation, url=passage.url)


# -- the tools ----------------------------------------------------------------------------------------------


def search_tax_help(topic: Words, year: Year) -> HelpFound:
    """Use this for questions about the German income tax return: what counts, what is needed as proof,
    what happens after filing. Gives short checked texts in German with paragraph and official link."""
    words = _about_nobody(topic)
    found = [
        Help(title=g.title, text=g.text, source=Source(citation=g.law, url=g.source))
        for g in matching(words, year)
        # "Hallo" is an answer of the app and not one of these.
        if g.law
    ]
    index = index_of(year).search(words, 8, ["tip", "term", "parameter"])
    found += [
        Help(title=p.title, text=p.body.split("\n")[0] if p.kind == "term" else p.body, source=_source(p))
        for p in surely(words, index, year)
        if p.checked
    ]
    return HelpFound(year=year, found=found[:MAX_RESULTS], note=LICENSE_NOTE)


def search_tax_law(topic: Words, year: Year) -> LawFound:
    """Use this for the official wording: income tax act, fiscal code, guidelines, letters of the
    ministry. The hits share words with the topic and may miss it; quote only what answers the question."""
    return LawFound(
        year=year,
        found=[
            Quote(title=p.title, citation=p.citation or "", text=p.body, url=p.url or "")
            for p in law_passages(_about_nobody(topic), year)
        ],
        note="Official texts, free of copyright (§ 5 UrhG). " + LICENSE_NOTE,
    )


def get_tax_values(year: Year, area: Area) -> Values:
    """Use this for allowances, lump sums, caps and rates of one year, for example the commuting
    allowance or the home office rate. Gives every value of the area with its paragraph."""
    return Values(
        year=year,
        values=[
            TaxValue(name=p.title, text=p.body, source=_source(p))
            for p in index_of(year).passages
            if p.kind == "parameter" and p.checked and p.id.startswith(_AREAS[area])
        ],
    )


def find_form_line(topic: Words, year: Year) -> Places:
    """Use this when somebody asks where a thing is entered: gives form and line of the official German
    income tax forms of that year."""
    words = _about_nobody(topic)
    found = surely(words, index_of(year).search(words, 12, ["form"]), year)
    return Places(year=year, found=[p.title for p in found[:MAX_RESULTS]])


def get_filing_deadlines(year: Year) -> Deadlines:
    """Use this when somebody asks until when the German income tax return of a year has to be or can be
    filed."""
    state = filing_state(year, date.today())
    if state is None:
        raise ToolError("There is no deadline for this year yet.")
    law = "§ 149 Abs. 2, § 169 Abs. 2, § 170 Abs. 2 AO"
    return Deadlines(
        year=year,
        **{k: state[k] for k in ("mandatory", "voluntary", "mandatory_over", "voluntary_over")},
        source=Source(citation=law, url=source_url(law)),
    )


def what_opensteuer_covers() -> Coverage:
    """Use this when somebody asks what the free program opensteuer can do for their return and what it
    cannot."""
    return Coverage(
        years=list(available_years()),
        does=[
            "Fragt in einfacher Sprache und rechnet Erstattung oder Nachzahlung auf dem eigenen Gerät",
            "Lohn, Kinder, Haushalt, Rente, Kapital, Vermietung, kleine Selbstständigkeit und Hofeinkünfte",
            "Zeigt für jede Zahl den Paragrafen und für jede Angabe die Zeile im amtlichen Formular",
            "Schickt nichts an das Finanzamt, abgegeben wird selbst über Mein ELSTER",
        ],
        cannot=sorted({text.title for text in load_refusal_texts().refusals.values()}),
        website=WEBSITE,
    )


def calculate_work_costs(
    year: Year,
    one_way_km: Annotated[int, Field(ge=0, le=500, description="Whole kilometres of one way to work")] = 0,
    days_at_work: Annotated[int, Field(ge=0, le=366, description="Days in the year driven to work")] = 0,
    home_office_days: Annotated[int, Field(ge=0, le=366, description="Days worked at home")] = 0,
    own_car: Annotated[
        bool, Field(description="Driven with an own car; without one the law has a cap")
    ] = True,
) -> WorkCosts:
    """Use this to work out the commuting allowance and the home office lump sum of a year and to see
    whether they exceed the lump sum for employees. Takes only kilometres and days; gives the costs, not
    the refund."""
    if days_at_work + home_office_days > 366:
        raise ToolError("A day counts either as a way to work or as home office; together at most 366.")
    rows, sources = [], []
    if one_way_km and days_at_work:
        rows.append(commute_row(year, Decimal(days_at_work), Decimal(one_way_km), own_car=own_car))
        sources.append("§ 9 Abs. 1 Satz 3 Nr. 4 EStG")
    if home_office_days:
        rows.append(home_office_row(year, Decimal(home_office_days)))
        sources.append("§ 4 Abs. 5 Satz 1 Nr. 6c EStG")
    lump_sum = Decimal(value_of(year, "employment.employee_lump_sum")[0])  # type: ignore[arg-type]
    total = sum((row.amount for row in rows), Decimal(0))
    return WorkCosts(
        year=year,
        parts=[Part(name=row.label, how=row.how, amount_eur=_CENT.anwenden(row.amount)) for row in rows],
        total_eur=_CENT.anwenden(total),
        lump_sum_eur=_CENT.anwenden(lump_sum),
        above_lump_sum_eur=_CENT.anwenden(max(total - lump_sum, Decimal(0))),
        sources=[Source(citation=c, url=source_url(c)) for c in [*sources, "§ 9a Satz 1 Nr. 1 EStG"]],
        note="Other costs for work come on top. Money the employer paid for the way has to be taken off. "
        + LICENSE_NOTE,
    )


_TOOLS: dict[Callable[..., Any], str] = {
    search_tax_help: "Search tax help",
    search_tax_law: "Search the law",
    get_tax_values: "Values of a tax year",
    find_form_line: "Find the form line",
    get_filing_deadlines: "Filing deadlines",
    what_opensteuer_covers: "What opensteuer covers",
    calculate_work_costs: "Commute and home office",
}


def create_public_server() -> MCPServer[Any]:
    server: MCPServer[Any] = MCPServer(
        "opensteuer-knowledge",
        title="opensteuer",
        instructions=INSTRUCTIONS,
        website_url=WEBSITE,
        version=version("opensteuer-app"),
        log_level=None,
    )
    for do, title in _TOOLS.items():
        assert do.__doc__ is not None
        notes = ToolAnnotations(
            title=title,
            read_only_hint=True,
            destructive_hint=False,
            idempotent_hint=True,
            open_world_hint=False,
        )
        description = re.sub(r"\s+", " ", do.__doc__)
        server.tool(title=title, description=description, annotations=notes, structured_output=True)(do)
    return server


# -- HTTP ---------------------------------------------------------------------------------------------------


class _Limits:
    """Requests in the last minute, for one address and for all. Kept in memory and forgotten after a
    minute."""

    def __init__(self, app: ASGIApp, each: int, everybody: int) -> None:
        self._app, self._each, self._everybody = app, each, everybody
        self._calls: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _allows(self, address: str) -> bool:
        now = time.monotonic()
        with self._lock:
            for key in list(self._calls):
                calls = self._calls[key]
                while calls and now - calls[0] >= 60:
                    calls.popleft()
                if not calls:
                    del self._calls[key]
            everybody = sum(map(len, self._calls.values()))
            if len(self._calls[address]) >= self._each or everybody >= self._everybody:
                return False
            self._calls[address].append(now)
            return True

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] != "/health":
            address = scope["client"][0] if scope.get("client") else ""
            if not self._allows(address):
                refused = Response(
                    json.dumps({"error": "too_many_requests"}),
                    429,
                    {"Retry-After": "60"},
                    "application/json",
                )
                await refused(scope, receive, send)
                return
        await self._app(scope, receive, send)


def create_public_app(
    hosts: Sequence[str],
    origins: Sequence[str] = (),
    *,
    each: int = 120,
    everybody: int = 1200,
) -> ASGIApp:
    """`hosts`: names the server is reached under. `origins`: pages whose scripts may call it;
    assistants call it from their servers and send none."""
    server = create_public_server()
    challenge = os.environ.get("OPENSTEUER_OPENAI_CHALLENGE", "")

    async def health(_request: Request) -> Response:
        return PlainTextResponse("ok")

    async def openai_challenge(_request: Request) -> Response:
        # Shows OpenAI that the address is ours; the token is given at the submission.
        return PlainTextResponse(challenge, 200 if challenge else 404)

    add: Callable[..., Callable[[Callable[[Request], Awaitable[Response]]], Any]] = server.custom_route
    add("/health", methods=["GET"])(health)
    add("/.well-known/openai-apps-challenge", methods=["GET"])(openai_challenge)
    app = server.streamable_http_app(
        stateless_http=True,
        json_response=True,
        max_request_body_size=MAX_BODY_BYTES,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[name for host in hosts for name in (host, f"{host}:*")],
            allowed_origins=list(origins),
        ),
    )
    return _Limits(app, each, everybody)


def serve(
    host: str, port: int, hosts: Sequence[str], origins: Sequence[str], *, each: int, everybody: int
) -> None:
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
    # Its messages may repeat what was asked.
    logging.getLogger("mcp").setLevel(logging.CRITICAL)
    app = create_public_app(hosts, origins, each=each, everybody=everybody)
    # No line for a request, address and time are nobody's business. X-Forwarded-For counts only from a proxy
    # named in FORWARDED_ALLOW_IPS.
    uvicorn.run(app, host=host, port=port, access_log=False, limit_concurrency=100, server_header=False)
