"""Loopback server using the application's psycopg-compatible asyncio policy."""

import asyncio
import sys

import uvicorn

if __name__ == "__main__":
    config = uvicorn.Config(
        "app.main:app", host="127.0.0.1", port=int(sys.argv[1]), access_log=False
    )
    asyncio.run(uvicorn.Server(config).serve())
