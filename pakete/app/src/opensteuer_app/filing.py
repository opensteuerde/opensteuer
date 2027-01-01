"""From the finished calculation to the tax office (docs/app/e5d-filing.md).

What this case needs for the way online or on paper, the PDF with all lines, and what happens after sending:
the result is frozen, the notice of the tax office is compared with it. Nothing is sent from here.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from functools import cache
from importlib.resources import files
from typing import Any, Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session
from steuerkern.engine import Engine, Status
from steuerkern.regeln import RegelFehler, regelverzeichnis
from steuerkern.yaml_loader import load_file

from opensteuer_app import service, updates
from opensteuer_app.database import AssessmentRow
from opensteuer_app.filing_duty import UNKNOWN
from opensteuer_app.forms import build_forms
from opensteuer_app.guide_pdf import render_guide
from opensteuer_app.overview import build_overview
from opensteuer_app.review import review_of
from opensteuer_app.rule_data import per_data_set
from opensteuer_app.submission import (
    FIGURES,
    Notice,
    Submission,
    comparison,
    notice_deadline,
    read_submission,
    write_submission,
)

__all__ = ["create_router", "submission_note"]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SubmissionIn(_Body):
    sent_on: date
    route: Literal["online", "paper"]


@cache
def guide_texts() -> dict[str, Any]:
    texts: dict[str, Any] = load_file(files("opensteuer_app").joinpath("filing_guide", "de.yaml"))
    return texts


@per_data_set
def _document_rules(year: int) -> list[dict[str, Any]]:
    path = regelverzeichnis().joinpath(str(year), "documents.yaml")
    return load_file(path)["documents"] if path.is_file() else []


def _applies(condition: dict[str, Any], forms: list[dict[str, Any]]) -> bool:
    kz = condition.get("kz")
    return any(
        form["id"].partition(":")[0] == condition["form"]
        and (kz is None or any(line["kz"] in kz and line["value"] is not None for line in form["lines"]))
        for form in forms
    )


def documents_of(year: int, forms: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What goes with the return and what is kept ready, for the forms this case fills."""
    texts = guide_texts()["documents"]
    return [
        {
            "id": rule["id"],
            "action": rule["action"],
            "label": texts[rule["id"]]["label"],
            "when": texts[rule["id"]].get("when"),
            "citation": rule["citation"],
            "source": rule["source"],
        }
        for rule in _document_rules(year)
        if any(_applies(condition, forms) for condition in rule["when"])
    ]


def submission_note(session: Session, row: AssessmentRow) -> dict[str, Any] | None:
    """The short form for lists and the case page."""
    sent = read_submission(session, row.id)
    if sent is None:
        return None
    return {
        "sent_on": sent.sent_on.isoformat(),
        "route": sent.route,
        "balance": sent.figures["balance"],
        "reopened": sent.reopened,
    }


def _submission_view(row: AssessmentRow, sent: Submission | None) -> dict[str, Any] | None:
    if sent is None:
        return None
    view = sent.model_dump(mode="json")
    if sent.notice is not None:
        view["notice"]["rows"] = comparison(sent)
        view["notice"]["deadline"] = notice_deadline(row.year, sent.notice.dated)
    return view


class _Case:
    """One calculation of the stored answers for everything this module shows."""

    def __init__(
        self, session: Session, row: AssessmentRow, statute: Callable[..., str], *, look: bool = False
    ) -> None:
        self.row = row
        self.labels = {entity.ref: entity.label for entity in service.entities_of(session, row.id)}
        self.overview: dict[str, Any] | None = None
        self.forms: dict[str, Any] = {"year": row.year, "available": False, "forms": [], "sources": []}
        self.must_online: bool | None = None
        self.figures: dict[Any, str] = {}
        self.review: dict[str, Any] | None = None
        catalogue = service.catalogue_of(row.year)
        try:
            assessment = service.build_assessment(session, row)
        except service.Problem:
            return  # not all people entered yet
        try:
            engine = Engine(assessment, trace=True)
            self.overview = build_overview(engine, catalogue, statute)
            self.forms = build_forms(assessment, catalogue, self.labels)
            duty = engine.value("electronic_filing")
            if duty.status <= Status.PLACEHOLDER:
                self.must_online = duty.value
            if self.overview["settlement"] is not None:
                for name in FIGURES[:-1]:
                    self.figures[name] = str(engine.value(name).value.betrag)
                self.figures["balance"] = self.overview["settlement"]["balance"]
                if look:
                    self.review = review_of(session, row, engine, catalogue)
        except RegelFehler:
            raise service.Problem(422, f"No tax rules for year {row.year}") from None

    @property
    def documents(self) -> list[dict[str, Any]]:
        return documents_of(self.row.year, self.forms["forms"])


