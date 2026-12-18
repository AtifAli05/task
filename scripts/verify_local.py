"""Disposable loopback integration suite with operator-provided PostgreSQL + pgvector and Redis."""

import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

from smoke import port, root


def main():
    pg = Path(os.environ["PG_BIN"]).resolve()
    redis = Path(os.environ["REDIS_BIN"]).resolve()
    exe = ".exe" if os.name == "nt" else ""
    password = secrets.token_hex(24)
    dbport = str(port())
    brokerport = str(port())
    env = {
        **os.environ,
        "DB_HOST": "127.0.0.1",
        "REDIS_HOST": "127.0.0.1",
        "POSTGRES_PASSWORD": password,
        "PGPASSWORD": password,
        "REDIS_PASSWORD": secrets.token_hex(24),
        "DB_PORT": dbport,
        "REDIS_PORT": brokerport,
        "INTEGRATION": "1",
        "PYTHONPATH": str(root / "backend"),
        "MODEL_KEY": "",
        "EMBED_KEY": "",
        "LANGSMITH_KEY": "",
        "OTEL_ENDPOINT": "",
    }
    with tempfile.TemporaryDirectory(dir=root / ".local") as tmp:

        def run(*args, cwd=tmp):
            if "start" in args:
                subprocess.run(
                    args,
                    cwd=cwd,
                    env=env,
                    check=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                return
            result = subprocess.run(
                args,
                cwd=cwd,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            print(result.stdout.decode(errors="replace"), flush=True)
            result.check_returncode()

        def pgtool(name):
            return pg / (name + exe)

        Path(tmp, "pw").write_text(password)
        Path(tmp, "test.conf").write_text(
            f'bind 127.0.0.1\nport {brokerport}\nrequirepass {env["REDIS_PASSWORD"]}\nsave ""\n'
        )
        run(
            pgtool("initdb"),
            "-D",
            "data",
            "-U",
            "sentinel",
            "-A",
            "scram-sha-256",
            "--pwfile=pw",
            "--encoding=UTF8",
            "--no-locale",
        )
        run(
            pgtool("pg_ctl"),
            "-D",
            "data",
            "-l",
            "pg.log",
            "-o",
            f"-p {dbport} -h 127.0.0.1",
            "-w",
            "start",
        )
        try:
            run(pgtool("createdb"), "-h", "127.0.0.1", "-p", dbport, "-U", "sentinel", "sentinel")
            broker = subprocess.Popen(
                [redis, "test.conf"],
                cwd=tmp,
                env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            try:
                for args in [
                    ["alembic", "upgrade", "head"],
                    ["alembic", "check"],
                    ["pytest", "../tests", "-q", "--tb=short"],
                    ["alembic", "downgrade", "base"],
                ]:
                    run(sys.executable, "-m", *args, cwd=root / "backend")
            finally:
                broker.terminate()
                broker.wait(timeout=10)
        finally:
            run(pgtool("pg_ctl"), "-D", "data", "-m", "fast", "-w", "stop")


if __name__ == "__main__":
    main()
