"""
Database operations: sessions, posts, and comments.
All functions receive a pool or connection from asyncpg.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import asyncpg


# ─── Sessions ────────────────────────────────────────────────────────────────

async def create_session(
    pool: asyncpg.Pool,
    query: str,
    platform: str,
    config: dict,
) -> str:
    """Create a new scrape session and return its UUID as string."""
    row = await pool.fetchrow(
        """
        INSERT INTO scrape_sessions (query, platform, config)
        VALUES ($1, $2, $3)
        RETURNING id::text
        """,
        query, platform, json.dumps(config),
    )
    return row["id"]


async def update_session(
    pool: asyncpg.Pool,
    session_id: str,
    status: str,
    total_fetched: int = 0,
    error_message: str | None = None,
) -> None:
    await pool.execute(
        """
        UPDATE scrape_sessions
        SET status = $1,
            total_fetched = $2,
            completed_at = CASE WHEN $1 IN ('completed','failed','cancelled')
                                THEN NOW() ELSE NULL END,
            error_message = $3
        WHERE id = $4::uuid
        """,
        status, total_fetched, error_message, session_id,
    )


# ─── Posts ────────────────────────────────────────────────────────────────────

async def upsert_post(
    pool: asyncpg.Pool,
    session_id: str,
    platform: str,
    platform_id: str,
    title: str | None,
    url: str | None,
    author: str | None,
    score: int,
    created_utc: datetime | None,
    comment_count: int,
    metadata: dict,
) -> str | None:
    """
    Insert a post, ignore if duplicate (same platform + platform_id).
    Returns the UUID of the post row (new or existing).
    """
    row = await pool.fetchrow(
        """
        INSERT INTO posts
            (session_id, platform, platform_id, title, url, author,
             score, created_utc, comment_count, metadata)
        VALUES
            ($1::uuid, $2, $3, $4, $5, $6, $7, $8, $9, $10)
        ON CONFLICT (platform, platform_id)
            DO UPDATE SET
                score         = EXCLUDED.score,
                comment_count = EXCLUDED.comment_count
        RETURNING id::text
        """,
        session_id, platform, platform_id, title, url, author,
        score, created_utc, comment_count, json.dumps(metadata),
    )
    return row["id"] if row else None


# ─── Comments ─────────────────────────────────────────────────────────────────

async def bulk_insert_comments(
    pool: asyncpg.Pool,
    post_id: str,
    comments: list[dict],
) -> int:
    """
    Bulk-insert comments using asyncpg executemany.
    Skips duplicates via ON CONFLICT DO NOTHING.
    Returns the number of rows actually inserted.
    """
    if not comments:
        return 0

    rows = [
        (
            post_id,
            c["platform_id"],
            c.get("parent_id"),
            c.get("depth", 0),
            c.get("author"),
            c["body"],
            c.get("body_cleaned"),
            c.get("score", 0),
            c.get("created_utc"),
            c.get("language"),
            c.get("is_deleted", False),
            c.get("content_hash"),
            json.dumps(c.get("metadata", {})),
        )
        for c in comments
    ]

    async with pool.acquire() as conn:
        result = await conn.executemany(
            """
            INSERT INTO comments
                (post_id, platform_id, parent_id, depth, author,
                 body, body_cleaned, score, created_utc, language,
                 is_deleted, content_hash, metadata)
            VALUES
                ($1::uuid, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
            ON CONFLICT (platform_id) DO NOTHING
            """,
            rows,
        )

    return len(comments)


# ─── Stats & Queries ──────────────────────────────────────────────────────────

async def get_db_stats(pool: asyncpg.Pool) -> dict:
    """Return high-level stats for the status command."""
    stats = {}

    stats["total_comments"] = await pool.fetchval("SELECT COUNT(*) FROM comments")
    stats["total_posts"] = await pool.fetchval("SELECT COUNT(*) FROM posts")
    stats["total_sessions"] = await pool.fetchval("SELECT COUNT(*) FROM scrape_sessions")

    lang_rows = await pool.fetch(
        "SELECT language, COUNT(*) as cnt FROM comments "
        "WHERE language IS NOT NULL GROUP BY language ORDER BY cnt DESC LIMIT 10"
    )
    stats["language_breakdown"] = [dict(r) for r in lang_rows]

    session_rows = await pool.fetch(
        "SELECT query, platform, status, total_fetched, started_at "
        "FROM scrape_sessions ORDER BY started_at DESC LIMIT 5"
    )
    stats["recent_sessions"] = [dict(r) for r in session_rows]

    return stats


async def fetch_comments_for_export(
    pool: asyncpg.Pool,
    language_filter: list[str] | None = None,
    min_score: int = 0,
    platform_filter: str | None = None,
    limit: int | None = None,
) -> list[dict]:
    """Fetch comments with optional filters for export."""
    conditions = ["c.is_deleted = FALSE", "c.body_cleaned IS NOT NULL"]
    params: list[Any] = []
    idx = 1

    if language_filter:
        conditions.append(f"c.language = ANY(${idx}::text[])")
        params.append(language_filter)
        idx += 1

    if min_score > 0:
        conditions.append(f"c.score >= ${idx}")
        params.append(min_score)
        idx += 1

    if platform_filter:
        conditions.append(f"p.platform = ${idx}")
        params.append(platform_filter)
        idx += 1

    where_clause = " AND ".join(conditions)
    limit_clause = f"LIMIT ${idx}" if limit else ""
    if limit:
        params.append(limit)

    query = f"""
        SELECT
            c.id::text, c.body, c.body_cleaned, c.language,
            c.score, c.depth, c.created_utc,
            p.platform, p.title AS post_title, p.url AS post_url
        FROM comments c
        JOIN posts p ON p.id = c.post_id
        WHERE {where_clause}
        ORDER BY c.score DESC
        {limit_clause}
    """

    rows = await pool.fetch(query, *params)
    return [dict(r) for r in rows]


async def record_export(
    pool: asyncpg.Pool,
    fmt: str,
    filter_config: dict,
    file_path: str,
    record_count: int,
) -> None:
    await pool.execute(
        """
        INSERT INTO training_exports (format, filter_config, file_path, record_count)
        VALUES ($1, $2, $3, $4)
        """,
        fmt, json.dumps(filter_config), file_path, record_count,
    )
