"""
CommentHarvest — Reddit & YouTube Comment Scraper for LLM Training
CLI entry point using Click + Rich for a premium terminal experience.

Usage:
    python main.py scrape reddit  --query "Chennai food" --limit 20
    python main.py scrape youtube --query "Tamil cinema" --limit 10
    python main.py scrape both    --query "Tanglish memes" --limit 15
    python main.py export         --format jsonl --lang ta,en
    python main.py status
    python main.py db init
"""

from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.logging import RichHandler
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich import box

# ── Logging setup (rich-formatted) ────────────────────────────────────────────
logging.basicConfig(
    level=logging.WARNING,           # Quiet by default
    format="%(message)s",
    datefmt="[%X]",
    handlers=[RichHandler(rich_tracebacks=True, show_path=False)],
)
logger = logging.getLogger("comment_harvest")

console = Console()


# ── ASCII Banner ───────────────────────────────────────────────────────────────
BANNER = """
[bold cyan]
   ██████╗ ██████╗ ███╗   ███╗███╗   ███╗███████╗███╗   ██╗████████╗
  ██╔════╝██╔═══██╗████╗ ████║████╗ ████║██╔════╝████╗  ██║╚══██╔══╝
  ██║     ██║   ██║██╔████╔██║██╔████╔██║█████╗  ██╔██╗ ██║   ██║
  ██║     ██║   ██║██║╚██╔╝██║██║╚██╔╝██║██╔══╝  ██║╚██╗██║   ██║
  ╚██████╗╚██████╔╝██║ ╚═╝ ██║██║ ╚═╝ ██║███████╗██║ ╚████║   ██║
   ╚═════╝ ╚═════╝ ╚═╝     ╚═╝╚═╝     ╚═╝╚══════╝╚═╝  ╚═══╝   ╚═╝
  ██╗  ██╗ █████╗ ██████╗ ██╗   ██╗███████╗███████╗████████╗
  ██║  ██║██╔══██╗██╔══██╗██║   ██║██╔════╝██╔════╝╚══██╔══╝
  ███████║███████║██████╔╝██║   ██║█████╗  ███████╗   ██║
  ██╔══██║██╔══██║██╔══██╗╚██╗ ██╔╝██╔══╝  ╚════██║   ██║
  ██║  ██║██║  ██║██║  ██║ ╚████╔╝ ███████╗███████║   ██║
  ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝  ╚═╝  ╚═══╝  ╚══════╝╚══════╝   ╚═╝
[/bold cyan]
  [dim]Reddit & YouTube comment scraper for LLM training data[/dim]
  [dim]No API keys required  •  PostgreSQL backed  •  Training-ready[/dim]
"""


def show_banner() -> None:
    console.print(BANNER)


# ── Async runner helper ────────────────────────────────────────────────────────
def run_async(coro):
    """Run an async coroutine from a synchronous Click command."""
    try:
        return asyncio.run(coro)
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted.[/yellow]")
        sys.exit(0)


# ── CLI group ─────────────────────────────────────────────────────────────────
@click.group()
@click.option("--verbose", "-v", is_flag=True, help="Enable debug logging.")
def cli(verbose: bool) -> None:
    """CommentHarvest — Reddit & YouTube comment scraper for LLM training."""
    if verbose:
        logging.getLogger().setLevel(logging.DEBUG)
        logging.getLogger("comment_harvest").setLevel(logging.DEBUG)


# ── scrape command group ───────────────────────────────────────────────────────
@cli.group()
def scrape() -> None:
    """Scrape comments from Reddit, YouTube, or both."""
    pass


def _scrape_common_options(fn):
    """Shared options for all scrape subcommands."""
    fn = click.option(
        "--query", "-q", required=True,
        help="Search query (e.g. 'Chennai street food', 'Tamil cinema 2024')"
    )(fn)
    fn = click.option(
        "--limit", "-l", default=None, type=int,
        help="Max posts/videos to scrape (default from .env)"
    )(fn)
    return fn


