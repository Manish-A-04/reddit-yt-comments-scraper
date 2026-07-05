"""
Central orchestrator: ties scrapers, pipeline, and database together.
Manages the full lifecycle of a scrape session.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Literal

import asyncpg
from rich.console import Console
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
    TimeElapsedColumn,
)

from config import settings
from db import queries
from pipeline.processor import process_comments_batch
from scrapers.reddit_scraper import RedditScraper
from scrapers.youtube_scraper import YouTubeScraper
from scrapers.stealth.rate_limiter import PlatformRateLimiters
from scrapers.stealth.proxy_manager import ProxyManager
from scrapers.stealth.user_agents import rotate_ua

logger = logging.getLogger(__name__)
console = Console()


class Orchestrator:
    """
    Manages a single scrape session end-to-end.

    Steps per session:
      1. Create session record in DB
      2. Run Reddit and/or YouTube scrapers
      3. For each post/video: run pipeline → bulk insert to DB
      4. Update session record on completion/failure
    """

    def __init__(self, pool: asyncpg.Pool) -> None:
        self.pool = pool
        self._rate_limiters = PlatformRateLimiters(
            min_delay=settings.request_delay_min,
            max_delay=settings.request_delay_max,
        )
        self._proxy = ProxyManager(
            proxy_list_path=settings.proxy_list_path,
            enabled=settings.proxy_enabled,
        )

    async def scrape(
        self,
        query: str,
        platform: Literal["reddit", "youtube", "both"],
        max_posts: int | None = None,
    ) -> dict:
        """
        Run a full scrape session for the given query and platform(s).

        Returns a summary dict with counts.
        """
        max_posts = max_posts or settings.max_posts_per_query
        language_filter = settings.language_filter_list

        # ── Create session record ──────────────────────────────────────────────
        session_config = {
            "max_posts": max_posts,
            "language_filter": language_filter,
            "platform": platform,
            "request_delay": [settings.request_delay_min, settings.request_delay_max],
        }
        session_id = await queries.create_session(
            self.pool, query, platform, session_config
        )

        console.print(
            f"\n[bold cyan]Session {session_id[:8]}[/bold cyan] started\n"
            f"  Query:    [yellow]{query}[/yellow]\n"
            f"  Platform: [green]{platform}[/green]\n"
            f"  Max posts: {max_posts}\n"
        )

        total_comments = 0
        total_posts = 0

        # Rotate UA for each new session
        rotate_ua()

        try:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                MofNCompleteColumn(),
                TaskProgressColumn(),
                TimeElapsedColumn(),
                console=console,
                transient=False,
            ) as progress:

                if platform in ("reddit", "both"):
                    p_count, c_count = await self._run_reddit(
                        query, max_posts, session_id, language_filter, progress
                    )
                    total_posts += p_count
                    total_comments += c_count

                if platform in ("youtube", "both"):
                    p_count, c_count = await self._run_youtube(
                        query, max_posts, session_id, language_filter, progress
                    )
                    total_posts += p_count
                    total_comments += c_count

            await queries.update_session(
                self.pool, session_id, "completed", total_comments
            )

        except KeyboardInterrupt:
            console.print("\n[yellow]Scrape cancelled by user.[/yellow]")
            await queries.update_session(
                self.pool, session_id, "cancelled", total_comments
            )
        except Exception as e:
            logger.exception("Scrape session failed")
            await queries.update_session(
                self.pool, session_id, "failed", total_comments, str(e)
            )
            raise

        summary = {
            "session_id": session_id,
            "query": query,
            "platform": platform,
            "total_posts": total_posts,
            "total_comments": total_comments,
        }

        console.print(
            f"\n[bold green]✓ Session complete![/bold green]\n"
            f"  Posts/videos: [cyan]{total_posts}[/cyan]\n"
            f"  Comments stored: [cyan]{total_comments}[/cyan]\n"
        )

        return summary

    async def _run_reddit(
        self,
        query: str,
        max_posts: int,
        session_id: str,
        language_filter: list[str] | None,
        progress: Progress,
    ) -> tuple[int, int]:
        """Run Reddit scrape and return (post_count, comment_count)."""
        task = progress.add_task("[red]Reddit[/red] scraping...", total=max_posts)
        post_count = 0
        comment_count = 0

        async with RedditScraper(
            rate_limiter=self._rate_limiters.reddit,
            proxy_manager=self._proxy,
            subreddits=settings.reddit_subreddits,
            sort=settings.reddit_sort,
            time_filter=settings.reddit_time_filter,
            max_comments_per_post=settings.max_comments_per_post,
        ) as scraper:
            async for post, raw_comments in scraper.scrape(query, max_posts):
                # Upsert post
                post_id = await queries.upsert_post(
                    self.pool,
                    session_id=session_id,
                    platform=post["platform"],
                    platform_id=post["platform_id"],
                    title=post.get("title"),
                    url=post.get("url"),
                    author=post.get("author"),
                    score=post.get("score", 0),
                    created_utc=post.get("created_utc"),
                    comment_count=post.get("comment_count", 0),
                    metadata=post.get("metadata", {}),
                )

                if not post_id:
                    progress.advance(task)
                    continue

                # Process pipeline
                processed, _ = process_comments_batch(
                    raw_comments, language_filter=language_filter
                )

                # Bulk insert
                if processed:
                    inserted = await queries.bulk_insert_comments(
                        self.pool, post_id, processed
                    )
                    comment_count += inserted

                post_count += 1
                progress.update(
                    task,
                    advance=1,
                    description=f"[red]Reddit[/red] {post_count}/{max_posts} posts, {comment_count} comments",
                )

        return post_count, comment_count

    async def _run_youtube(
        self,
        query: str,
        max_videos: int,
        session_id: str,
        language_filter: list[str] | None,
        progress: Progress,
    ) -> tuple[int, int]:
        """Run YouTube scrape and return (video_count, comment_count)."""
        task = progress.add_task("[red]YouTube[/red] scraping...", total=max_videos)
        video_count = 0
        comment_count = 0

        scraper = YouTubeScraper(
            rate_limiter=self._rate_limiters.youtube,
            max_comments_per_video=settings.yt_max_comments,
        )

        async for video, raw_comments in scraper.scrape(query, max_videos):
            post_id = await queries.upsert_post(
                self.pool,
                session_id=session_id,
                platform=video["platform"],
                platform_id=video["platform_id"],
                title=video.get("title"),
                url=video.get("url"),
                author=video.get("author"),
                score=video.get("score", 0),
                created_utc=video.get("created_utc"),
                comment_count=video.get("comment_count", 0),
                metadata=video.get("metadata", {}),
            )

            if not post_id:
                progress.advance(task)
                continue

            processed, _ = process_comments_batch(
                raw_comments, language_filter=language_filter
            )

            if processed:
                inserted = await queries.bulk_insert_comments(
                    self.pool, post_id, processed
                )
                comment_count += inserted

            video_count += 1
            progress.update(
                task,
                advance=1,
                description=f"[red]YouTube[/red] {video_count}/{max_videos} videos, {comment_count} comments",
            )

        return video_count, comment_count
