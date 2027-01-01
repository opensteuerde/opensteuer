"""Whether somebody has to file, for every screen that says so (docs/app/e5d-filing.md).

The law is the node `filing_duty` of the core. Everything that says "you must" or "you need not" asks here."""

from __future__ import annotations

from typing import Any

from steuerkern.engine import Engine, Status

__all__ = ["UNKNOWN", "duty"]

# Before there is anything to calculate.
UNKNOWN: dict[str, Any] = {"state": "unknown", "reasons": [], "missing": [], "doubt": None}

_STATES = {"must": "must", "voluntary": "need_not", "unknown": "unknown"}


def duty(engine: Engine) -> dict[str, Any]:
    """Whether the answers so far oblige to file: `must`, `need_not` or `unknown`.

    `reasons`: the sections that oblige. Only with `unknown`: `missing` has the keys of the answers that are
    still needed, `doubt` says what the law leaves open (`abroad`, `separate`, `no_wage_tax`) or `refused` for
    a case the core does not calculate. Only `need_not` may be told as "you need not file"; a request by the
    tax office (§ 149 Abs. 1 Satz 2 AO) obliges all the same and cannot be known here."""
    if not engine.assessment.taxpayer_ids():
        return dict(UNKNOWN)
    found = engine.value("filing_duty")
    if found.status > Status.PLACEHOLDER:
        refused = found.status == Status.UNSUPPORTED
        return {**UNKNOWN, "missing": list(found.missing), "doubt": "refused" if refused else None}
    return {
        "state": _STATES[found.value.state],
        "reasons": list(found.value.reasons),
        "missing": [],
        "doubt": found.value.doubt,
    }
