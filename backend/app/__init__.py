"""SentinelAI security assessment service."""

import asyncio
import sys

# Psycopg's asynchronous connections require selector-based sockets on Python 3.12.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
