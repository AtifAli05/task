from typing import Annotated, Literal

from pydantic import Field, ValidationError

from app import repository
from app.acme import Draft, Row, build
from app.domain import Contract, Rejected, Source, Submission
from app.governance import DECISIONS, GAPS, Rules
from app.guardrails import mask, screen
from app.storage import now
from app.workflow import digest


class Answers(Contract):
    answers: dict[str, Annotated[str, Field(min_length=2, max_length=800)]] = Field(
        min_length=1, max_length=8
    )


class Override(Contract):
    revision: int
    reason: str = Field(min_length=12, max_length=900)
    recommendation: (
        Literal["Approve", "Approve with Conditions", "Additional Review Required", "Reject"] | None
    ) = None
    control_id: str | None = None
    status: str | None = None
    source_id: str = "scenario"
    quote: str = Field(default="", max_length=400)
    remediation: str = Field(default="", max_length=600)


def snapshot(item, report, actor, stage, reason=""):
    entry = {
        "actor": actor,
        "stage": stage,
        "at": now().isoformat(),
        "reason": reason,
        "report": report,
        "sources": item.sources,
        "plan": item.plan,
    }
    item.snapshots = [*(item.snapshots or []), entry]
    return digest(entry)


async def checked(db, user, key):
    item = await repository.fetch(db, user.org, key, True)
    if not item:
        raise Rejected("not_found")
    if repository.verify(item, await repository.history(db, user.org, key)) == "invalid":
        raise Rejected("audit_integrity")
    return item


async def answer(db, user, key, data):
    item = await checked(db, user, key)
    if user.role != "analyst" or item.author != user.actor:
        raise Rejected("forbidden")
    if item.state != "awaiting_clarification":
        raise Rejected("invalid_state")
    pending = item.clarification
    if set(data.answers) != set(pending["questions"]):
        raise Rejected("answer_coverage")
    answers = {}
    for code, value in data.answers.items():
        screen(value)
        answers[code] = mask(value)
    item.clarification = {**pending, "answers": answers}
    item.state = "queued"
    item.attempts = 0
    item.available = now()
    repository.record(
        db,
        item,
        user.actor,
        "answers_submitted",
        answer_hash=digest(answers),
        controls=list(answers),
    )
    return item


async def override(db, user, key, data):
    item = await checked(db, user, key)
    if user.role != "reviewer" or item.author == user.actor:
        raise Rejected("forbidden")
    if item.state != "awaiting_review" or item.review or item.revision != data.revision:
        raise Rejected("invalid_state")
    original = item.report
    if not original.get("configuration") or not (data.control_id or data.recommendation):
        raise Rejected("invalid_override")
    policy = Rules.model_validate(original["configuration"]["policy"])
    screen(data.model_dump_json())
    reason = mask(data.reason)
    sources = [Source.model_validate(s) for s in item.sources]
    rows = []
    found = False
    for row in original["controls"]:
        fields = {k: row[k] for k in Row.model_fields}
        if row["control_id"] == data.control_id:
            found = True
            if not data.status or (data.status in GAPS and not data.remediation):
                raise Rejected("invalid_override")
            fields.update(
                status=data.status,
                justification=reason,
                likelihood=None,
                impact=None,
                risk_basis="",
                gap=reason if data.status in GAPS else "",
                remediation=mask(data.remediation),
                facts=[{"source_id": data.source_id, "quote": data.quote}] if data.quote else [],
                question="",
            )
        try:
            rows.append(Row.model_validate(fields))
        except ValidationError as exc:
            raise Rejected("invalid_override") from exc
    if data.control_id and not found:
        raise Rejected("control_mapping")
    draft = Draft(
        rows=rows,
        assumptions=original["assumptions"],
        uncertainty=original["uncertainty"],
        observations=[],
    )
    updated = build(draft, sources, original["high_risk"], policy)
    minimum = updated["recommendation"]
    choice = data.recommendation or minimum
    if DECISIONS.index(choice) < DECISIONS.index(minimum):
        raise Rejected("policy_conflict")
    updated.update(
        configuration=original["configuration"],
        flow=original["flow"],
        recommendation=choice,
        summary=choice + " / Reviewer amendment",
    )
    item.report = updated
    signature = snapshot(item, updated, user.actor, "override", reason)
    repository.record(
        db,
        item,
        user.actor,
        "override",
        control=data.control_id,
        decision=choice,
        report_hash=digest(updated),
        snapshot_hash=signature,
    )
    return item


async def reassess(db, user, key, data: Submission):
    from app.service import submit

    previous = await checked(db, user, key)
    if previous.state not in {"approved", "rejected", "awaiting_review"} or not previous.report.get(
        "controls"
    ):
        raise Rejected("invalid_state")
    child = await submit(db, user, data)
    child.parent_id = key
    child.snapshots = [
        {
            "stage": "baseline",
            "actor": user.actor,
            "at": now().isoformat(),
            "report": previous.report,
            "sources": previous.sources,
            "plan": previous.plan,
            "parent_id": key,
        }
    ]
    repository.record(
        db,
        child,
        user.actor,
        "reassessment",
        parent_id=key,
        snapshot_hash=digest(child.snapshots[0]),
    )
    return child
