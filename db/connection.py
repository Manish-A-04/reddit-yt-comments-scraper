"""
Async PostgreSQL connection pool via asyncpg.
Call init_db() once at startup, get_pool() everywhere else.
"""

from __future__ import annotations

import asyncpg
from rich.console import Console

from config import settings

console = Console()

_pool: asyncpg.Pool | None = None


async def init_db() -> asyncpg.Pool:
    """Create the connection pool and apply the schema if tables don't exist."""
    global _pool

    _pool = await asyncpg.create_pool(
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
        user=settings.db_user,
        password=settings.db_password,
        min_size=2,
        max_size=10,
        command_timeout=60,
    )

    # Apply schema (idempotent — uses CREATE TABLE IF NOT EXISTS)
    schema_path = __file__.replace("connection.py", "schema.sql").replace("\\", "/")
    try:
        with open(schema_path, "r", encoding="utf-8") as f:
            schema_sql = f.read()
        async with _pool.acquire() as conn:
            await conn.execute(schema_sql)
    except FileNotFoundError:
        console.print("[yellow]Warning: schema.sql not found, skipping auto-apply.[/yellow]")

    return _pool


async def get_pool() -> asyncpg.Pool:
    """Return the active pool; raises RuntimeError if not initialized."""
    if _pool is None:
        raise RuntimeError("Database pool not initialized. Call init_db() first.")
    return _pool


async def close_db() -> None:
    """Gracefully close the connection pool."""
    global _pool
    if _pool:
        await _pool.close()
        _pool = None
