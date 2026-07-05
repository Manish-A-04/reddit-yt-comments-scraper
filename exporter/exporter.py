"""
Export module: converts PostgreSQL comments to training-ready formats.
Supports JSONL, CSV, and HuggingFace Datasets.
"""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path
from datetime import datetime, timezone

import asyncpg
from rich.console import Console

from config import settings
from db import queries

logger = logging.getLogger(__name__)
console = Console()


class Exporter:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self.pool = pool
        self.export_dir = Path(settings.export_dir)
        self.export_dir.mkdir(parents=True, exist_ok=True)

    def _make_filename(self, fmt: str, suffix: str = "") -> Path:
        ts = datetime.now(tz=timezone.utc).strftime("%Y%m%d_%H%M%S")
        name = f"comments_{ts}{suffix}.{fmt}"
        return self.export_dir / name

    async def export_jsonl(
        self,
        language_filter: list[str] | None = None,
        min_score: int = 0,
        platform_filter: str | None = None,
        limit: int | None = None,
        include_metadata: bool = False,
    ) -> Path:
        """
        Export comments as JSONL (one JSON object per line).
        Each line has: text, source, language, score, depth

        This is the recommended format for LLM training (compatible with most
        training frameworks: LLaMA, Mistral, HuggingFace Trainer, etc.)
        """
        rows = await queries.fetch_comments_for_export(
            self.pool,
            language_filter=language_filter,
            min_score=min_score,
            platform_filter=platform_filter,
            limit=limit,
        )

        out_path = self._make_filename("jsonl")

        with open(out_path, "w", encoding="utf-8") as f:
            for row in rows:
                record: dict = {
                    "text": row["body_cleaned"] or row["body"],
                    "source": row["platform"],
                    "language": row["language"],
                    "score": row["score"],
                    "depth": row["depth"],
                }
                if include_metadata:
                    record["post_title"] = row.get("post_title")
                    record["post_url"] = row.get("post_url")
                    record["created_utc"] = (
                        row["created_utc"].isoformat() if row.get("created_utc") else None
                    )
                f.write(json.dumps(record, ensure_ascii=False) + "\n")

        filter_config = {
            "language_filter": language_filter,
            "min_score": min_score,
            "platform_filter": platform_filter,
            "limit": limit,
        }

        await queries.record_export(
            self.pool, "jsonl", filter_config, str(out_path), len(rows)
        )

        console.print(
            f"[green]✓ JSONL export:[/green] {out_path} "
            f"([cyan]{len(rows):,}[/cyan] records)"
        )
        return out_path

    async def export_csv(
        self,
        language_filter: list[str] | None = None,
        min_score: int = 0,
        platform_filter: str | None = None,
        limit: int | None = None,
    ) -> Path:
        """Export comments as CSV."""
        rows = await queries.fetch_comments_for_export(
            self.pool,
            language_filter=language_filter,
            min_score=min_score,
            platform_filter=platform_filter,
            limit=limit,
        )

        out_path = self._make_filename("csv")
        fieldnames = ["text", "source", "language", "score", "depth", "post_title", "post_url"]

        with open(out_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                writer.writerow({
                    "text": row["body_cleaned"] or row["body"],
                    "source": row["platform"],
                    "language": row["language"],
                    "score": row["score"],
                    "depth": row["depth"],
                    "post_title": row.get("post_title", ""),
                    "post_url": row.get("post_url", ""),
                })

        filter_config = {
            "language_filter": language_filter,
            "min_score": min_score,
            "platform_filter": platform_filter,
        }
        await queries.record_export(
            self.pool, "csv", filter_config, str(out_path), len(rows)
        )

        console.print(
            f"[green]✓ CSV export:[/green] {out_path} "
            f"([cyan]{len(rows):,}[/cyan] records)"
        )
        return out_path

    async def export_hf_dataset(
        self,
        language_filter: list[str] | None = None,
        min_score: int = 0,
        train_ratio: float = 0.9,
        limit: int | None = None,
    ) -> Path:
        """
        Export as HuggingFace Dataset (train/validation split).
        Saves to disk in the Arrow format.

        Requires: pip install datasets
        """
        try:
            from datasets import Dataset, DatasetDict
        except ImportError:
            raise RuntimeError(
                "HuggingFace datasets not installed. Run: pip install datasets"
            )

        rows = await queries.fetch_comments_for_export(
            self.pool,
            language_filter=language_filter,
            min_score=min_score,
            limit=limit,
        )

        data = [
            {
                "text": row["body_cleaned"] or row["body"],
                "source": row["platform"],
                "language": row["language"] or "unknown",
                "score": row["score"],
                "depth": row["depth"],
            }
            for row in rows
        ]

        split_idx = int(len(data) * train_ratio)
        train_data = data[:split_idx]
        val_data = data[split_idx:]

        ds = DatasetDict({
            "train": Dataset.from_list(train_data),
            "validation": Dataset.from_list(val_data),
        })

        out_path = self.export_dir / f"hf_dataset_{datetime.now(tz=timezone.utc).strftime('%Y%m%d_%H%M%S')}"
        ds.save_to_disk(str(out_path))

        filter_config = {
            "language_filter": language_filter,
            "min_score": min_score,
            "train_ratio": train_ratio,
        }
        await queries.record_export(
            self.pool, "hf_dataset", filter_config, str(out_path), len(data)
        )

        console.print(
            f"[green]✓ HF Dataset export:[/green] {out_path}\n"
            f"  Train: [cyan]{len(train_data):,}[/cyan] | "
            f"Val: [cyan]{len(val_data):,}[/cyan]"
        )
        return out_path
