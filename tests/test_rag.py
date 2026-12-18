import base64
import io
import os
from pathlib import Path

import pytest
from reportlab.pdfgen.canvas import Canvas
from sqlalchemy import select

from app.config import Principal, settings
from app.documents import Upload, ingest
from app.domain import Plan, Rejected
from app.providers import embeddings
from app.retrieval import Hybrid, encoder, index
from app.storage import Document, connect


@pytest.mark.skipif(
    os.getenv("INTEGRATION") != "1"
    or not (Path(os.getenv("ENCODER_DIR", "")) / "embedding/model_quantized.onnx").exists(),
    reason="requires disposable database and pinned embedding",
)
async def test_real_local_rag_and_tenant_versions(monkeypatch):
    cfg = settings()
    monkeypatch.setattr(cfg, "embed_provider", "local")
    monkeypatch.setattr(
        cfg, "corpus", str(Path(__file__).parents[1] / "knowledge_base/controls.json")
    )
    await index()
    engine, sessions = connect(cfg.database)
    user = Principal(org="a", actor="owner", role="reviewer")

    def doc(text):
        buf = io.BytesIO()
        canvas = Canvas(buf)
        canvas.drawString(80, 700, text)
        canvas.save()
        return Upload(
            name="policy.pdf", domain="identity", content=base64.b64encode(buf.getvalue()).decode()
        )

    policy = doc("Require multifactor authentication for all privileged accounts.")
    with pytest.raises(Rejected):
        await ingest(policy, user.model_copy(update={"role": "analyst"}), cfg, sessions)
    await ingest(
        doc("Previous privileged account policy requires annual review."), user, cfg, sessions
    )
    result = await ingest(policy, user, cfg, sessions)
    async with sessions() as db:
        assert len(list(await db.scalars(select(Document).where(Document.id.like("AI-%"))))) == 8
        assert (
            len(
                list(await db.scalars(select(Document).where(Document.org == "a", Document.active)))
            )
            == 1
        )
    for tenant in ["a", "b"]:
        results = await Hybrid(
            sessions, embeddings(cfg), cfg.embedding_id, encoder(cfg.encoder_dir), tenant
        ).search(
            Plan(
                domains=["identity"],
                use_policy=True,
                query="privileged accounts",
                rationale="Access review",
            )
        )
        assert any(s.version == result["version"] for s in results) == (tenant == "a")
    await engine.dispose()
