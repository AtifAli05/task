import os
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.domain import Plan, Source
from app.main import create_app
from app.retrieval import Hybrid
from app.storage import Document, connect

pytestmark = pytest.mark.skipif(
    os.getenv("INTEGRATION") != "1", reason="requires migrated pgvector and Redis"
)


def test_readiness():
    with TestClient(create_app()) as client:
        assert client.get("/health/ready").status_code == 200


async def test_hybrid_postgres():
    cfg = settings()
    engine, sessions = connect(cfg.database)
    embedding = "integration-test"
    vector = [1.0] + [0.0] * 1535
    src = Source(
        id="integration-ac",
        name="Access",
        text="Limit privileged access",
        version="1",
        kind="control",
    )
    async with sessions.begin() as db:
        db.add(
            Document(
                id=src.id,
                domain="identity",
                kind=src.kind,
                content=src.text,
                source=src.model_dump(),
                embedding_id=embedding,
                embedding=vector,
            )
        )
    try:
        embed = AsyncMock()
        embed.aembed_query.return_value = vector
        model = Mock()
        model.score.return_value = [1.0]
        results = await Hybrid(sessions, embed, embedding, model).search(
            Plan(
                domains=["identity"],
                use_policy=False,
                query="privileged access",
                rationale="Check access",
            )
        )
        assert results == [src]
    finally:
        async with sessions.begin() as db:
            await db.delete(await db.get(Document, src.id))
        await engine.dispose()


async def test_celery_delivery_fails_closed_without_credentials(monkeypatch):
    import asyncio
    from uuid import uuid4

    from celery.contrib.testing.worker import start_worker
    from pydantic import SecretStr
    from sqlalchemy import delete

    from app import repository, service, worker
    from app.config import Principal
    from app.domain import Submission
    from app.storage import Assessment, Event

    monkeypatch.setattr(worker.cfg, "model_key", SecretStr(""))
    engine, sessions = connect(settings().database)
    org = str(uuid4())
    queue = f"test-{org}"
    async with sessions.begin() as db:
        item = await service.submit(
            db,
            Principal(org=org, actor="tester", role="analyst"),
            Submission(title="Test delivery", scenario="Evaluate the current backup schedule."),
        )
    try:
        with start_worker(
            worker.celery,
            perform_ping_check=False,
            pool="solo",
            queues=[queue],
            shutdown_timeout=15,
        ):
            await asyncio.to_thread(worker.assess.apply_async, args=(org, item.id), queue=queue)
            for _ in range(60):
                async with sessions() as db:
                    current = await repository.fetch(db, org, item.id)
                    if current.state == "failed":
                        assert current.failure == "not_configured" and current.report is None
                        assert [e["stage"] for e in await repository.history(db, org, item.id)] == [
                            "queued",
                            "running",
                            "failed",
                        ]
                        return
                await asyncio.sleep(0.2)
            pytest.fail("Worker did not record a terminal failure")
    finally:
        async with sessions.begin() as db:
            await db.execute(delete(Event).where(Event.assessment_id == item.id))
            await db.execute(delete(Assessment).where(Assessment.id == item.id))
        await engine.dispose()
