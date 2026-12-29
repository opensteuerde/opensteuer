"""What washing work clothes at home costs (docs/app/e5a-picture-walls.md).

The courts accept an estimate with the data of the consumer associations; nothing is stored here.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field
from steuerkern.geld import kaufmaennisch_cent
from steuerkern.parameters import load_parameters

from opensteuer_app import service

__all__ = ["create_router"]

_WASH = {"boil": "boil_wash", "colour": "colour_wash", "easy": "easy_care_wash"}
_DRYER = {"vented": "vented_dryer", "condenser": "condenser_dryer"}


class LaundryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    year: int
    loads_per_week: Annotated[int, Field(ge=1, le=7)]
    fill: Literal["few", "half", "full"]
    wash: Literal["boil", "colour", "easy"] = "colour"
    dryer: Literal["none", "vented", "condenser"] = "none"
    ironing: bool = False
    weeks: Annotated[int, Field(ge=1, le=52)]
    household: Annotated[int, Field(ge=1, le=4)]


def create_router() -> APIRouter:
    router = APIRouter(prefix="/laundry")

    @router.post("")
    def laundry(body: LaundryIn) -> dict[str, Any]:
        """Kilograms of the year times the cost of each kilogram; nothing is stored."""
        service.catalogue_of(body.year)
        rules = load_parameters(body.year)

        def number(name: str) -> Decimal:
            value = rules.get(f"laundry.{name}").value
            found = value[str(body.household)] if isinstance(value, dict) else value
            assert isinstance(found, Decimal)
            return found

        parts = [_WASH[body.wash]]
        if body.dryer != "none":
            parts.append(_DRYER[body.dryer])
        if body.ironing:
            parts.append("ironing")
        kilograms = number(f"load_{body.fill}") * body.loads_per_week * body.weeks
        per_kilogram = sum((number(part) for part in parts), Decimal(0))
        return {
            "kilograms": f"{kilograms.normalize():f}",
            "per_kilogram": str(per_kilogram),
            "amount": str(kaufmaennisch_cent("§ 162 AO").anwenden(kilograms * per_kilogram)),
        }

    return router