@scrape.command("reddit")
@_scrape_common_options
def scrape_reddit(query: str, limit: Optional[int]) -> None:
    """Scrape Reddit comments for a search query (no API key needed)."""
    show_banner()
    console.print(Panel(
        f"[bold]Scraping Reddit[/bold] for: [yellow]{query}[/yellow]",
        border_style="red",
    ))
    run_async(_do_scrape(query, "reddit", limit))


@scrape.command("youtube")
@_scrape_common_options
def scrape_youtube(query: str, limit: Optional[int]) -> None:
    """Scrape YouTube comments for a search query (via yt-dlp, no API key)."""
    show_banner()
    console.print(Panel(
        f"[bold]Scraping YouTube[/bold] for: [yellow]{query}[/yellow]",
        border_style="red",
    ))
    run_async(_do_scrape(query, "youtube", limit))


@scrape.command("both")
@_scrape_common_options
def scrape_both(query: str, limit: Optional[int]) -> None:
    """Scrape both Reddit and YouTube for a search query."""
    show_banner()
    console.print(Panel(
        f"[bold]Scraping Reddit + YouTube[/bold] for: [yellow]{query}[/yellow]",
        border_style="red",
    ))
    run_async(_do_scrape(query, "both", limit))


async def _do_scrape(query: str, platform: str, limit: Optional[int]) -> None:
    """Shared async scrape logic."""
    from db.connection import init_db, close_db
    from orchestrator.orchestrator import Orchestrator

    pool = await init_db()
    try:
        orch = Orchestrator(pool)
        await orch.scrape(query, platform, max_posts=limit)
    finally:
        await close_db()


# ── export command ─────────────────────────────────────────────────────────────
@cli.command()
@click.option(
    "--format", "-f", "fmt",
    type=click.Choice(["jsonl", "csv", "hf_dataset"], case_sensitive=False),
    default="jsonl",
    show_default=True,
    help="Export format.",
)
@click.option(
    "--lang", "-l",
    default="",
    help="Comma-separated language codes to include (e.g. 'ta,en'). "
         "Leave empty for all languages.",
)
@click.option(
    "--min-score", default=0, type=int, show_default=True,
    help="Minimum comment score to include.",
)
@click.option(
    "--platform",
    type=click.Choice(["reddit", "youtube", "all"], case_sensitive=False),
    default="all", show_default=True,
    help="Filter by platform.",
)
@click.option(
    "--limit", default=None, type=int,
    help="Max comments to export. Default: all.",
)
@click.option(
    "--metadata", is_flag=True, default=False,
    help="Include post URL and title in JSONL export.",
)
def export(
    fmt: str,
    lang: str,
    min_score: int,
    platform: str,
    limit: Optional[int],
    metadata: bool,
) -> None:
    """Export collected comments to a training-ready file."""
    show_banner()

    lang_filter = [l.strip() for l in lang.split(",") if l.strip()] or None
    plat_filter = None if platform == "all" else platform

    run_async(_do_export(fmt, lang_filter, min_score, plat_filter, limit, metadata))


async def _do_export(
    fmt: str,
    lang_filter,
    min_score: int,
    platform_filter,
    limit,
    include_metadata: bool,
) -> None:
    from db.connection import init_db, close_db
    from exporter.exporter import Exporter

    pool = await init_db()
    try:
        exp = Exporter(pool)
        if fmt == "jsonl":
            await exp.export_jsonl(
                language_filter=lang_filter,
                min_score=min_score,
                platform_filter=platform_filter,
                limit=limit,
                include_metadata=include_metadata,
            )
        elif fmt == "csv":
            await exp.export_csv(
                language_filter=lang_filter,
                min_score=min_score,
                platform_filter=platform_filter,
                limit=limit,
            )
        elif fmt == "hf_dataset":
            await exp.export_hf_dataset(
                language_filter=lang_filter,
                min_score=min_score,
                limit=limit,
            )
    finally:
        await close_db()


