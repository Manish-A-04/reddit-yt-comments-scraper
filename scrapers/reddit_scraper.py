"""
Reddit scraper using the public .json endpoint trick.

No API key or PRAW required. Just append .json to Reddit URLs.
Endpoints used:
  - Search: https://www.reddit.com/search.json?q=...
  - Comments: https://www.reddit.com/r/{sub}/comments/{id}.json
"""

from __future__ import annotations

import asyncio
import logging
import random
from datetime import datetime, timezone
from typing import AsyncGenerator

from curl_cffi import requests
from curl_cffi.requests.exceptions import HTTPError, RequestException
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
    before_sleep_log,
)

from config import settings
from scrapers.stealth.rate_limiter import RateLimiter
from scrapers.stealth.proxy_manager import ProxyManager
from scrapers.stealth.user_agents import get_session_ua

logger = logging.getLogger(__name__)

REDDIT_BASE = "https://www.reddit.com"


class RedditScraper:
    """
    Async Reddit comment scraper using curl_cffi to bypass TLS fingerprint blocks.

    Usage:
        async with RedditScraper(rate_limiter, proxy_manager) as scraper:
            async for post, comments in scraper.scrape(query, max_posts=20):
                ...
    """

    def __init__(
        self,
        rate_limiter: RateLimiter,
        proxy_manager: ProxyManager,
        subreddits: str = "",
        sort: str = "relevance",
        time_filter: str = "all",
        max_comments_per_post: int = 500,
    ) -> None:
        self.rate_limiter = rate_limiter
        self.proxy_manager = proxy_manager
        self.subreddits = subreddits.strip()
        self.sort = sort
        self.time_filter = time_filter
        self.max_comments_per_post = max_comments_per_post
        self._session: requests.AsyncSession | None = None

    def _build_headers(self) -> dict:
        """Realistic browser headers to avoid 429/403 from Reddit."""
        ua = get_session_ua()
        return {
            "User-Agent": ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": "https://www.google.com/",
        }

    def _build_json_headers(self) -> dict:
        """JSON-specific headers after session is warmed up."""
        ua = get_session_ua()
        return {
            "User-Agent": ua,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": "https://www.reddit.com/",
        }

    async def __aenter__(self) -> "RedditScraper":
        proxy_dict = self.proxy_manager.get_proxy()
        # curl_cffi expects proxies as a dict of {"http": url, "https": url} or a single string
        # mapping the dictionary to curl_cffi format
        proxies = None
        if proxy_dict:
            # extract the first proxy url
            proxy_url = next(iter(proxy_dict.values()))
            proxies = {"http": proxy_url, "https": proxy_url}

        self._session = requests.AsyncSession(
            impersonate="chrome",
            proxies=proxies,
            timeout=30.0,
        )

        # ── Warm up session ──────────────────────────────────────────────────
        logger.info("Warming up Reddit session...")
        try:
            await self._session.get(f"{REDDIT_BASE}/", headers=self._build_headers())
            logger.info("Reddit session warmed up successfully.")
        except Exception as e:
            logger.warning(f"Reddit session warm up failed (will attempt anyway): {e}")

        return self

    async def __aexit__(self, *args) -> None:
        if self._session:
            await self._session.close()

    @retry(
        retry=retry_if_exception_type((HTTPError, RequestException)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=5, max=60),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    async def _get_json(self, url: str, params: dict | None = None) -> dict | list:
        """Make a single GET request with retry logic."""
        await self.rate_limiter.wait()
        try:
            # Always pass the JSON headers for data endpoints
            resp = await self._session.get(url, params=params, headers=self._build_json_headers())

            if resp.status_code == 429:
                retry_after = int(resp.headers.get("Retry-After", 60))
                logger.warning(f"Rate limited by Reddit. Waiting {retry_after}s...")
                self.rate_limiter.record_error()
                await asyncio.sleep(retry_after + random.uniform(5, 15))
                resp = await self._session.get(url, params=params, headers=self._build_json_headers())

            resp.raise_for_status()
            self.rate_limiter.record_success()
            return resp.json()

        except HTTPError as e:
            self.rate_limiter.record_error()
            logger.error(f"HTTP error {e.response.status_code} for {url}")
            raise

        except RequestException as e:
            self.rate_limiter.record_error()
            logger.error(f"Request error for {url}: {e}")
            raise

    def _build_search_url(self) -> str:
        if self.subreddits:
            # Search within specified subreddits
            sub = "+".join(s.strip() for s in self.subreddits.split(","))
            return f"{REDDIT_BASE}/r/{sub}/search.json"
        return f"{REDDIT_BASE}/search.json"

    async def search_posts(
        self,
        query: str,
        max_posts: int = 20,
    ) -> list[dict]:
        """
        Search Reddit for posts matching the query.
        Paginates using 'after' until max_posts is reached.
        """
        posts: list[dict] = []
        after: str | None = None
        search_url = self._build_search_url()

        while len(posts) < max_posts:
            batch_size = min(25, max_posts - len(posts))
            params: dict = {
                "q": query,
                "sort": self.sort,
                "t": self.time_filter,
                "limit": batch_size,
                "type": "link",
                "include_over_18": "on",
            }
            if self.subreddits:
                params["restrict_sr"] = "on"
            if after:
                params["after"] = after

            try:
                data = await self._get_json(search_url, params)
            except Exception as e:
                logger.error(f"Search failed: {e}")
                break

            # If WAF blocked us and returned HTML instead of JSON
            if not isinstance(data, dict):
                logger.error("Reddit search returned invalid non-JSON response.")
                break

            listing = data.get("data", {})
            children = listing.get("children", [])

            if not children:
                logger.info("No more search results.")
                break

            for child in children:
                if child.get("kind") == "t3":
                    posts.append(child["data"])

            after = listing.get("after")
            if not after:
                break

            logger.info(f"Fetched {len(posts)} posts so far...")

        return posts[:max_posts]

    def _parse_post(self, post_data: dict) -> dict:
        """Normalize Reddit post data to our schema."""
        ts = post_data.get("created_utc")
        created_utc = (
            datetime.fromtimestamp(ts, tz=timezone.utc) if ts else None
        )
        return {
            "platform": "reddit",
            "platform_id": post_data.get("id", ""),
            "title": post_data.get("title", "")[:500],
            "url": f"https://www.reddit.com{post_data.get('permalink', '')}",
            "author": post_data.get("author", "[deleted]"),
            "score": post_data.get("score", 0),
            "created_utc": created_utc,
            "comment_count": post_data.get("num_comments", 0),
            "metadata": {
                "subreddit": post_data.get("subreddit"),
                "subreddit_id": post_data.get("subreddit_id"),
                "upvote_ratio": post_data.get("upvote_ratio", 0),
                "is_self": post_data.get("is_self", False),
                "selftext": (post_data.get("selftext") or "")[:1000],
                "flair": post_data.get("link_flair_text"),
                "domain": post_data.get("domain"),
            },
        }

    async def get_comments(self, post: dict) -> list[dict]:
        """
        Fetch all comments for a post using the .json trick.
        Returns a flat list of normalized comment dicts.
        """
        permalink = post.get("url", "").replace("https://www.reddit.com", "")
        url = f"{REDDIT_BASE}{permalink}.json" if permalink else None

        if not url:
            # Fallback: construct from post ID
            sub = post.get("metadata", {}).get("subreddit", "all")
            pid = post.get("platform_id", "")
            url = f"{REDDIT_BASE}/r/{sub}/comments/{pid}.json"

        params = {
            "limit": self.max_comments_per_post,
            "sort": "top",
            "depth": 10,
        }

        try:
            data = await self._get_json(url, params)
        except Exception as e:
            logger.error(f"Failed to fetch comments for {url}: {e}")
            return []

        # Reddit returns [post_listing, comment_listing]
        if not isinstance(data, list) or len(data) < 2:
            return []

        comment_listing = data[1]
        raw_comments = self._flatten_comments(comment_listing)
        return raw_comments

    def _flatten_comments(
        self,
        listing: dict,
        depth: int = 0,
        parent_id: str | None = None,
    ) -> list[dict]:
        """
        Recursively traverse Reddit's nested comment tree.
        Converts MoreComments stubs to empty (skips them for simplicity).
        """
        comments: list[dict] = []

        if not isinstance(listing, dict):
            return comments

        if listing.get("kind") == "Listing":
            for child in listing.get("data", {}).get("children", []):
                comments.extend(self._flatten_comments(child, depth, parent_id))

        elif listing.get("kind") == "t1":  # Comment
            cdata = listing.get("data", {})
            body = cdata.get("body", "").strip()

            # Skip deleted/removed/empty
            if body and body not in ("[deleted]", "[removed]"):
                ts = cdata.get("created_utc")
                created_utc = (
                    datetime.fromtimestamp(ts, tz=timezone.utc) if ts else None
                )
                comment_platform_id = f"reddit_{cdata.get('id', '')}"

                comments.append({
                    "platform_id": comment_platform_id,
                    "parent_id": parent_id,
                    "depth": depth,
                    "author": cdata.get("author", "[deleted]"),
                    "body": body,
                    "score": cdata.get("score", 0),
                    "created_utc": created_utc,
                    "is_deleted": cdata.get("author") in (None, "[deleted]"),
                    "metadata": {
                        "subreddit": cdata.get("subreddit"),
                        "gilded": cdata.get("gilded", 0),
                        "controversiality": cdata.get("controversiality", 0),
                        "permalink": cdata.get("permalink"),
                        "is_submitter": cdata.get("is_submitter", False),
                    },
                })

                # Recurse into replies
                replies = cdata.get("replies")
                if replies and isinstance(replies, dict):
                    comments.extend(
                        self._flatten_comments(replies, depth + 1, comment_platform_id)
                    )

        return comments

    async def scrape(
        self,
        query: str,
        max_posts: int = 20,
    ) -> AsyncGenerator[tuple[dict, list[dict]], None]:
        """
        High-level async generator: yields (post_dict, [comment_dict, ...]) pairs.

        Usage:
            async for post, comments in scraper.scrape("Chennai food"):
                ...
        """
        logger.info(f"Reddit: Searching for '{query}' (max_posts={max_posts})")
        posts = await self.search_posts(query, max_posts)
        logger.info(f"Reddit: Found {len(posts)} posts")

        for i, raw_post in enumerate(posts):
            post = self._parse_post(raw_post)
            logger.info(
                f"Reddit [{i+1}/{len(posts)}]: "
                f"'{post['title'][:60]}' "
                f"({post.get('comment_count', 0)} comments)"
            )

            comments = await self.get_comments(post)
            logger.info(f"  → Scraped {len(comments)} comments")

            yield post, comments
