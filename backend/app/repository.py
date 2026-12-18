import hashlib
import hmac
import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.storage import Assessment, Event


def seal(key, seq, actor, stage, details):
    body = json.dumps([key, seq, actor, stage, details], sort_keys=True).encode()
    return hmac.new(
        (
            settings().audit_key
            if settings().audit_key.get_secret_value()
            else settings().redis_password
        )
        .get_secret_value()
        .encode(),
        body,
        hashlib.sha256,
    ).hexdigest()


def verify(item, events):
    last = None
    for event in events:
        fields = dict(event["details"])
        sig = fields.pop("seal", None)
        if not sig and not last:
            continue
        if fields.get("previous") != last or sig != seal(
            item.id, event["seq"], event["actor"], event["stage"], fields
        ):
            return "invalid"
        last = sig
    if item.review and last:
        signed = [
            e
            for e in events
            if e["stage"] in {"approved", "rejected", "additional_review_required"}
        ]
        for review in [item.review, item.review.get("prior")]:
            if review:
                if not signed:
                    return "invalid"
                event = signed.pop()
                if (
                    event["actor"] != review["actor"]
                    or event["details"].get("reason_hash")
                    != hashlib.sha256(review["reason"].encode()).hexdigest()
                ):
                    return "invalid"
        if signed:
            return "invalid"
    from app.workflow import digest

    seals = [e["details"]["snapshot_hash"] for e in events if "snapshot_hash" in e["details"]]
    if seals != [digest(s) for s in item.snapshots or []]:
        return "invalid"
    if item.report and item.report.get("controls"):
        hashes = [
            e["details"].get("report_hash")
            for e in events
            if e["stage"] in {"awaiting_review", "override"}
        ]
        references = [e["details"].get("hashes") for e in events if e["stage"] == "retrieved"]
        if (
            not hashes
            or hashes[-1] != digest(item.report)
            or not references
            or references[-1] != [digest(s) for s in item.sources]
        ):
            return "invalid"
    return (
        "invalid"
        if last != item.audit_head or len(events) != item.revision
        else ("verified" if last else "legacy")
    )


async def fetch(db: AsyncSession, org: str, key: str, lock: bool = False) -> Assessment | None:
    stmt = select(Assessment).where(Assessment.org == org, Assessment.id == key)
    return await db.scalar(stmt.with_for_update() if lock else stmt)


async def recent(db: AsyncSession, org: str):
    stmt = (
        select(
            Assessment.id, Assessment.author, Assessment.title, Assessment.created, Assessment.state
        )
        .where(Assessment.org == org)
        .order_by(Assessment.created.desc())
        .limit(100)
    )
    return [dict(row) for row in (await db.execute(stmt)).mappings()]


def record(db: AsyncSession, item: Assessment, actor: str, stage: str, **details):
    item.revision += 1
    details["previous"] = item.audit_head
    item.audit_head = seal(item.id, item.revision, actor, stage, details)
    details["seal"] = item.audit_head
    db.add(
        Event(assessment_id=item.id, seq=item.revision, actor=actor, stage=stage, details=details)
    )


async def history(db: AsyncSession, org: str, key: str, after: int = 0):
    stmt = (
        select(Event.seq, Event.stage, Event.actor, Event.at, Event.details)
        .join(Assessment)
        .where(Assessment.org == org, Event.assessment_id == key, Event.seq > after)
        .order_by(Event.seq)
    )
    return [dict(r) for r in (await db.execute(stmt)).mappings()]
