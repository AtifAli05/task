"""Run the governance rubric against real model calls. Never emit case text."""

import asyncio
import json
from pathlib import Path
from uuid import uuid4

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from sqlalchemy import select

from app.acme import analyze, score
from app.config import settings
from app.domain import Source, Submission
from app.governance import IDS
from app.providers import embeddings
from app.retrieval import Hybrid, encoder
from app.storage import Control, connect

CASES = json.loads(Path(__file__).with_name("governance.json").read_text(encoding="utf8"))


def ratio(checks):
    return sum(checks) / len(checks) if checks else None


def measure(case, initial, sources, flags, final=None):
    rows = {r["control_id"]: r for r in initial["controls"]}
    index = {s["id"]: s for s in sources}
    citations = []
    risk = []
    unsupported = set(flags)
    for code in IDS:
        row = rows[code]
        for c in row["citations"]:
            src = index.get(c["source_id"])
            valid = bool(
                src
                and src["version"] == c["version"]
                and src["text"][c["start"] : c["end"]] == c["quote"]
            )
            citations.append(valid)
            if not valid:
                unsupported.add(code)
        if row["status"] != "Insufficient Evidence" and not row["facts"]:
            unsupported.add(code)
        if row["score"] is not None:
            risk.append(score(row["likelihood"], row["impact"]) == (row["score"], row["severity"]))
    after = {r["control_id"]: r for r in (final or initial)["controls"]}
    return {
        "classification_accuracy": ratio(
            [rows[k]["status"] == v for k, v in case["expected"].items()]
        ),
        "citation_correctness": ratio(citations),
        "unsupported_controls": sorted(unsupported),
        "risk_consistency": ratio(risk),
        "mandatory_review_correct": case["mandatory"] == initial["high_risk"],
        "clarification_effectiveness": ratio(
            [
                bool(final)
                and rows[k]["status"] == "Insufficient Evidence"
                and after[k]["status"] == v
                for k, v in case["after"].items()
            ]
        ),
    }


async def assess_case(case, cfg, refs, search, saver):
    data = Submission(title=case["title"], scenario=case["scenario"])
    flags = set()
    captured = {}

    async def emit(stage, **payload):
        if stage == "validation_completed":
            flags.update(payload["controls"])
        if stage == "awaiting_clarification":
            captured.update(payload)
        if stage == "retrieved":
            captured["sources"] = payload["sources"]

    thread = str(uuid4())
    args = (data, cfg, refs, search, emit, saver, thread)
    initial = await analyze(*args, interactive=True)
    sources = captured["sources"]
    final = None
    if initial is None:
        initial = captured["snapshot"]
        answers = {
            k: case["answers"].get(k, "Unknown at this time.") for k in captured["questions"]
        }
        final = await analyze(
            *args, interactive=True, answers=answers, checkpoint=captured["checkpoint"]
        )
    return measure(case, initial, sources, flags, final)


async def main():
    cfg = settings()
    if not cfg.model_key.get_secret_value() or not cfg.can_embed:
        raise SystemExit("Missing provider credentials")
    engine, sessions = connect(cfg.database)
    failures = 0
    try:
        async with sessions() as db:
            refs = [
                Source(id=c.id, name=c.id, text=c.requirement, kind="control", version="1")
                for c in await db.scalars(select(Control))
            ]
        search = Hybrid(sessions, embeddings(cfg), cfg.embedding_id, encoder(cfg.encoder_dir))
        async with AsyncPostgresSaver.from_conn_string(
            cfg.database.replace("+psycopg", "")
        ) as saver:
            await saver.setup()
            for case in CASES:
                try:
                    metrics = await assess_case(case, cfg, refs, search, saver)
                except Exception as exc:
                    failures += 1
                    metrics = {"error": type(exc).__name__}
                print(json.dumps({"case": case["title"], **metrics}))
    finally:
        await engine.dispose()
    if failures:
        raise SystemExit(f"{failures} cases failed to execute")


if __name__ == "__main__":
    asyncio.run(main())
