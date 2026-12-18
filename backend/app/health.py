import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

router = APIRouter(prefix="/health")


@router.get("/live")
async def live():
    return {"status": "alive"}


@router.get("/ready")
async def ready(request: Request):
    resources = request.app.state
    try:
        async with asyncio.timeout(3):
            async with resources.sessions() as db:
                await db.execute(
                    text(
                        "SELECT a.audit_head, d.active, e.seq, c.id FROM assessments a, documents d, events e, controls c LIMIT 0"
                    )
                )
            if not await resources.redis.ping():
                raise RuntimeError("broker unavailable")
    except Exception:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ready"}
