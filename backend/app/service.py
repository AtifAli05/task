from datetime import timedelta
from hashlib import sha256

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import repository
from app.config import Principal
from app.domain import Rejected, Review, Submission
from app.guardrails import intake, screen, user_sources
from app.storage import Assessment, now


async def submit(db: AsyncSession, user: Principal, data: Submission):
    if user.role != "analyst":
        raise Rejected("forbidden")
    intake(data)
    from app.guardrails import mask

    data = Submission.model_validate({k: mask(v) if v else v for k, v in data.model_dump().items()})
    item = Assessment(org=user.org, author=user.actor, title=data.title, payload=data.model_dump())
    db.add(item)
    await db.flush()
    repository.record(
        db, item, user.actor, "queued", hashes={s.kind: s.version for s in user_sources(data)}
    )
    return item


async def review(db: AsyncSession, user: Principal, key: str, decision: Review):
    if user.role != "reviewer":
        raise Rejected("forbidden")
    screen(decision.reason)
    item = await repository.fetch(db, user.org, key, True)
    if item is None:
        raise Rejected("not_found")
    if item.author == user.actor:
        raise Rejected("forbidden")
    if item.state != "awaiting_review" or not item.report:
        raise Rejected("invalid_state")
    from app.guardrails import mask

    decision.reason = mask(decision.reason)
    events = await repository.history(db, user.org, key)
    if repository.verify(item, events) == "invalid":
        raise Rejected("audit_integrity")
    if item.review and item.review["actor"] == user.actor:
        raise Rejected("forbidden")
    if item.report.get("recommendation") == "Reject" and decision.decision == "approved":
        raise Rejected("policy_conflict")
    previous = item.review
    item.review = {
        **decision.model_dump(),
        "actor": user.actor,
        "at": now().isoformat(),
        "prior": previous,
    }
    if item.report.get("high_risk") and not previous and decision.decision == "approved":
        repository.record(
            db,
            item,
            user.actor,
            "additional_review_required",
            reason_hash=sha256(decision.reason.encode()).hexdigest(),
        )
        return item
    item.state = decision.decision
    repository.record(
        db, item, user.actor, item.state, reason_hash=sha256(decision.reason.encode()).hexdigest()
    )
    return item


async def dispatch_batch(db: AsyncSession):
    stmt = (
        select(Assessment)
        .where(Assessment.state.in_(("queued", "running")), Assessment.available <= now())
        .order_by(Assessment.available)
        .limit(20)
        .with_for_update(skip_locked=True)
    )
    jobs = []
    for item in await db.scalars(stmt):
        if item.attempts >= 3:
            item.state = "failed"
            item.failure = "lease_expired"
            repository.record(db, item, "dispatcher", "failed", code=item.failure)
            continue
        if item.state == "running":
            item.state = "queued"
            repository.record(db, item, "dispatcher", "requeued")
        item.available = now() + timedelta(seconds=60)
        jobs.append((item.org, item.id))
    return jobs


async def claim(db: AsyncSession, org: str, key: str, **metadata):
    item = await repository.fetch(db, org, key, True)
    if item is None or item.state != "queued":
        return None
    item.state = "running"
    item.available = now() + timedelta(minutes=10)
    item.attempts += 1
    if not item.clarification:
        item.plan = item.sources = None
    repository.record(db, item, "worker", "running", attempt=item.attempts, **metadata)
    return item


async def progress(db: AsyncSession, org: str, key: str, attempt: int, stage: str, **fields):
    item = await repository.fetch(db, org, key, True)
    if not item or item.state != "running" or item.attempts != attempt:
        raise Rejected("stale_claim")
    if stage == "planned":
        item.plan = fields["plan"]
    if stage == "retrieved":
        item.sources = fields["sources"]
    if stage in {"awaiting_review", "awaiting_clarification"}:
        from app.revisions import snapshot

        fields["snapshot_hash"] = snapshot(
            item, fields.get("snapshot") or fields.get("report"), "worker", stage
        )
    if stage == "awaiting_clarification":
        item.clarification = {k: fields[k] for k in ("thread", "checkpoint", "questions")}
        item.state = stage
    if stage == "awaiting_review":
        item.report = fields["report"]
        item.state = stage
    if stage == "failed":
        item.failure = fields["code"]
        item.state = stage
    repository.record(
        db,
        item,
        "worker",
        stage,
        **{
            k: v
            for k, v in fields.items()
            if k
            not in {"sources", "report", "plan", "snapshot", "thread", "checkpoint", "questions"}
        },
    )
