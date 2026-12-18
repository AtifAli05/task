import asyncio
import hashlib
import json
import time
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import Depends, FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy import func, select

from app import health, repository, revisions, service
from app.auth import oidc
from app.config import Principal, Settings, settings
from app.documents import Upload, ingest, pdf_report
from app.domain import TERMINAL, Rejected, Review, Submission
from app.governance import compare
from app.observability import configure, log, span
from app.storage import Control, Document, connect


def error(code: str, status: int):
    return JSONResponse({"detail": code}, status_code=status)


async def authenticate(
    request: Request,
    auth: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False)),
) -> Principal:
    if not auth:
        raise Rejected("unauthorized")
    if request.app.state.config.oidc_issuer:
        return await oidc(request.app.state.config, auth.credentials)
    digest = hashlib.sha256(auth.credentials.encode()).hexdigest()
    principal = request.app.state.config.principals.get(digest)
    if not principal:
        raise Rejected("unauthorized")
    return principal


def create_app(config: Settings | None = None):
    config = config or settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configure(config, "api")
        engine, app.state.sessions = connect(config.database)
        app.state.redis = Redis.from_url(config.broker, socket_timeout=2, socket_connect_timeout=2)
        try:
            yield
        finally:
            await app.state.redis.aclose()
            await engine.dispose()

    api = FastAPI(
        title="SentinelAI", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None
    )
    api.state.config = config
    api.include_router(health.router)

    @api.middleware("http")
    async def boundary(request: Request, call_next):
        request_id = str(uuid4())
        start = time.monotonic()
        if request.method == "POST":
            size = request.headers.get("content-length", "")
            if (
                not size.isdigit()
                or len(size) > 7
                or int(size)
                > (4100000 if request.url.path in {"/api/knowledge", "/api/extract"} else 100000)
            ):
                return error("body_limit", 413)
        with span("http.request") as current:
            try:
                response = await call_next(request)
            except Exception as exc:
                log("request_failed", request_id=request_id, kind=type(exc).__name__)
                response = error("service_unavailable", 503)
            route = getattr(request.scope.get("route"), "path", "unknown")
            current.set_attribute("http.route", route)
            current.set_attribute("http.response.status_code", response.status_code)
            log(
                "request",
                request_id=request_id,
                route=route,
                status=response.status_code,
                ms=round(1000 * (time.monotonic() - start)),
            )
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            return response

    @api.exception_handler(Rejected)
    async def rejected(request, exc):
        code = str(exc)
        return error(
            code,
            {
                "unauthorized": 401,
                "forbidden": 403,
                "not_found": 404,
                "invalid_state": 409,
                "rate_limited": 429,
                "not_configured": 503,
            }.get(code, 422),
        )

    @api.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return error("invalid_input", 422)

    async def configured(db):
        from app.governance import IDS

        return bool(
            config.model_key.get_secret_value()
            and await db.scalar(
                select(func.count()).select_from(Control).where(Control.id.in_(IDS))
            )
            == len(IDS)
        )

    async def authorize_submission(db, user):
        if user.role != "analyst":
            raise Rejected("forbidden")
        if not await configured(db):
            raise Rejected("not_configured")
        bucket = f"submit:{user.org}:{user.actor}:{int(time.time()) // 60}"
        async with api.state.redis.pipeline() as pipe:
            count, _ = await pipe.incr(bucket).expire(bucket, 120).execute()
        if count > 10:
            raise Rejected("rate_limited")

    @api.get("/api/me")
    async def identity(user: Principal = Depends(authenticate)):
        async with api.state.sessions() as db:
            return {**user.model_dump(), "configured": await configured(db)}

    @api.get("/api/assessments")
    async def assessments(user: Principal = Depends(authenticate)):
        async with api.state.sessions() as db:
            return await repository.recent(db, user.org)

    @api.post("/api/assessments", status_code=202)
    async def create(data: Submission, user: Principal = Depends(authenticate)):
        async with api.state.sessions.begin() as db:
            await authorize_submission(db, user)
            item = await service.submit(db, user, data)
            return {"id": item.id, "state": item.state}

    @api.get("/api/assessments/{key}")
    async def detail(key: str, user: Principal = Depends(authenticate)):
        async with api.state.sessions() as db:
            item = await repository.fetch(db, user.org, key)
            if not item:
                raise Rejected("not_found")
            events = await repository.history(db, user.org, key)
            baseline = next((s for s in item.snapshots or [] if s["stage"] == "baseline"), None)
            return {
                "comparison": compare(baseline["report"], item.report)
                if baseline and item.report
                else [],
                "questions": (item.clarification or {}).get("questions", {})
                if item.state == "awaiting_clarification"
                else {},
                "integrity": repository.verify(item, events),
                **{
                    k: getattr(item, k)
                    for k in (
                        "id",
                        "title",
                        "state",
                        "created",
                        "author",
                        "payload",
                        "plan",
                        "sources",
                        "report",
                        "review",
                        "failure",
                        "parent_id",
                        "revision",
                        "snapshots",
                    )
                },
                "events": events,
            }

    @api.post("/api/assessments/{key}/answers", status_code=202)
    async def answer(key: str, data: revisions.Answers, user: Principal = Depends(authenticate)):
        async with api.state.sessions.begin() as db:
            item = await revisions.answer(db, user, key, data)
            return {"id": item.id, "state": item.state}

    @api.post("/api/assessments/{key}/override")
    async def override(key: str, data: revisions.Override, user: Principal = Depends(authenticate)):
        async with api.state.sessions.begin() as db:
            item = await revisions.override(db, user, key, data)
            return {"id": item.id, "state": item.state}

    @api.post("/api/assessments/{key}/reassess", status_code=202)
    async def reassess(key: str, data: Submission, user: Principal = Depends(authenticate)):
        async with api.state.sessions.begin() as db:
            await authorize_submission(db, user)
            item = await revisions.reassess(db, user, key, data)
            return {"id": item.id, "state": item.state}

    @api.post("/api/assessments/{key}/review")
    async def review(key: str, data: Review, user: Principal = Depends(authenticate)):
        async with api.state.sessions.begin() as db:
            item = await service.review(db, user, key, data)
            return {"state": item.state}

    @api.get("/api/assessments/{key}/events")
    async def stream(
        key: str, request: Request, after: int = 0, user: Principal = Depends(authenticate)
    ):
        async with api.state.sessions() as db:
            if not await repository.fetch(db, user.org, key):
                raise Rejected("not_found")

        async def generate():
            cursor = after
            for tick in range(120):
                if await request.is_disconnected():
                    return
                async with api.state.sessions() as db:
                    events = await repository.history(db, user.org, key, cursor)
                for event in events:
                    cursor = event["seq"]
                    yield f"id: {cursor}\ndata: {json.dumps(jsonable_encoder(event))}\n\n"
                    if event["stage"] in TERMINAL:
                        return
                if tick % 10 == 0:
                    yield ": keepalive\n\n"
                await asyncio.sleep(1)

        return StreamingResponse(
            generate(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
        )

    @api.post("/api/extract")
    async def evidence(data: Upload, user: Principal = Depends(authenticate)):
        from app.documents import extract

        if user.role != "analyst":
            raise Rejected("forbidden")
        try:
            version, parts = await asyncio.to_thread(extract, data.content)
        except FileNotFoundError as e:
            raise Rejected("ocr_unavailable") from e
        except Exception as e:
            raise Rejected("invalid_or_restricted_document") from e
        text = "\n".join(f"[page {page}] {body}" for page, _, body in parts)
        if len(text) > 16000:
            raise Rejected("evidence_too_long")
        return {"evidence": text, "evidence_name": data.name[:90] + "-" + version[:16] + ".txt"}

    @api.get("/api/knowledge")
    async def library(user: Principal = Depends(authenticate)):
        async with api.state.sessions() as db:
            controls = [
                {"id": c.id, "text": c.requirement}
                for c in await db.scalars(select(Control).order_by(Control.id))
            ]
            docs = await db.scalars(
                select(Document).where(Document.org == user.org).order_by(Document.active.desc())
            )
            return {
                "controls": controls,
                "documents": [
                    {
                        "name": d.source["name"],
                        "version": d.source["version"],
                        "active": d.active,
                        "domain": d.domain,
                    }
                    for d in docs
                ],
            }

    @api.post("/api/knowledge")
    async def upload(data: Upload, user: Principal = Depends(authenticate)):
        return await ingest(data, user, config, api.state.sessions)

    @api.get("/api/assessments/{key}/pdf")
    async def export(key: str, user: Principal = Depends(authenticate)):
        data = await detail(key, user)
        if not data["report"] or data["integrity"] == "invalid":
            raise Rejected("invalid_state")
        return Response(await asyncio.to_thread(pdf_report, data), media_type="application/pdf")

    return api


app = create_app()
