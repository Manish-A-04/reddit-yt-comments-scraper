"""
Main comment processing pipeline.
Runs each raw comment through cleaning, language detection, and validation.
"""

from __future__ import annotations

import logging
from datetime import datetime

from pipeline.cleaner import clean_text, is_valid_comment, content_hash
from pipeline.language_detector import detect_language, should_keep_language

logger = logging.getLogger(__name__)


def process_comment(
    comment: dict,
    language_filter: list[str] | None = None,
    min_length: int = 5,
) -> dict | None:
    """
    Process a single raw comment dict through the full pipeline:
      1. Validate raw text
      2. Clean text
      3. Validate cleaned text
      4. Detect language
      5. Apply language filter
      6. Compute content hash

    Returns the enriched comment dict, or None if it should be discarded.
    """
    raw_body = comment.get("body", "").strip()

    # ── Step 1: Validate raw text ─────────────────────────────────────────────
    if not is_valid_comment(raw_body, min_length=min_length):
        return None

    # ── Step 2: Clean text ────────────────────────────────────────────────────
    cleaned = clean_text(raw_body, remove_urls=True)

    # ── Step 3: Validate cleaned text ─────────────────────────────────────────
    if not cleaned or len(cleaned.strip()) < min_length:
        return None

    # ── Step 4: Detect language ───────────────────────────────────────────────
    lang = detect_language(cleaned)

    # ── Step 5: Apply language filter ─────────────────────────────────────────
    if not should_keep_language(lang, language_filter):
        return None

    # ── Step 6: Compute content hash (for deduplication) ─────────────────────
    c_hash = content_hash(raw_body)

    return {
        **comment,
        "body": raw_body,
        "body_cleaned": cleaned,
        "language": lang,
        "content_hash": c_hash,
    }


def process_comments_batch(
    comments: list[dict],
    language_filter: list[str] | None = None,
    min_length: int = 5,
) -> tuple[list[dict], int]:
    """
    Process a batch of raw comments.

    Returns:
        (processed_comments, discarded_count)
    """
    processed: list[dict] = []
    discarded = 0

    for comment in comments:
        result = process_comment(comment, language_filter, min_length)
        if result is not None:
            processed.append(result)
        else:
            discarded += 1

    if discarded > 0:
        logger.debug(
            f"Pipeline: {len(processed)} kept, {discarded} discarded "
            f"(filter={language_filter})"
        )

    return processed, discarded
