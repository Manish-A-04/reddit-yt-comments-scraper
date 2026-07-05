"""
YouTube comment scraper using yt-dlp.

No API key required. yt-dlp uses YouTube's internal youtubei/v1 endpoints
with proper session handling to avoid detection.

Strategy:
1. Search using yt-dlp's ytsearchN: extractor
2. For each video, extract comments via --write-comments / getcomments=True
3. Normalize and yield (video_meta, [comment, ...]) pairs
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import AsyncGenerator

from config import settings
from scrapers.stealth.rate_limiter import RateLimiter

logger = logging.getLogger(__name__)


def _ts_to_datetime(ts: int | float | None) -> datetime | None:
    if ts is None:
        return None
    try:
        return datetime.fromtimestamp(float(ts), tz=timezone.utc)
    except (ValueError, OSError, OverflowError):
        return None


class YouTubeScraper:
    """
    Async YouTube comment scraper powered by yt-dlp.

    All yt-dlp calls are run in a thread executor since yt-dlp is synchronous.
    yt-dlp handles:
      - YouTube auth tokens automatically
      - Session cookies
      - Pagination of comments
      - Retry on transient errors
    """

    def __init__(
        self,
        rate_limiter: RateLimiter,
        max_comments_per_video: str = "200,20,10,10",
    ) -> None:
        self.rate_limiter = rate_limiter
        self.max_comments = max_comments_per_video

    def _search_opts(self) -> dict:
        """yt-dlp options for searching only (no comment extraction)."""
        return {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "extract_flat": True,       # Don't fetch full video info, just IDs
            "ignoreerrors": True,
        }

    def _comment_opts(self) -> dict:
        """yt-dlp options for full comment extraction."""
        return {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "getcomments": True,         # Correct programmatic API option (instead of writecomments)
            "ignoreerrors": True,
            "format": "best",            # Explicitly select best format to avoid format unavailable errors
            "js_runtimes": {"node": {}}, # Dict format config for Windows/Node.js WAF bypass
            "remote_components": ["ejs:github"], # Challenge solver components download
            "extractor_args": {
                "youtube": {
                    # Format: max_comments,max_parents,max_replies,max_replies_per_thread
                    "max_comments": [self.max_comments],
                }
            },
        }

    def _search_sync(self, query: str, max_videos: int) -> list[dict]:
        """Synchronous search — runs in a thread executor."""
        try:
            import yt_dlp
        except ImportError:
            raise RuntimeError("yt-dlp not installed. Run: pip install yt-dlp")

        with yt_dlp.YoutubeDL(self._search_opts()) as ydl:
            search_term = f"ytsearch{max_videos}:{query}"
            result = ydl.extract_info(search_term, download=False)

        if not result or "entries" not in result:
            return []

        videos = []
        for entry in result["entries"]:
            if not entry:
                continue
            video_id = entry.get("id") or entry.get("url", "").split("v=")[-1]
            if video_id:
                videos.append({
                    "id": video_id,
                    "url": f"https://www.youtube.com/watch?v={video_id}",
                    "title": entry.get("title", ""),
                    "duration": entry.get("duration"),
                    "view_count": entry.get("view_count"),
                    "channel": entry.get("uploader") or entry.get("channel"),
                })
        return videos

    def _extract_comments_sync(self, video_url: str) -> dict | None:
        """Synchronous comment extraction — runs in a thread executor."""
        try:
            import yt_dlp
        except ImportError:
            raise RuntimeError("yt-dlp not installed. Run: pip install yt-dlp")

        try:
            with yt_dlp.YoutubeDL(self._comment_opts()) as ydl:
                info = ydl.extract_info(video_url, download=False)
            return info
        except Exception as e:
            logger.error(f"yt-dlp failed for {video_url}: {e}")
            return None

    async def search_videos(self, query: str, max_videos: int = 10) -> list[dict]:
        """Async wrapper around synchronous yt-dlp search."""
        await self.rate_limiter.wait()
        loop = asyncio.get_event_loop()
        try:
            videos = await loop.run_in_executor(
                None, self._search_sync, query, max_videos
            )
            self.rate_limiter.record_success()
            return videos
        except Exception as e:
            self.rate_limiter.record_error()
            logger.error(f"YouTube search failed: {e}")
            return []

    async def get_video_with_comments(self, video: dict) -> dict | None:
        """Async wrapper around synchronous yt-dlp comment extraction."""
        await self.rate_limiter.wait()
        loop = asyncio.get_event_loop()
        try:
            info = await loop.run_in_executor(
                None, self._extract_comments_sync, video["url"]
            )
            self.rate_limiter.record_success()
            return info
        except Exception as e:
            self.rate_limiter.record_error()
            logger.error(f"Comment extraction failed for {video['url']}: {e}")
            return None

    def _parse_video(self, info: dict) -> dict:
        """Normalize yt-dlp video info to our schema."""
        ts = info.get("timestamp") or info.get("upload_date")
        created_utc = None

        if isinstance(ts, (int, float)):
            created_utc = _ts_to_datetime(ts)
        elif isinstance(ts, str) and len(ts) == 8:
            # YYYYMMDD format
            try:
                created_utc = datetime.strptime(ts, "%Y%m%d").replace(
                    tzinfo=timezone.utc
                )
            except ValueError:
                pass

        return {
            "platform": "youtube",
            "platform_id": info.get("id", ""),
            "title": (info.get("title") or "")[:500],
            "url": info.get("webpage_url") or f"https://www.youtube.com/watch?v={info.get('id','')}",
            "author": info.get("uploader") or info.get("channel") or "unknown",
            "score": info.get("like_count", 0) or 0,
            "created_utc": created_utc,
            "comment_count": info.get("comment_count", 0) or 0,
            "metadata": {
                "channel_id": info.get("channel_id"),
                "channel_url": info.get("channel_url"),
                "view_count": info.get("view_count", 0),
                "duration": info.get("duration"),
                "categories": info.get("categories", []),
                "tags": (info.get("tags") or [])[:20],  # cap tags
                "description": (info.get("description") or "")[:500],
                "language": info.get("language"),
                "subtitles_available": bool(info.get("subtitles")),
            },
        }

    def _parse_comments(self, info: dict) -> list[dict]:
        """Extract and normalize comments from yt-dlp info dict."""
        raw_comments: list[dict] = info.get("comments") or []
        video_id = info.get("id", "")
        parsed: list[dict] = []

        for c in raw_comments:
            if not c:
                continue

            text = c.get("text") or c.get("body") or ""
            text = text.strip()
            if not text:
                continue

            comment_id = c.get("id") or ""
            parent_raw = c.get("parent")  # None or "root" for top-level
            parent_id = None
            depth = 0

            if parent_raw and parent_raw not in ("root", None, ""):
                # It's a reply — parent_raw is the parent comment ID
                parent_id = f"yt_{parent_raw}"
                depth = 1

            ts = c.get("timestamp")
            created_utc = _ts_to_datetime(ts)

            parsed.append({
                "platform_id": f"yt_{comment_id}",
                "parent_id": parent_id,
                "depth": depth,
                "author": c.get("author") or "unknown",
                "body": text,
                "score": c.get("like_count", 0) or 0,
                "created_utc": created_utc,
                "is_deleted": False,
                "metadata": {
                    "is_favorited": c.get("is_favorited", False),
                    "author_is_uploader": c.get("author_is_uploader", False),
                    "author_id": c.get("author_id"),
                    "video_id": video_id,
                },
            })

        return parsed

    async def scrape(
        self,
        query: str,
        max_videos: int = 10,
    ) -> AsyncGenerator[tuple[dict, list[dict]], None]:
        """
        Async generator: yields (video_dict, [comment_dict, ...]) pairs.

        Usage:
            async for video, comments in yt_scraper.scrape("Kamal Haasan"):
                ...
        """
        logger.info(f"YouTube: Searching for '{query}' (max_videos={max_videos})")
        videos = await self.search_videos(query, max_videos)
        logger.info(f"YouTube: Found {len(videos)} videos")

        for i, video in enumerate(videos):
            logger.info(
                f"YouTube [{i+1}/{len(videos)}]: "
                f"'{video.get('title', '')[:60]}'"
            )

            info = await self.get_video_with_comments(video)
            if not info:
                logger.warning(f"  → Skipped (failed to extract)")
                continue

            parsed_video = self._parse_video(info)
            comments = self._parse_comments(info)
            logger.info(f"  → Scraped {len(comments)} comments")

            yield parsed_video, comments
