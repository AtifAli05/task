import base64
import json
import os
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from sqlalchemy import select

from app import acme, repository, service
from app.config import Principal, settings
from app.documents import extract, pdf_report
from app.domain import Rejected, Review, Source, Submission
from app.guardrails import mask
from app.storage import Control, connect
from app.workflow import digest

examples = json.loads((Path(__file__).parents[1] / "frontend/lib/scenarios.json").read_text())


def test_risk_boundaries():
    for x in range(1, 6):
        for y in range(1, 6):
            assert acme.score(x, y)[0] == x * y
    assert [acme.score(*p)[1] for p in [(1, 4), (1, 5), (3, 4), (4, 5)]] == [
        "low",
        "medium",
        "high",
        "critical",
    ]
    with pytest.raises(Rejected):
        acme.score(0, 3)
    assert "someone" not in mask("someone@example.com")


def missing():
    return acme.Draft(
        observations=[],
        rows=[
            acme.Row(
                control_id=k,
                status="Insufficient Evidence",
                facts=[],
                guidance=[],
                justification="No corroborating material provided.",
                gap="",
                likelihood=None,
                impact=None,
                risk_basis="",
                remediation="",
                question=f"Provide evidence for {k}?",
            )
            for k in acme.IDS
        ],
        assumptions=[],
        uncertainty="Missing records",
    )


def test_noncompliance_needs_facts():
    draft = missing()
    draft.rows[0].status = "Not Satisfied"
    refs = [
        Source(id=k, kind="control", name=k, text="Identify a business owner.", version="1")
        for k in acme.IDS
    ]
    with pytest.raises(Rejected):
        acme.build(draft, refs, False)


async def test_four_eyes_and_audit(sessions):
    async with sessions.begin() as db:
        a = Principal(org="test", actor="a", role="analyst")
        r = Principal(org="test", actor="b", role="reviewer")
        item = await service.submit(db, a, Submission(**examples[2]))
        await service.claim(db, a.org, item.id)
        result = {"high_risk": True, "controls": ["sample"]}
        await service.progress(db, a.org, item.id, 1, "retrieved", sources=[], hashes=[])
        await service.progress(
            db, a.org, item.id, 1, "awaiting_review", report=result, report_hash=digest(result)
        )
        decision = Review(decision="approved", reason="Verified all supporting records.")
        await service.review(db, r, item.id, decision)
        assert item.state == "awaiting_review"
        with pytest.raises(Rejected):
            await service.review(db, r, item.id, decision)
        await service.review(db, r.model_copy(update={"actor": "c"}), item.id, decision)
        assert item.state == "approved"
        events = await repository.history(db, a.org, item.id)
        assert repository.verify(item, events) == "verified"
        events[1]["actor"] = "modified"
        assert repository.verify(item, events) == "invalid"


@pytest.mark.skipif(os.getenv("INTEGRATION") != "1", reason="needs pgvector")
@pytest.mark.parametrize("n", [0, 1, 2])
async def test_acme_graph(n, monkeypatch):
    cfg = settings()
    engine, sessions = connect(cfg.database)
    async with sessions() as db:
        refs = [
            Source(id=c.id, text=c.requirement, kind="control", version="1", name=c.id)
            for c in await db.scalars(select(Control))
        ]
    await engine.dispose()
    data = Submission(**examples[n])
    assert acme.employment(data.scenario) == (n == 2)
    llm = MagicMock()
    monkeypatch.setattr(acme, "ChatOpenAI", lambda **kwargs: llm)
    search = AsyncMock()
    search.search.return_value = []
    plan = acme.Intent(
        intent="assessment",
        entities=[],
        employment_decision=False,
        high_risk=False,
        search={
            "domains": ["governance"],
            "query": data.title,
            "rationale": "Review decision authority",
            "use_policy": True,
        },
    )
    responses = [plan, missing(), acme.Check(unsupported_control_ids=[], refinement="")]
    llm.with_structured_output.return_value.ainvoke = AsyncMock(
        side_effect=[
            {"raw": MagicMock(usage_metadata=None), "parsed": value} for value in responses
        ]
    )
    key = str(uuid4())
    async with AsyncPostgresSaver.from_conn_string(cfg.database.replace("+psycopg", "")) as saver:
        await saver.setup()
        emit = AsyncMock()
        if n == 2:
            llm.with_structured_output.return_value.ainvoke.side_effect = [
                {"raw": MagicMock(usage_metadata=None), "parsed": value}
                for value in responses + responses[1:]
            ]
            assert (
                await acme.analyze(data, cfg, refs, search, emit, saver, key, interactive=True)
                is None
            )
            paused = emit.await_args.kwargs
            assert len(paused["questions"]) == 8
            assert emit.await_args.args[0] == "awaiting_clarification"
    async with AsyncPostgresSaver.from_conn_string(cfg.database.replace("+psycopg", "")) as saver:
        if n == 2:
            result = await acme.analyze(
                data,
                cfg,
                refs,
                search,
                emit,
                saver,
                key,
                interactive=True,
                answers={code: "Unknown at present" for code in acme.IDS},
                checkpoint=paused["checkpoint"],
            )
            assert search.search.await_count == 1
        else:
            result = await acme.analyze(data, cfg, refs, search, emit, saver, key)
        snapshot = await saver.aget({"configurable": {"thread_id": key}})
        assert snapshot["channel_values"]["report"] == result
    assert len(result["controls"]) == 8 and result["high_risk"] == (n == 2)
    assert all(row["score"] is None for row in result["controls"])
    pdf = pdf_report(
        dict(
            title=data.title,
            id=key,
            state="awaiting_review",
            review=None,
            integrity="verified",
            report=result,
            sources=[r.model_dump() for r in refs],
        )
    )
    assert "Acme" in extract(base64.b64encode(pdf))[1][0][2]
