import json
from copy import deepcopy
from pathlib import Path

import pytest
from evaluation.governance_eval import CASES, measure
from test_acme import missing

from app import acme, repository, revisions, service
from app.config import Principal, settings
from app.domain import Citation, Rejected, Source, Submission
from app.governance import IDS, compare, digest, evaluate, provenance, rules
from app.guardrails import user_sources

analyst = Principal(actor="author", org="a", role="analyst")
reviewer = Principal(actor="reviewer", org="a", role="reviewer")
data = Submission(
    title="Operations",
    scenario="The business owner is the Head of Operations. Logging is disabled.",
)
refs = [Source(id=k, name=k, kind="control", version="1", text="Requirement for " + k) for k in IDS]
sources = user_sources(data) + refs
values = [s.model_dump() for s in sources]


def report():
    draft = missing()
    draft.rows[3] = acme.Row(
        control_id="AI-004",
        status="Not Satisfied",
        facts=[Citation(source_id="scenario", quote="Logging is disabled.")],
        guidance=[],
        justification="Explicit logging gap",
        gap="No logging",
        likelihood=4,
        impact=3,
        risk_basis="Activity is unobservable",
        remediation="Enable logging",
        question="",
    )
    result = acme.build(draft, sources, False)
    result["configuration"] = provenance(settings(), rules(), refs)
    return result


def test_policy_and_evaluation():
    examples = json.loads((Path(__file__).parents[1] / "frontend/lib/scenarios.json").read_text())
    assert [c["scenario"] for c in CASES[:3]] == [c["scenario"] for c in examples]
    for case in CASES:
        assert sorted(case["expected"]) == IDS
        assert rules().mandatory(case["scenario"]) == case["mandatory"]
    r = report()
    evaluate(r, sources, rules())
    assert r["controls"][3]["score"] == 12
    assert (
        rules().model_copy(update={"critical_score": 12}).decide(r["controls"], False) == "Reject"
    )
    metrics = measure(CASES[3], r, values, ["AI-002"])
    assert metrics["classification_accuracy"] == 7 / 8
    assert metrics["citation_correctness"] == 1
    assert metrics["risk_consistency"] == 1
    assert metrics["unsupported_controls"] == ["AI-002"]
    assert metrics["clarification_effectiveness"] == 0
    changed = deepcopy(r)
    changed["controls"][3].update(score=None, status="Satisfied")
    assert compare(r, changed)[3]["change"] == "resolved"
    assert compare(changed, r)[3]["change"] == "new risk"


@pytest.mark.parametrize(
    "field,value",
    [("score", 11), ("requirement", "Other"), ("status", "Satisfied"), ("severity", "low")],
)
def test_evaluator_rejects_inconsistencies(field, value):
    r = report()
    r["controls"][3][field] = value
    with pytest.raises(Rejected):
        evaluate(r, sources, rules())


async def staged(db, stage):
    item = await service.submit(db, analyst, data)
    await service.claim(db, "a", item.id)
    await service.progress(
        db, "a", item.id, 1, "retrieved", sources=values, hashes=[digest(v) for v in values]
    )
    r = report()
    payload = (
        {"report": r}
        if stage == "awaiting_review"
        else {
            "snapshot": r,
            "thread": "t",
            "checkpoint": "cp",
            "questions": {"AI-001": "Who owns the system?"},
        }
    )
    await service.progress(db, "a", item.id, 1, stage, **payload, report_hash=digest(r))
    return item


async def test_revision_chain(sessions):
    async with sessions.begin() as db:
        item = await staged(db, "awaiting_review")
        change = revisions.Override(
            revision=item.revision,
            reason="The named business owner is explicit.",
            control_id="AI-001",
            status="Satisfied",
            quote="The business owner is the Head of Operations.",
        )
        with pytest.raises(Rejected, match="forbidden"):
            await revisions.override(db, analyst, item.id, change)
        with pytest.raises(Rejected, match="policy_conflict"):
            await revisions.override(
                db, reviewer, item.id, change.model_copy(update={"recommendation": "Approve"})
            )
        await revisions.override(db, reviewer, item.id, change)
        assert item.report["controls"][0]["status"] == "Satisfied"
        assert item.snapshots[0]["report"]["controls"][0]["status"] == "Insufficient Evidence"
        assert (
            measure(CASES[3], item.snapshots[0]["report"], values, [], item.report)[
                "clarification_effectiveness"
            ]
            == 1
        )
        with pytest.raises(Rejected, match="invalid_state"):
            await revisions.override(db, reviewer, item.id, change)
        child = await revisions.reassess(db, analyst, item.id, data)
        assert child.parent_id == item.id
        assert child.snapshots[0]["report"] == item.report
        item.snapshots[0]["actor"] = "tampered"
        assert repository.verify(item, await repository.history(db, "a", item.id)) == "invalid"


async def test_resume_authorization(sessions):
    async with sessions.begin() as db:
        item = await staged(db, "awaiting_clarification")
        response = revisions.Answers(answers={"AI-001": "Operations department"})
        with pytest.raises(Rejected, match="forbidden"):
            await revisions.answer(db, reviewer, item.id, response)
        with pytest.raises(Rejected, match="not_found"):
            await revisions.answer(db, analyst.model_copy(update={"org": "x"}), item.id, response)
        await revisions.answer(db, analyst, item.id, response)
        assert item.state == "queued" and item.clarification["checkpoint"] == "cp"
        with pytest.raises(Rejected, match="invalid_state"):
            await revisions.answer(db, analyst, item.id, response)
