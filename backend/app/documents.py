import asyncio
import base64
import hashlib
import io
import re
import subprocess
import threading
from uuid import uuid4
from xml.sax.saxutils import escape

import pypdfium2 as pdfium
from pydantic import Field
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate
from sqlalchemy import func, select, update

from app.domain import Contract, Domain, Rejected, Source
from app.guardrails import mask, screen
from app.providers import embeddings
from app.storage import Document

pdf_lock = threading.Lock()


class Upload(Contract):
    name: str = Field(pattern=r"^[\w .-]{1,100}\.pdf$")
    domain: Domain
    content: str = Field(max_length=4000000)


def chunks(pages):
    for page, body in enumerate(pages, 1):
        section = ""
        for block in re.split(r"\n\s*\n|(?=^#{1,4} |^\d+\.\d* [A-Z])", body, flags=re.M):
            block = block.strip()
            if not block:
                continue
            first = block.splitlines()[0]
            if first.startswith("#") or re.match(r"^\d+\.", first):
                section = first[:110]
            while block:
                cut = len(block) if len(block) <= 1100 else max(block.rfind(" ", 700, 1100), 700)
                yield page, section, block[:cut]
                block = block[cut:].strip()


def extract(content):
    raw = base64.b64decode(content, validate=True)
    if not raw.startswith(b"%PDF-"):
        raise Rejected("invalid_pdf")
    pages = []
    with pdf_lock, pdfium.PdfDocument(raw) as pdf:
        if not 1 <= len(pdf) <= 16:
            raise Rejected("page_limit")
        for page in pdf:
            text = page.get_textpage().get_text_range()
            if len(text.strip()) < 20:
                image = page.render(scale=min(3, 2000 / max(page.get_size()))).to_pil()
                buf = io.BytesIO()
                image.save(buf, "PNG")
                text = (
                    subprocess.run(
                        ["tesseract", "stdin", "stdout"],
                        input=buf.getvalue(),
                        capture_output=True,
                        timeout=10,
                        check=True,
                    )
                    .stdout.decode()
                    .strip()
                )
            screen(text)
            pages.append(mask(text))
    parts = list(chunks(pages))
    if not parts or len(parts) > 80:
        raise Rejected("chunk_limit")
    return hashlib.sha256(raw).hexdigest(), parts


async def ingest(upload, user, cfg, sessions):
    if user.role != "reviewer":
        raise Rejected("forbidden")
    if not cfg.can_embed:
        raise Rejected("not_configured")
    screen(upload.name)
    upload.name = mask(upload.name)
    try:
        version, parts = await asyncio.to_thread(extract, upload.content)
    except FileNotFoundError as e:
        raise Rejected("ocr_unavailable") from e
    except Exception as e:
        raise Rejected("invalid_or_restricted_document") from e
    vectors = await embeddings(cfg).aembed_documents([p[2] for p in parts])
    prefix = "doc-" + hashlib.sha256(f"{user.org}/{upload.name}".encode()).hexdigest()[:32] + "-"
    async with sessions.begin() as db:
        await db.execute(select(func.pg_advisory_xact_lock(func.hashtext(prefix))))
        await db.execute(
            update(Document)
            .where(Document.org == user.org, Document.id.startswith(prefix))
            .values(active=False)
        )
        for _i, ((page, heading, text), vector) in enumerate(zip(parts, vectors, strict=True)):
            src = Source(
                id=prefix + uuid4().hex,
                kind="policy",
                name=f"{upload.name} · p.{page} · {heading}",
                text=text,
                version=version,
            )
            db.add(
                Document(
                    id=src.id,
                    org=user.org,
                    kind="policy",
                    domain=upload.domain,
                    source=src.model_dump(),
                    content=text,
                    embedding=vector,
                    embedding_id=cfg.embedding_id,
                )
            )
    return {"version": version, "chunks": len(parts)}


def pdf_report(data):
    out = io.BytesIO()
    styles = getSampleStyleSheet()
    story = []

    def line(text, style="BodyText"):
        story.append(Paragraph(escape(str(text)), styles[style]))

    line("Acme Financial Services | SentinelAI", "Heading1")
    for key in ("title", "id", "state", "review", "integrity"):
        line(f"{key} - {data[key]}")
    report = data["report"]
    line(report["summary"], "Heading2")
    if "configuration" in report:
        cfg = report["configuration"]
        line(
            f"Policy {cfg['policy']['version']} / Prompt {cfg['prompt']} / Model {cfg['model']} / Embeddings {cfg['embedding']}"
        )
        for field, values in report["flow"].items():
            line(field + " - " + (", ".join(v["quote"] for v in values) or "Unknown"))
    for row in report.get("controls", report["findings"]):
        line(row.get("control_id", row.get("risk")), "Heading2")
        for k, v in row.items():
            if k not in ("facts", "guidance", "citations") and v is not None:
                line(f"{k} - {v}")
        for c in row["citations"]:
            line(c["source_id"] + " / " + c["quote"])
    for k in ["assumptions", "uncertainty", "missing_information"]:
        line(f"{k} - {report.get(k)}")
    for src in data["sources"]:
        line(f"{src['id']} / {src['name']} / {src['version']}")
    SimpleDocTemplate(out).build(story)
    return out.getvalue()
