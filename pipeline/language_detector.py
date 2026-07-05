"""
Language detection for scraped comments.
Tags each comment with an ISO 639-1 language code.

Uses langdetect (based on Google's language-detection library).
For Tanglish (Tamil-English code-mixing), comments will typically
be detected as 'en' or 'unknown' — both are kept for Tanglish LLM training.
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

_langdetect_available = False
try:
    from langdetect import detect, LangDetectException
    from langdetect import DetectorFactory
    # Make detection deterministic
    DetectorFactory.seed = 42
    _langdetect_available = True
except ImportError:
    logger.warning(
        "langdetect not installed. Language detection disabled. "
        "Run: pip install langdetect"
    )


def detect_language(text: str) -> str | None:
    """
    Detect the primary language of a comment.

    Returns:
        ISO 639-1 code (e.g., 'en', 'ta', 'hi') or None if detection fails.

    Notes:
        - Tanglish (Tamil+English mixed) may be detected as 'en' or misclassified.
          This is expected — keep both 'ta' and 'en' for Tanglish training.
        - Very short texts (<20 chars) often give unreliable results.
        - langdetect is probabilistic — results may vary for ambiguous text.
    """
    if not _langdetect_available:
        return None

    if not text or len(text.strip()) < 10:
        return None

    try:
        lang = detect(text)
        return lang
    except Exception:
        # LangDetectException or any other error → unknown
        return None


def should_keep_language(lang: str | None, language_filter: list[str] | None) -> bool:
    """
    Check if a comment's language passes the configured filter.

    Args:
        lang: Detected language code (or None)
        language_filter: List of allowed codes, or None to allow all

    Returns:
        True if the comment should be kept
    """
    if language_filter is None:
        return True     # No filter — keep everything

    if lang is None:
        # Unknown language: keep if filter is empty, or if 'unknown' is in filter
        return "unknown" in language_filter

    return lang in language_filter
