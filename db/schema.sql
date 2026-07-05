-- CommentHarvest PostgreSQL Schema
-- Run automatically via Docker entrypoint or manually: psql -d comment_harvest -f db/schema.sql

-- Enable UUID generation
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ─── Scrape Sessions ─────────────────────────────────────────────────────────
-- One record per user-initiated scrape job
CREATE TABLE IF NOT EXISTS scrape_sessions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    query           TEXT NOT NULL,
    platform        TEXT NOT NULL CHECK (platform IN ('reddit', 'youtube', 'both')),
    started_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at    TIMESTAMPTZ,
    total_fetched   INTEGER NOT NULL DEFAULT 0,
    status          TEXT NOT NULL DEFAULT 'running'
                        CHECK (status IN ('running', 'completed', 'failed', 'cancelled')),
    error_message   TEXT,
    config          JSONB NOT NULL DEFAULT '{}'   -- snapshot of settings used
);

CREATE INDEX IF NOT EXISTS idx_sessions_status  ON scrape_sessions(status);
CREATE INDEX IF NOT EXISTS idx_sessions_query   ON scrape_sessions USING GIN (to_tsvector('english', query));

-- ─── Posts / Videos ──────────────────────────────────────────────────────────
-- Reddit submissions or YouTube videos that matched the search query
CREATE TABLE IF NOT EXISTS posts (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id      UUID NOT NULL REFERENCES scrape_sessions(id) ON DELETE CASCADE,
    platform        TEXT NOT NULL CHECK (platform IN ('reddit', 'youtube')),
    platform_id     TEXT NOT NULL,          -- Reddit post ID or YouTube video ID
    title           TEXT,
    url             TEXT,
    author          TEXT,
    score           INTEGER DEFAULT 0,      -- upvotes (Reddit) or like_count (YT)
    created_utc     TIMESTAMPTZ,
    comment_count   INTEGER DEFAULT 0,      -- total available on platform
    metadata        JSONB NOT NULL DEFAULT '{}',  -- subreddit, channel, duration, etc.
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE (platform, platform_id)          -- deduplication across sessions
);

CREATE INDEX IF NOT EXISTS idx_posts_platform     ON posts(platform);
CREATE INDEX IF NOT EXISTS idx_posts_session      ON posts(session_id);
CREATE INDEX IF NOT EXISTS idx_posts_created_utc  ON posts(created_utc DESC);

-- ─── Comments ─────────────────────────────────────────────────────────────────
-- Core table — where all scraped text lives
CREATE TABLE IF NOT EXISTS comments (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    post_id         UUID NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    platform_id     TEXT NOT NULL UNIQUE,   -- e.g., "reddit_abc123", "yt_xyz789"
    parent_id       TEXT,                   -- platform_id of parent comment (NULL = top-level)
    depth           INTEGER NOT NULL DEFAULT 0,  -- 0 = top-level, 1 = reply, 2+ = nested
    author          TEXT,
    body            TEXT NOT NULL,          -- raw original text
    body_cleaned    TEXT,                   -- cleaned version for training
    score           INTEGER DEFAULT 0,
    created_utc     TIMESTAMPTZ,
    language        TEXT,                   -- ISO 639-1 code (detected by langdetect)
    is_deleted      BOOLEAN NOT NULL DEFAULT FALSE,
    content_hash    TEXT,                   -- sha256 prefix for content dedup
    metadata        JSONB NOT NULL DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Performance indexes
CREATE INDEX IF NOT EXISTS idx_comments_post_id       ON comments(post_id);
CREATE INDEX IF NOT EXISTS idx_comments_language      ON comments(language);
CREATE INDEX IF NOT EXISTS idx_comments_depth         ON comments(depth);
CREATE INDEX IF NOT EXISTS idx_comments_score         ON comments(score DESC);
CREATE INDEX IF NOT EXISTS idx_comments_content_hash  ON comments(content_hash);
CREATE INDEX IF NOT EXISTS idx_comments_created_utc   ON comments(created_utc DESC);
-- Full-text search on comment body
CREATE INDEX IF NOT EXISTS idx_comments_body_fts
    ON comments USING GIN (to_tsvector('simple', body));
-- JSONB index for metadata queries
CREATE INDEX IF NOT EXISTS idx_comments_metadata
    ON comments USING GIN (metadata);

-- ─── Training Exports ──────────────────────────────────────────────────────────
-- Tracks every export run for reproducibility
CREATE TABLE IF NOT EXISTS training_exports (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    format          TEXT NOT NULL CHECK (format IN ('jsonl', 'csv', 'hf_dataset')),
    filter_config   JSONB NOT NULL DEFAULT '{}',  -- language, min_score, date_range, etc.
    file_path       TEXT,
    record_count    INTEGER NOT NULL DEFAULT 0
);

-- ─── Useful Views ──────────────────────────────────────────────────────────────
CREATE OR REPLACE VIEW comment_stats AS
SELECT
    p.platform,
    p.platform_id,
    p.title,
    COUNT(c.id)                          AS total_comments,
    COUNT(c.id) FILTER (WHERE c.depth = 0) AS top_level_comments,
    COUNT(DISTINCT c.language)           AS language_count,
    AVG(c.score)::NUMERIC(10,2)          AS avg_score,
    MAX(c.score)                         AS max_score
FROM posts p
LEFT JOIN comments c ON c.post_id = p.id
GROUP BY p.id, p.platform, p.platform_id, p.title;

CREATE OR REPLACE VIEW language_breakdown AS
SELECT
    language,
    COUNT(*) AS comment_count,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS percentage
FROM comments
WHERE language IS NOT NULL
GROUP BY language
ORDER BY comment_count DESC;
