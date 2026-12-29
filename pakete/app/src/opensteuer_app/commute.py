"""Help with the way to work: the shortest road between two addresses, and the days in a year.

The distance needs two services based on OpenStreetMap (docs/app/e4b-commute-helper.md): one finds the
addresses (Nominatim), one the road (Valhalla). Their base URLs come from the environment only; an empty value
switches the distance off. The addresses leave this machine with `POST /commute/distance` and at no other
time. They are never logged and never part of an error; the answers are kept in memory only.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from opensteuer_app import service
from opensteuer_app.working_days import STATES, working_days

__all__ = ["create_router"]

_log = logging.getLogger(__name__)
# These loggers would write every requested URL, which contains the address.
for _name in ("httpx", "httpcore"):
    logging.getLogger(_name).setLevel(logging.WARNING)

TIMEOUT_SECONDS = 10
# A whole answer has to arrive within this time, however slowly it trickles in.
DEADLINE_SECONDS = 20
MAX_ANSWER_BYTES = 1024 * 1024
# https://operations.osmfoundation.org/policies/nominatim/: one request a second, a name for the application.
PAUSE_SECONDS = 1
USER_AGENT = "opensteuer"
MAX_CACHED = 200
MAX_PLACES = 5
# Two entries of the map with the same address this close are the same house (degrees, about 500 m).
_SAME_PLACE = Decimal("0.005")
_POSTCODE = re.compile(r"(?<!\d)\d{5}(?!\d)")
_STREET_KEYS = ("road", "square", "pedestrian", "footway", "path", "residential")
_TOWN_KEYS = ("city", "town", "village", "municipality", "hamlet")
_DISTRICT_KEYS = ("suburb", "city_district", "village", "hamlet", "neighbourhood")


@dataclass(frozen=True)
class Place:
    name: str
    latitude: Decimal
    longitude: Decimal
    postcode: str
    state: str | None
    district: str


class _Unavailable(Exception):
    """The service is switched off, unreachable, or answered something unexpected."""


class _NoRoute(Exception):
    """The routing service knows no road between the places."""


class _Service:
    """One configured service: paced, limited in time and size, and remembered in memory."""

    def __init__(self, variable: str, default: str) -> None:
        self._variable, self._default = variable, default
        self._lock = threading.Lock()
        self._next = 0
        self._known: OrderedDict[Any, Any] = OrderedDict()

    def url(self) -> str | None:
        base = os.environ.get(self._variable, self._default).strip().rstrip("/")
        parts = urlsplit(base)
        return base if parts.scheme in ("http", "https") and parts.netloc else None

    def cached(self, key: Any, ask: Callable[[], Any]) -> Any:
        """One question at a time, so that the pause holds and nothing is asked twice."""
        with self._lock:
            if key not in self._known:
                self._known[key] = ask()
                if len(self._known) > MAX_CACHED:
                    self._known.popitem(last=False)
            return self._known[key]

    def ask(self, method: str, path: str, **content: Any) -> Any:
        base = self.url()
        if base is None:
            raise _Unavailable
        if time.monotonic_ns() < self._next:
            time.sleep(PAUSE_SECONDS)
        try:
            return self._answer(method, base + path, content)
        except (httpx.HTTPError, httpx.InvalidURL, ValueError, RecursionError) as error:
            # Only the type: the message can repeat the URL and with it the address.
            _log.warning("Request to %s failed (%s)", self._variable, type(error).__name__)
            raise _Unavailable from None
        finally:
            self._next = time.monotonic_ns() + PAUSE_SECONDS * 1_000_000_000

    def _answer(self, method: str, url: str, content: dict[str, Any]) -> Any:
        until = time.monotonic_ns() + DEADLINE_SECONDS * 1_000_000_000
        headers = {"User-Agent": USER_AGENT, "Accept-Language": "de"}
        with httpx.stream(method, url, headers=headers, timeout=TIMEOUT_SECONDS, **content) as response:
            data = bytearray()
            for chunk in response.iter_bytes():
                data += chunk
                if len(data) > MAX_ANSWER_BYTES or time.monotonic_ns() > until:
                    raise _Unavailable
            # The routing service answers 400 if there is no road.
            if response.status_code == 400 and method == "POST":
                raise _NoRoute
            response.raise_for_status()
        return json.loads(data, parse_float=Decimal)


def _place(item: dict[str, Any]) -> Place | None:
    """A house or street from the answer; None for a whole town, whose middle would be a wrong start."""
    address = item["address"]

    def first(keys: tuple[str, ...]) -> str:
        return next((str(address[key]) for key in keys if address.get(key)), "")

    street, number, town = first(_STREET_KEYS), str(address.get("house_number", "")), first(_TOWN_KEYS)
    postcode = str(address.get("postcode", ""))
    if not (street or number) or not town:
        return None
    house = " ".join(part for part in (street or town, number) if part)
    state = str(address.get("ISO3166-2-lvl4", "")).removeprefix("DE-")
    return Place(
        name=f"{house}, {f'{postcode} {town}'.strip()}",
        latitude=Decimal(str(item["lat"])),
        longitude=Decimal(str(item["lon"])),
        postcode=postcode,
        state=state if state in STATES else None,
        district=first(_DISTRICT_KEYS),
    )


def _different(places: list[Place]) -> list[Place]:
    """Without second entries for the same house; equal names far apart get their district."""
    kept: list[Place] = []
    for place in places:
        if not any(
            known.name == place.name
            and abs(known.latitude - place.latitude) < _SAME_PLACE
            and abs(known.longitude - place.longitude) < _SAME_PLACE
            for known in kept
        ):
            kept.append(place)
    names = [place.name for place in kept]
    return [
        replace(place, name=f"{place.name} ({place.district})")
        if names.count(place.name) > 1 and place.district
        else place
        for place in kept
    ]


class DistanceIn(BaseModel):
    """Two addresses as one line each. `home_choice` and `work_choice` pick one of several places found."""

    model_config = ConfigDict(extra="forbid")

    home: Annotated[str, Field(min_length=1, max_length=service.MAX_ADDRESS)]
    work: Annotated[str, Field(min_length=1, max_length=service.MAX_ADDRESS)]
    home_choice: Annotated[int, Field(ge=0, lt=MAX_PLACES)] | None = None
    work_choice: Annotated[int, Field(ge=0, lt=MAX_PLACES)] | None = None


class DaysIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    year: int
    state: str
    days_per_week: Annotated[int, Field(ge=1, le=6)]
    home_per_week: Annotated[int, Field(ge=0, le=6)] = 0
    first_month: Annotated[int, Field(ge=1, le=12)] = 1
    last_month: Annotated[int, Field(ge=1, le=12)] = 12
    vacation: Annotated[int, Field(ge=0, le=366)] = 0
    sick: Annotated[int, Field(ge=0, le=366)] = 0


def create_router() -> APIRouter:
    router = APIRouter(prefix="/commute")
    geocoder = _Service("OPENSTEUER_GEOCODER_URL", "https://nominatim.openstreetmap.org")
    roads = _Service("OPENSTEUER_ROUTER_URL", "https://valhalla1.openstreetmap.de")

    def find(text: str) -> tuple[list[Place], int | None]:
        """The places for an address, and the one that is meant if there is no doubt."""
        wanted = " ".join(text.split())

        def ask() -> list[Place]:
            query = {
                "format": "jsonv2",
                "countrycodes": "de",
                "addressdetails": "1",
                "limit": str(MAX_PLACES),
                "q": wanted,
            }
            found = geocoder.ask("GET", "/search", params=query)
            try:
                return [place for item in found if (place := _place(item)) is not None]
            except (AttributeError, KeyError, TypeError, InvalidOperation):
                raise _Unavailable from None

        places = geocoder.cached(wanted.casefold(), ask)
        # The search also answers with the same street in a neighbouring postcode, sometimes first.
        given = _POSTCODE.findall(wanted)
        exact = [place for place in places if place.postcode in given]
        places = _different(exact or places)
        return places, 0 if len(places) == 1 and (exact or not given) else None

    def distance_of(start: Place, end: Place) -> int:
        """Full kilometres of the shortest road (§ 9 Abs. 1 Satz 3 Nr. 4 Satz 3 und 5 EStG)."""
        points = [
            {"lat": str(place.latitude), "lon": str(place.longitude), "type": "break"}
            for place in (start, end)
        ]
        request = {
            "locations": points,
            "costing": "auto",
            "costing_options": {"auto": {"shortest": True}},
            "units": "kilometers",
            "directions_type": "none",
        }

        def ask() -> int:
            answer = roads.ask("POST", "/route", json=request)
            try:
                return int(Decimal(answer["trip"]["summary"]["length"]))
            except (KeyError, TypeError, ValueError, InvalidOperation):
                raise _Unavailable from None

        return roads.cached(tuple(tuple(point.values()) for point in points), ask)

    @router.get("/status")
    def status() -> dict[str, bool]:
        return {"distance": geocoder.url() is not None and roads.url() is not None}

    @router.post("/distance")
    def distance(body: DistanceIn) -> dict[str, Any]:
        """The kilometres, or the places to choose from. Errors carry one stable code as `detail`."""
        if not status()["distance"]:
            raise service.Problem(404, "off")
        answer: dict[str, Any] = {"km": None, "state": None}
        ends = []
        try:
            for name, text, choice in (
                ("home", body.home, body.home_choice),
                ("work", body.work, body.work_choice),
            ):
                places, chosen = find(text)
                if not places:
                    raise service.Problem(422, f"{name}_not_found")
                chosen = choice if choice is not None and choice < len(places) else chosen
                answer[name] = {"places": [place.name for place in places], "chosen": chosen}
                ends.append(None if chosen is None else places[chosen])
            start, end = ends
            if end is not None:
                answer["state"] = end.state
            if start is not None and end is not None:
                answer["km"] = distance_of(start, end)
        except _Unavailable:
            raise service.Problem(503, "unavailable") from None
        except _NoRoute:
            raise service.Problem(422, "no_route") from None
        return answer

    @router.post("/days")
    def days(body: DaysIn) -> dict[str, int]:
        """A proposal for the days on the way to work and at home; nothing is stored."""
        service.catalogue_of(body.year)
        try:
            found = working_days(**body.model_dump())
        except ValueError as error:
            raise service.Problem(422, str(error)) from None
        return {
            "workdays": found.workdays,
            "commuting_days": found.commuting_days,
            "home_office_days": found.home_office_days,
        }

    return router
