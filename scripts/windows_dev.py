"""Run the built workspace with local development binaries. Never expose beyond loopback."""

import argparse
import json
import os
import subprocess
import sys
import time
from contextlib import ExitStack

import httpx
from dotenv import dotenv_values
from smoke import port, prepare_web, root


def launch(check: bool, index: bool):
    tools = root / ".tools"
    local = root / ".local"
    pg = tools / "pg/pgserver/pginstall/bin"
    broker = tools / "Redis-7.4.11-Windows-x64-msys2/redis-server.exe"
    node = tools / "node/node.exe"
    backend = root / "backend"
    python = backend / ".venv/Scripts/python.exe"
    config = dotenv_values(root / ".env")
    if not all(
        x.exists()
        for x in [
            pg,
            broker,
            node,
            python,
            tools / "models/model.onnx",
            root / "frontend/.next/BUILD_ID",
            local / "tokens.json",
        ]
    ):
        raise SystemExit(
            "This launcher requires the prepared Windows development workspace. See docs/DEVELOPMENT.md."
        )
    api_port, db_port, queue_port = [str(port()) for _ in range(3)]
    web_port = str(port()) if check else config.get("WEB_PORT", "3000")
    state = local / "development"
    state.mkdir(exist_ok=True)
    db_password = config["POSTGRES_PASSWORD"]
    env = {
        **os.environ,
        "DB_HOST": "127.0.0.1",
        "DB_PORT": db_port,
        "REDIS_HOST": "127.0.0.1",
        "REDIS_PORT": queue_port,
        "ENCODER_DIR": str(tools / "models"),
        "CORPUS": str(root / "knowledge_base/controls.json"),
        "PYTHONPATH": str(backend),
    }
    if check:
        env.update(MODEL_KEY="", EMBED_KEY="", OTEL_ENDPOINT="", LANGSMITH_KEY="")
    flags = subprocess.CREATE_NO_WINDOW

    def dbtool(name, *args):
        subprocess.run(
            [pg / (name + ".exe"), *args],
            cwd=state,
            env={**os.environ, "PGPASSWORD": db_password},
            creationflags=flags,
            check=True,
        )

    with ExitStack() as stack:
        processes = []

        def child(name, cmd, cwd, environment):
            output = stack.enter_context((state / (name + ".log")).open("ab"))
            process = subprocess.Popen(
                cmd, cwd=cwd, env=environment, stdout=output, stderr=output, creationflags=flags
            )
            processes.append(process)

            def stop():
                if process.poll() is None:
                    process.terminate()
                    process.wait(12)

            stack.callback(stop)

        first = not (state / "data/PG_VERSION").exists()
        if first:
            password = state / "init-password"
            password.write_text(db_password)
            try:
                dbtool(
                    "initdb",
                    "-D",
                    "data",
                    "-U",
                    "sentinel",
                    "-A",
                    "scram-sha-256",
                    "--pwfile=init-password",
                    "--encoding=UTF8",
                    "--no-locale",
                )
            finally:
                password.unlink(missing_ok=True)
        dbtool(
            "pg_ctl",
            "-D",
            "data",
            "-l",
            "postgres.log",
            "-o",
            f"-p {db_port} -h 127.0.0.1",
            "-w",
            "start",
        )
        stack.callback(dbtool, "pg_ctl", "-D", "data", "-m", "fast", "-w", "stop")
        if first:
            dbtool("createdb", "-h", "127.0.0.1", "-p", db_port, "-U", "sentinel", "sentinel")
        (state / "redis.conf").write_text(
            f'bind 127.0.0.1\nport {queue_port}\nrequirepass {config["REDIS_PASSWORD"]}\nsave ""\n'
        )
        child("redis", [broker, "redis.conf"], state, os.environ.copy())
        subprocess.run(
            [python, "-m", "alembic", "upgrade", "head"], cwd=backend, env=env, check=True
        )
        if index:
            subprocess.run([python, "-m", "app.retrieval"], cwd=backend, env=env, check=True)
        child(
            "api",
            [python, "-m", "app.serve", api_port],
            backend,
            env,
        )
        if not check:
            child(
                "worker",
                [
                    python,
                    "-m",
                    "celery",
                    "-A",
                    "app.worker:celery",
                    "worker",
                    "--pool=solo",
                    "--concurrency=1",
                    "--loglevel=WARNING",
                ],
                backend,
                env,
            )
            child("dispatcher", [python, "-m", "app.worker"], backend, env)
        prepare_web()
        child(
            "web",
            [node, ".next/standalone/server.js"],
            root / "frontend",
            {
                **os.environ,
                "INTERNAL_API": f"http://127.0.0.1:{api_port}",
                "HOSTNAME": "127.0.0.1",
                "PORT": web_port,
                "NEXT_TELEMETRY_DISABLED": "1",
            },
        )
        url = f"http://127.0.0.1:{web_port}"
        with httpx.Client(base_url=url, trust_env=False) as client:
            for _ in range(60):
                if any(p.poll() is not None for p in processes):
                    raise RuntimeError("A local process exited. Check .local/development logs.")
                try:
                    if client.get("/health/ready").status_code == 200:
                        break
                except httpx.RequestError:
                    time.sleep(0.3)
                time.sleep(0.5)
            else:
                raise RuntimeError("Readiness timed out. Check .local/development logs.")
            if check:
                for role, token in json.loads((local / "tokens.json").read_text()).items():
                    headers = {"Authorization": "Bearer " + token}
                    assert client.get("/api/me", headers=headers).json()["role"] == (
                        "reviewer" if role == "oversight" else role
                    )
                    assert client.get("/api/assessments", headers=headers).status_code == 200
                assert len(client.get("/api/knowledge", headers=headers).json()["controls"]) == 8
                print(
                    "Readiness, all local identities, eight Acme controls and register passed through Next.js."
                )
                return
        print(f"SentinelAI is available at {url}. Press Ctrl+C to stop.", flush=True)
        while all(p.poll() is None for p in processes):
            time.sleep(1)
        raise RuntimeError("A local process exited. Check .local/development logs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    options = parser
    options.add_argument("--check", action="store_true")
    options.add_argument(
        "--index",
        action="store_true",
        help="Send the approved corpus to the configured embedding service.",
    )
    args = parser.parse_args()
    try:
        launch(args.check, args.index)
    except KeyboardInterrupt:
        sys.exit(0)
