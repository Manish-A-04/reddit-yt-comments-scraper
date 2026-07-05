"""
Central configuration management via Pydantic Settings.
All settings can be overridden via environment variables or a .env file.
"""

from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Database ──────────────────────────────────────────────────────────────
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "comment_harvest"
    db_user: str = "postgres"
    db_password: str = "harvest2024"

    @property
    def db_dsn(self) -> str:
        return (
            f"postgresql://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    # ── Scraping Behavior ─────────────────────────────────────────────────────
    request_delay_min: float = Field(default=2.0, ge=0.5)
    request_delay_max: float = Field(default=5.0, ge=1.0)
    max_retries: int = Field(default=3, ge=1, le=10)
    max_comments_per_post: int = Field(default=500, ge=10)
    max_posts_per_query: int = Field(default=20, ge=1, le=100)

    # ── Reddit ─────────────────────────────────────────────────────────────────
    reddit_subreddits: str = ""          # comma-separated, empty = search all
    reddit_sort: str = "relevance"       # relevance | hot | new | top
    reddit_time_filter: str = "all"      # all | year | month | week | day

    # ── YouTube ────────────────────────────────────────────────────────────────
    yt_max_comments: str = "200,20,10,10"  # total,parents,replies,per_thread

    # ── Language Filtering ─────────────────────────────────────────────────────
    language_filter: str = ""           # e.g., "ta,en" or "" for all

    @property
    def language_filter_list(self) -> Optional[list[str]]:
        if not self.language_filter.strip():
            return None
        return [lang.strip() for lang in self.language_filter.split(",")]

    # ── Proxy ──────────────────────────────────────────────────────────────────
    proxy_enabled: bool = False
    proxy_list_path: str = "proxies.txt"

    # ── Export ─────────────────────────────────────────────────────────────────
    export_dir: str = "./exports"


# Singleton instance used across the entire app
settings = Settings()
