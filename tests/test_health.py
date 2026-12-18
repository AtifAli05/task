from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.health import router


def test_probes_fail_closed_without_dependencies():
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    assert client.get("/health/live").json() == {"status": "alive"}
    assert client.get("/health/ready").status_code == 503
