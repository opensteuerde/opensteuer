"""What the case would come to with other answers: the normal calculation, nothing is stored."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy.orm import Session
from steuerkern import TaxResult, calculate
from steuerkern.model import Assessment, Fact
from steuerkern.regeln import RegelFehler, RegelJahrFehlt

from opensteuer_app import service
from opensteuer_app.database import AssessmentRow

__all__ = ["changed", "what_if"]


def what_if(session: Session, assessment: AssessmentRow, changes: dict[str, object]) -> TaxResult:
    """The result of the case with `changes` (fact key to value, None takes the answer away).

    Keys and values are checked like answers of the user; an invalid one is a `service.Problem`.
    A changed answer counts alone, whatever other origins have stored for its key. The status of the
    result belongs to it as always: an incomplete or refused case has no balance."""
    case = changed(session, assessment, service.build_assessment(session, assessment), changes)
    try:
        return calculate(case, trace=False)
    except (RegelJahrFehlt, RegelFehler):
        raise service.Problem(422, f"No tax rules for year {assessment.year}") from None


def changed(session: Session, row: AssessmentRow, case: Assessment, changes: dict[str, object]) -> Assessment:
    """The engine input `case` of `row` with other answers."""
    facts = [fact for fact in case.facts if fact.key not in changes]

    def change(key: str, value: object) -> None:
        entry, _ = service.check_key(session, row, key)
        if value is None:
            return
        if not isinstance(value, bool | int | str | Decimal):
            raise service.Problem(422, "An answer is a text, a whole number, an exact decimal or yes or no")
        try:
            normalised = entry.check_value(str(value) if isinstance(value, Decimal) else value)
        except ValueError as error:
            raise service.Problem(422, str(error)) from None
        facts.append(Fact(key=key, value=normalised, origin="user"))

    service.for_each_key(changes.items(), change)
    return case.model_copy(update={"facts": tuple(facts)})