def create_router(db: Any, store: updates.Store, statute: Callable[..., str]) -> APIRouter:
    """`db` is the dependency that gives the session of the request."""
    router = APIRouter()

    @router.get("/assessments/{assessment_id}/filing")
    def filing(assessment_id: int, session: Session = db) -> dict[str, Any]:
        row = service.get_assessment(session, assessment_id)
        case = _Case(session, row, statute, look=True)
        overview = case.overview or {}
        return {
            "year": row.year,
            "balance": case.figures.get("balance"),
            "forms_available": case.forms["available"],
            "open_lines": sum(
                1 for form in case.forms["forms"] for line in form["lines"] if line["problem"] is not None
            ),
            "paper_forms": guide_texts()["paper_forms"].get(row.year),
            "must_online": case.must_online,
            "filing_kind": overview.get("filing_kind"),
            "duty": overview.get("duty", UNKNOWN),
            "deadline": overview.get("deadline"),
            "documents": case.documents,
            "review": case.review,
            "submission": _submission_view(row, read_submission(session, assessment_id)),
        }

    @router.put("/assessments/{assessment_id}/submission")
    def send(assessment_id: int, body: SubmissionIn, session: Session = db) -> dict[str, Any] | None:
        """The user sent the return; the result is kept as it is now."""
        row = service.get_open_assessment(session, assessment_id)
        if body.sent_on > date.today() or body.sent_on.year <= row.year:
            raise service.Problem(422, "The day of sending must lie after the tax year and not in the future")
        case = _Case(session, row, statute)
        if case.overview is None or not case.figures:
            raise service.Problem(409, "The result is not complete yet")
        origins = case.overview["origins"]
        sent = Submission(
            sent_on=body.sent_on,
            route=body.route,
            figures=case.figures,
            citations={name: origins[name]["citation"] for name in FIGURES if name in origins},
            steps=[
                {key: step[key] for key in ("label", "entity", "block", "op", "amount")}
                for step in case.overview["steps"]
            ],
        )
        write_submission(session, assessment_id, sent)
        updates.freeze(store, row)
        return _submission_view(row, sent)

    def sent_return(session: Session, assessment_id: int) -> tuple[AssessmentRow, Submission]:
        row = service.get_assessment(session, assessment_id)
        sent = read_submission(session, assessment_id)
        if sent is None:
            raise service.Problem(409, "The return was not sent yet")
        return row, sent

    @router.delete("/assessments/{assessment_id}/submission", status_code=204)
    def unsend(assessment_id: int, session: Session = db) -> None:
        """The button was pressed by mistake."""
        row, _ = sent_return(session, assessment_id)
        write_submission(session, assessment_id, None)
        updates.unfreeze(row)

    @router.post("/assessments/{assessment_id}/submission/reopen")
    def reopen(assessment_id: int, session: Session = db) -> dict[str, Any] | None:
        """Answers may change again; the result that was sent stays."""
        row, sent = sent_return(session, assessment_id)
        changed = sent.model_copy(update={"reopened": True})
        write_submission(session, assessment_id, changed)
        updates.unfreeze(row)
        return _submission_view(row, changed)

    @router.put("/assessments/{assessment_id}/notice")
    def put_notice(assessment_id: int, body: Notice, session: Session = db) -> dict[str, Any] | None:
        row, sent = sent_return(session, assessment_id)
        if not sent.sent_on <= body.dated <= date.today():
            raise service.Problem(
                422, "The notice must be dated after the return was sent and not in the future"
            )
        changed = sent.model_copy(update={"notice": body})
        write_submission(session, assessment_id, changed)
        return _submission_view(row, changed)

    @router.delete("/assessments/{assessment_id}/notice", status_code=204)
    def delete_notice(assessment_id: int, session: Session = db) -> None:
        _, sent = sent_return(session, assessment_id)
        write_submission(session, assessment_id, sent.model_copy(update={"notice": None}))

    @router.get("/assessments/{assessment_id}/filing.pdf")
    def pdf(
        assessment_id: int, route: Literal["online", "paper"] = "online", session: Session = db
    ) -> Response:
        """All lines of the official forms to read, print and tick."""
        row = service.get_assessment(session, assessment_id)
        case = _Case(session, row, statute)
        if not case.forms["forms"] or case.overview is None:
            raise service.Problem(409, "There are no form lines for this case yet")
        people = [
            entity.label or "" for entity in service.entities_of(session, row.id) if entity.kind == "taxpayer"
        ]
        duty = case.overview["duty"]["state"]
        content = render_guide(
            texts=guide_texts()["pdf"],
            year=row.year,
            people=people,
            route="online" if case.must_online else route,
            balance=case.figures.get("balance"),
            deadline=None if duty == "need_not" else case.overview["deadline"],
            must=duty == "must",
            forms=case.forms["forms"],
            documents=case.documents,
            steps=case.overview["steps"],
            labels=case.labels,
        )
        return Response(
            content,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="Steuererklaerung-{row.year}.pdf"'},
        )

    return router
