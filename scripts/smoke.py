"""Check the built Next server and FastAPI without submitting any data."""

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

root = Path(__file__).resolve().parents[1]


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def prepare_web():
    build = root / "frontend/.next"
    shutil.copytree(build / "static", build / "standalone/.next/static", dirs_exist_ok=True)


def check():
    prepare_web()
    api, web = port(), port()
    processes = []
    env = {
        **os.environ,
        "INTERNAL_API": f"http://127.0.0.1:{api}",
        "NEXT_TELEMETRY_DISABLED": "1",
        "HOSTNAME": "127.0.0.1",
        "PORT": str(web),
    }
    try:
        for folder, cmd in [
            ("backend", [sys.executable, "-m", "app.serve", str(api)]),
            ("frontend", ["node", ".next/standalone/server.js"]),
        ]:
            processes.append(
                subprocess.Popen(
                    cmd,
                    cwd=root / folder,
                    env=env,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            )
        with httpx.Client(base_url=f"http://127.0.0.1:{web}", trust_env=False) as c:
            for _ in range(40):
                if any(p.poll() is not None for p in processes):
                    raise RuntimeError("A server failed to start")
                try:
                    if c.get("/health/live").status_code == 200:
                        break
                except httpx.RequestError:
                    time.sleep(0.3)
                time.sleep(0.5)
            else:
                raise RuntimeError("Servers did not become live")
            assert "Access your workspace" in c.get("/").text
            assert c.get("/health/live").json() == {"status": "alive"}
            assert c.get("/api/me").status_code == 401
            assert c.get("/api/unknown").status_code == 404
            print("Sign-in HTML, liveness, unauthorized request and proxy allowlist passed.")
    finally:
        for p in processes:
            p.terminate()
            p.wait(timeout=10)


if __name__ == "__main__":
    check()
