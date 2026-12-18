"""Run real Acme scenarios and RAGAS against configured providers."""

import asyncio
import json
import os
from pathlib import Path
from uuid import uuid4

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from openai import AsyncOpenAI
from sqlalchemy import select

from app.acme import analyze
from app.config import settings
from app.domain import Source, Submission
from app.providers import embeddings, endpoint
from app.retrieval import Hybrid, encoder
from app.storage import Control, connect


async def evaluate():
    cfg = settings()
    if not cfg.model_key.get_secret_value() or not cfg.can_embed:
        raise SystemExit("Configure both model and embedding credentials before evaluation")
    os.environ["RAGAS_DO_NOT_TRACK"] = "true"
    from ragas.llms import llm_factory
    from ragas.metrics.collections import Faithfulness

    client = AsyncOpenAI(
        api_key=cfg.model_key.get_secret_value(), base_url=endpoint(cfg, cfg.model_provider)
    )
    scorer = Faithfulness(llm=llm_factory(cfg.model_name, client=client))
    engine, sessions = connect(cfg.database)
    async with sessions() as db:
        refs = [
            Source(id=c.id, text=c.requirement, name=c.id, version="1", kind="control")
            for c in await db.scalars(select(Control))
        ]
    search = Hybrid(sessions, embeddings(cfg), cfg.embedding_id, encoder(cfg.encoder_dir))

    async def record(stage, **payload):
        if stage == "retrieved":
            contexts[:] = [s["text"] for s in payload["sources"]]

    contexts = []
    async with AsyncPostgresSaver.from_conn_string(cfg.database.replace("+psycopg", "")) as saver:
        await saver.setup()
        source = Path(__file__).with_name("scenarios.json")
        if not source.exists():
            source = Path(__file__).parents[1] / "frontend/lib/scenarios.json"
        for case in json.loads(source.read_text()):
            data = Submission(**case)
            report = await analyze(data, cfg, refs, search, record, saver, str(uuid4()))
            result = await scorer.ascore(
                user_input=data.scenario,
                retrieved_contexts=contexts,
                response=" ".join(r["justification"] for r in report["controls"]),
            )
            print(
                json.dumps(
                    {
                        "case": data.title,
                        "faithfulness": result.value,
                        "recommendation": report["recommendation"],
                    }
                )
            )
    await client.close()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(evaluate())
