import asyncio
import json
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from pydantic import TypeAdapter
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.domain import Plan, Reference, Rejected, Source
from app.governance import RETRIEVAL
from app.guardrails import screen
from app.providers import Embedder, embeddings
from app.storage import Document, connect


class Retriever(Protocol):
    async def search(self, plan: Plan) -> list[Source]: ...


class CrossEncoder:
    def __init__(self, path: str):
        import openvino as ov
        from tokenizers import Tokenizer

        self.tokenizer = Tokenizer.from_file(str(Path(path) / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=512)
        self.tokenizer.enable_padding()
        self.session = ov.Core().compile_model(
            str(Path(path) / "model.onnx"), "CPU", {"INFERENCE_NUM_THREADS": 2}
        )

    def score(self, query: str, documents: list[str]) -> list[float]:
        import numpy as np

        tokens = self.tokenizer.encode_batch([(query, d) for d in documents])
        inputs = {
            "input_ids": [t.ids for t in tokens],
            "attention_mask": [t.attention_mask for t in tokens],
            "token_type_ids": [t.type_ids for t in tokens],
        }
        values = {key: np.asarray(value, dtype=np.int64) for key, value in inputs.items()}
        return self.session(values)[0].reshape(-1).tolist()


@lru_cache(maxsize=1)
def encoder(path: str):
    return CrossEncoder(path)


def fuse(*rankings: list[Document]) -> list[Document]:
    scores = {}
    docs = {}
    for ranking in rankings:
        for rank, doc in enumerate(ranking, 1):
            docs[doc.id] = doc
            scores[doc.id] = scores.get(doc.id, 0) + 1 / (RETRIEVAL["rrf_k"] + rank)
    return [
        docs[key] for key in sorted(scores, key=scores.get, reverse=True)[: RETRIEVAL["candidates"]]
    ]


class Hybrid:
    def __init__(
        self,
        sessions: async_sessionmaker,
        embed: Embedder | None,
        embedding_id: str,
        model: CrossEncoder | None,
        org: str | None = None,
        encoder_dir: str = "/models",
    ):
        self.org = org
        self.encoder_dir = encoder_dir
        self.sessions, self.embed, self.embedding_id, self.model = (
            sessions,
            embed,
            embedding_id,
            model,
        )

    async def search(self, plan: Plan) -> list[Source]:
        if self.embed is None:
            return []
        base = select(Document).where(
            Document.active,
            (Document.org.is_(None) | (Document.org == self.org)),
            ~Document.id.like("AI-%"),
            Document.embedding_id == self.embedding_id,
            Document.domain.in_(plan.domains),
        )
        if not plan.use_policy:
            base = base.where(Document.kind == "control")
        tokens = func.to_tsvector("english", Document.content)
        query = func.plainto_tsquery("english", plan.query)
        async with self.sessions() as db:
            if not await db.scalar(base.with_only_columns(Document.id).limit(1)):
                return []
        vector = await self.embed.aembed_query(plan.query)
        async with self.sessions() as db:
            dense = list(
                await db.scalars(
                    base.order_by(Document.embedding.cosine_distance(vector)).limit(
                        RETRIEVAL["candidates"]
                    )
                )
            )
            lexical = list(
                await db.scalars(
                    base.where(tokens.op("@@")(query))
                    .order_by(func.ts_rank(tokens, query).desc())
                    .limit(RETRIEVAL["candidates"])
                )
            )
        docs = fuse(dense, lexical)
        if not docs:
            raise Rejected("no_applicable_controls")
        model = self.model or await asyncio.to_thread(encoder, self.encoder_dir)
        scores = await asyncio.to_thread(model.score, plan.query, [d.content for d in docs])
        ranked = [
            d
            for _, d in sorted(
                zip(scores, docs, strict=True), key=lambda pair: pair[0], reverse=True
            )
        ]
        chosen = ranked[: RETRIEVAL["limit"]]
        if not any(d.kind == "control" for d in chosen):
            control = next((d for d in ranked if d.kind == "control"), None)
            if not control:
                raise Rejected("no_applicable_controls")
            chosen[-1] = control
        return [Source.model_validate(d.source) for d in chosen]


async def index():
    cfg = settings()
    if not cfg.can_embed:
        raise SystemExit("EMBED_KEY is required")
    docs = TypeAdapter(list[Reference]).validate_python(
        json.loads(Path(cfg.corpus).read_text(encoding="utf8"))
    )
    if (
        not docs
        or len({d.id for d in docs}) != len(docs)
        or any(d.id in {"scenario", "evidence"} for d in docs)
    ):
        raise ValueError("Invalid source identifiers")
    from app.storage import Control

    engine, sessions = connect(cfg.database)
    async with sessions() as db:
        docs = [d for d in docs if not d.id.startswith("EX-")]
        docs.extend(
            Reference(
                id=c.id,
                name="Acme Financial Services / " + c.id,
                kind="control",
                domain="governance",
                version="1",
                text=c.requirement,
            )
            for c in await db.scalars(select(Control))
        )
    await engine.dispose()
    texts = [f"{d.name} {d.text}" for d in docs]
    for content in texts:
        screen(content)
    vectors = await embeddings(cfg).aembed_documents(texts)
    engine, sessions = connect(cfg.database)
    try:
        async with sessions.begin() as db:
            await db.execute(delete(Document).where(Document.org.is_(None)))
            for ref, content, vector in zip(docs, texts, vectors, strict=True):
                db.add(
                    Document(
                        id=ref.id,
                        kind=ref.kind,
                        domain=ref.domain,
                        content=content,
                        source=ref.model_dump(exclude={"domain"}),
                        embedding_id=cfg.embedding_id,
                        embedding=vector,
                    )
                )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(index())
