import asyncio
import time

from celery import Celery
from celery.signals import worker_process_init
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from sqlalchemy import select

from app import service
from app.acme import analyze
from app.config import settings
from app.domain import Rejected, Source, Submission
from app.governance import PROMPT, RETRIEVAL
from app.observability import configure, log, send_trace, span
from app.providers import embeddings
from app.retrieval import Hybrid
from app.storage import Control, connect

cfg = settings()
celery = Celery("sentinel", broker=cfg.broker)
celery.conf.update(
    task_ignore_result=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_time_limit=540,
    accept_content=["json"],
    task_serializer="json",
    broker_connection_timeout=5,
)


@worker_process_init.connect
def initialize(**kwargs):
    configure(cfg, "worker")


async def execute(org: str, key: str):
    engine, sessions = connect(cfg.database)
    try:
        async with sessions.begin() as db:
            item = await service.claim(
                db,
                org,
                key,
                model=cfg.model_name,
                provider=cfg.model_provider,
                embedding=cfg.embedding_id,
                reranker=RETRIEVAL["reranker"],
                prompt=PROMPT,
            )
        if not item:
            return

        async def emit(stage, **details):
            async with sessions.begin() as db:
                await service.progress(db, org, key, item.attempts, stage, **details)
            log("progress", assessment=key, stage=stage)

        started = time.monotonic()
        try:
            with span("assessment"):
                if not (cfg.model_key.get_secret_value()):
                    raise Rejected("not_configured")
                retrieval = Hybrid(
                    sessions,
                    embeddings(cfg) if cfg.can_embed else None,
                    cfg.embedding_id,
                    None,
                    org,
                    cfg.encoder_dir,
                )
                async with sessions() as db:
                    refs = [
                        Source(
                            id=c.id,
                            name="Acme Financial Services / " + c.id,
                            kind="control",
                            version="1",
                            text=c.requirement,
                        )
                        for c in await db.scalars(select(Control).order_by(Control.id))
                    ]
                pending = item.clarification or {}
                async with AsyncPostgresSaver.from_conn_string(
                    cfg.database.replace("+psycopg", "")
                ) as saver:
                    await saver.setup()
                    await analyze(
                        Submission.model_validate(item.payload),
                        cfg,
                        refs,
                        retrieval,
                        emit,
                        saver,
                        pending.get("thread", f"{org}:{key}:{item.attempts}"),
                        interactive=True,
                        answers=pending.get("answers"),
                        checkpoint=pending.get("checkpoint"),
                    )
        except Exception as exc:
            code = str(exc) if isinstance(exc, Rejected) else "processing_error"
            log("assessment_error", assessment=key, kind=type(exc).__name__)
            if code != "stale_claim":
                await emit("failed", code=code)
        else:
            await asyncio.to_thread(send_trace, cfg, "assessment", time.monotonic() - started)
    finally:
        await engine.dispose()


@celery.task(name="sentinel.assess")
def assess(org: str, key: str):
    asyncio.run(execute(org, key))


async def dispatch():
    configure(cfg, "dispatcher")
    engine, sessions = connect(cfg.database)
    try:
        while True:
            try:
                async with sessions.begin() as db:
                    jobs = await service.dispatch_batch(db)
                for org, key in jobs:
                    await asyncio.to_thread(assess.delay, org, key)
            except Exception as exc:
                log("dispatch_error", kind=type(exc).__name__)
            await asyncio.sleep(2)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(dispatch())
