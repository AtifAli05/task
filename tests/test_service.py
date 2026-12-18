from datetime import timedelta
from hashlib import sha256
from secrets import token_urlsafe

import pytest
from httpx import ASGITransport, AsyncClient

from app import repository, service
from app.config import Principal, Settings
from app.domain import Rejected, Review, Submission
from app.main import create_app
from app.storage import now

alice = Principal(org="a", actor="alice", role="analyst")
bob = Principal(org="a", actor="bob", role="reviewer")
data = Submission(title="Review access", scenario="Staff access is not routinely reviewed.")
decision = Review(decision="rejected", reason="Need a dated access log.")


async def test_case_lifecycle_and_permissions(sessions):
    async with sessions.begin() as db:
        key = (await service.submit(db, alice, data)).id
    async with sessions.begin() as db:
        assert await repository.fetch(db, "b", key) is None
        assert not await repository.history(db, "b", key)
        assert not await repository.recent(db, "b")
        assert await service.dispatch_batch(db) == [("a", key)]
        assert not await service.dispatch_batch(db)
        with pytest.raises(Rejected, match="invalid_state"):
            await service.review(db, bob, key, decision)
        with pytest.raises(Rejected, match="forbidden"):
            await service.submit(db, bob, data)
        item = await service.claim(db, "a", key)
        assert item.attempts == 1
        assert await service.claim(db, "a", key) is None
        await service.progress(db, "a", key, 1, "awaiting_review", report={"summary": "test"})
    async with sessions.begin() as db:
        for invalid in [alice, bob.model_copy(update={"actor": "alice"})]:
            with pytest.raises(Rejected, match="forbidden"):
                await service.review(db, invalid, key, decision)
        assert (await service.review(db, bob, key, decision)).state == "rejected"
        with pytest.raises(Rejected, match="invalid_state"):
            await service.review(db, bob, key, decision)
        events = await repository.history(db, "a", key)
        assert [x["seq"] for x in events] == [1, 2, 3, 4]


async def test_expired_worker_fenced(sessions):
    async with sessions.begin() as db:
        key = (await service.submit(db, alice, data)).id
        for attempt in range(1, 4):
            job = await service.claim(db, "a", key)
            assert job.attempts == attempt
            job.available = now() - timedelta(minutes=1)
            await service.dispatch_batch(db)
        assert job.state == "failed"
        with pytest.raises(Rejected, match="stale_claim"):
            await service.progress(db, "a", key, 1, "failed", code="incorrect")
        assert job.failure == "lease_expired"


async def test_http_auth_scope_validation_and_sse(sessions):
    token = token_urlsafe(32)
    cfg = Settings(
        principals={sha256(token.encode()).hexdigest(): alice}, model_key="", embed_key=""
    )
    api = create_app(cfg)
    api.state.sessions = sessions
    async with sessions.begin() as db:
        item = await service.submit(db, alice, data)
        await service.claim(db, "a", item.id)
        await service.progress(db, "a", item.id, 1, "failed", code="processing_error")
        other = await service.submit(db, alice.model_copy(update={"org": "b"}), data)
    async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as c:
        assert (await c.get("/api/me")).status_code == 401
        c.headers.update({"authorization": "Bearer " + token})
        assert not (await c.get("/api/me")).json()["configured"]
        path = "/api/assessments"
        assert (await c.post(path, json=data.model_dump())).status_code == 503
        assert (await c.get(path + "/" + other.id)).status_code == 404
        assert len((await c.get(path)).json()) == 1
        invalid = await c.post(path, json={"title": "confidential"})
        assert invalid.status_code == 422 and "confidential" not in invalid.text
        assert (await c.post(path, content="x" * 100001)).status_code == 413
        stream = await c.get(path + "/" + item.id + "/events?after=1")
        assert "id: 2" in stream.text and "failed" in stream.text and "id: 1" not in stream.text
        assert "no-store" in stream.headers["cache-control"]
