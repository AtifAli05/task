"""Live evaluation using synthetic inputs and configured providers."""

import asyncio
import json
from pathlib import Path

from app.config import settings
from app.domain import Submission
from app.providers import OpenAIAnalyst, embeddings
from app.retrieval import Hybrid, encoder
from app.storage import connect
from app.workflow import run


async def case_check(case, model, search):
    events = {}

    async def capture(stage, **data):
        events[stage] = data

    data = Submission(
        title="Control evaluation",
        scenario=case["scenario"],
        evidence=case["evidence"],
        evidence_name="review.txt",
    )
    report = await run(data, model, search, capture)
    cited = {c.source_id for f in report.findings for c in f.citations}
    return {
        "domain": case["domain"] in events["planned"]["domains"],
        "retrieval": case["control"] in events["retrieved"]["versions"],
        "control_citation": case["control"] in cited,
        "evidence_citation": "evidence" in cited,
    }


async def evaluate():
    cfg = settings()
    if not (cfg.model_key.get_secret_value() and cfg.embed_key.get_secret_value()):
        raise SystemExit("Both provider keys are required for live evaluation.")
    engine, sessions = connect(cfg.database)
    model = OpenAIAnalyst(cfg)
    search = Hybrid(sessions, embeddings(cfg), cfg.embedding_id, encoder(cfg.encoder_dir))
    failed = 0
    try:
        for case in json.loads(Path(__file__).with_name("cases.json").read_text()):
            try:
                checks = await case_check(case, model, search)
            except Exception as exc:
                print(case["domain"], type(exc).__name__)
                failed += 1
                continue
            print(json.dumps({"case": case["domain"], **checks}))
            failed += int(not all(checks.values()))
    finally:
        await engine.dispose()
    if failed:
        raise SystemExit(f"{failed} evaluation cases failed")


if __name__ == "__main__":
    asyncio.run(evaluate())
