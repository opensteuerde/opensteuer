"""German explanations for the refusal codes of the engine (docs/app/refusal-reasons.md).

`catalogue/de/refusals.yaml` has a title, a reason and a next step per code. The English detail of a refusal
goes to the log only; it never leaves through the API.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict
from steuerkern.engine import Refusal
from steuerkern.yaml_loader import load_file

from opensteuer_app.catalogue import Catalogue
from opensteuer_app.rule_data import current, per_data_set

__all__ = ["RefusalText", "RefusalTexts", "load_refusal_texts", "refusal_view", "refusal_views"]

_log = logging.getLogger(__name__)


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RefusalText(_Model):
    # `entries`: the person can correct the answers; `not_covered`: the case cannot be computed yet.
    kind: Literal["entries", "not_covered"]
    title: str
    text: str
    action: str


class RefusalTexts(_Model):
    fallback: RefusalText
    refusals: dict[str, RefusalText]


@per_data_set
def load_refusal_texts() -> RefusalTexts:
    return RefusalTexts(**load_file(current().catalogue.joinpath("de", "refusals.yaml")))


def refusal_view(catalogue: Catalogue, refusal: Refusal) -> dict[str, Any]:
    """What the web app shows for one refusal."""
    texts = load_refusal_texts()
    text = texts.refusals.get(refusal.code)
    if text is None:
        _log.error("No German text for the refusal %s", refusal.code)
        text = texts.fallback
    found = catalogue.match(refusal.fact) if refusal.fact else None
    ids = found.groups if found else {}
    return {
        "code": refusal.code,
        **text.model_dump(),
        # Only keys with a question, so that a link always has a target.
        "key": refusal.fact if found else None,
        "entity": ids.get("source") or ids.get("child") or ids.get("taxpayer") or refusal.entity,
        "item": int(ids["n"]) if "n" in ids else None,
    }


def refusal_views(catalogue: Catalogue, refusals: Iterable[Refusal]) -> list[dict[str, Any]]:
    """All refusals of a result, each once; the English details go to the log."""
    views: list[dict[str, Any]] = []
    for refusal in refusals:
        _log.info("Refused: %s (%s)", refusal.code, refusal.detail)
        view = refusal_view(catalogue, refusal)
        if view not in views:
            views.append(view)
    return views