# ── status command ─────────────────────────────────────────────────────────────
@cli.command()
def status() -> None:
    """Show database statistics and recent scrape sessions."""
    show_banner()
    run_async(_do_status())


async def _do_status() -> None:
    from db.connection import init_db, close_db
    from db.queries import get_db_stats

    pool = await init_db()
    try:
        stats = await get_db_stats(pool)

        # ── Summary table ──────────────────────────────────────────────────────
        summary = Table(title="📊 Database Summary", box=box.ROUNDED, border_style="cyan")
        summary.add_column("Metric", style="bold")
        summary.add_column("Value", justify="right", style="cyan")
        summary.add_row("Total comments", f"{stats['total_comments']:,}")
        summary.add_row("Total posts/videos", f"{stats['total_posts']:,}")
        summary.add_row("Total sessions", f"{stats['total_sessions']:,}")
        console.print(summary)

        # ── Language breakdown ─────────────────────────────────────────────────
        if stats["language_breakdown"]:
            lang_table = Table(
                title="🌍 Language Breakdown (top 10)",
                box=box.SIMPLE_HEAVY,
                border_style="green",
            )
            lang_table.add_column("Language", style="bold")
            lang_table.add_column("Comments", justify="right", style="cyan")
            for row in stats["language_breakdown"]:
                lang_table.add_row(
                    row["language"] or "unknown",
                    f"{row['cnt']:,}",
                )
            console.print(lang_table)

        # ── Recent sessions ────────────────────────────────────────────────────
        if stats["recent_sessions"]:
            sess_table = Table(
                title="🕐 Recent Scrape Sessions",
                box=box.SIMPLE_HEAVY,
                border_style="yellow",
            )
            sess_table.add_column("Query", style="bold", max_width=30)
            sess_table.add_column("Platform")
            sess_table.add_column("Status")
            sess_table.add_column("Comments", justify="right")
            sess_table.add_column("Started At")

            for s in stats["recent_sessions"]:
                status_style = {
                    "completed": "green",
                    "running": "yellow",
                    "failed": "red",
                    "cancelled": "dim",
                }.get(s["status"], "white")

                sess_table.add_row(
                    s["query"][:30],
                    s["platform"],
                    Text(s["status"], style=status_style),
                    str(s["total_fetched"]),
                    s["started_at"].strftime("%Y-%m-%d %H:%M") if s.get("started_at") else "—",
                )
            console.print(sess_table)

    finally:
        await close_db()


# ── db command group ───────────────────────────────────────────────────────────
@cli.group()
def db() -> None:
    """Database management commands."""
    pass


@db.command("init")
def db_init() -> None:
    """Initialize the database schema (run this once after docker compose up)."""
    run_async(_do_db_init())


async def _do_db_init() -> None:
    from db.connection import init_db, close_db

    console.print("[bold cyan]Initializing database schema...[/bold cyan]")
    pool = await init_db()
    console.print("[bold green]✓ Database schema applied successfully![/bold green]")
    await close_db()


@db.command("reset")
@click.confirmation_option(
    prompt="⚠️  This will DELETE all scraped data. Are you sure?"
)
def db_reset() -> None:
    """Drop and recreate all tables. USE WITH CAUTION."""
    run_async(_do_db_reset())


async def _do_db_reset() -> None:
    from db.connection import init_db, close_db, get_pool

    pool = await init_db()
    async with (await get_pool()).acquire() as conn:
        await conn.execute("""
            DROP TABLE IF EXISTS training_exports CASCADE;
            DROP TABLE IF EXISTS comments CASCADE;
            DROP TABLE IF EXISTS posts CASCADE;
            DROP TABLE IF EXISTS scrape_sessions CASCADE;
            DROP VIEW IF EXISTS comment_stats;
            DROP VIEW IF EXISTS language_breakdown;
        """)
    console.print("[bold green]✓ All tables dropped.[/bold green]")

    # Re-init
    await close_db()
    pool = await init_db()
    console.print("[bold green]✓ Schema recreated fresh.[/bold green]")
    await close_db()


# ── Entry point ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    cli()
