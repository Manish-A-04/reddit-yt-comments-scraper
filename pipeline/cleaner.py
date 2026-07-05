"""
Text cleaning pipeline for scraped comments.
Produces training-ready text while preserving natural conversational style.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata


# ─── Patterns ────────────────────────────────────────────────────────────────

# URLs
_URL_RE = re.compile(
    r"https?://[^\s<>\"{}|\\^`\[\]]+|www\.[^\s<>\"{}|\\^`\[\]]+",
    re.IGNORECASE,
)

# Reddit Markdown
_MD_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")       # [text](url)
_MD_BOLD_RE = re.compile(r"\*{2,3}([^*]+)\*{2,3}")       # **bold** / ***bold***
_MD_ITALIC_RE = re.compile(r"\*([^*\n]+)\*")              # *italic*
_MD_STRIKETHROUGH_RE = re.compile(r"~~([^~]+)~~")         # ~~strikethrough~~
_MD_QUOTE_RE = re.compile(r"^&gt;.*$", re.MULTILINE)      # Reddit quotes
_MD_HEADER_RE = re.compile(r"^#{1,6}\s+", re.MULTILINE)  # ## headers
_MD_HR_RE = re.compile(r"^---+$", re.MULTILINE)           # horizontal rules
_MD_CODE_BLOCK_RE = re.compile(r"```.*?```", re.DOTALL)   # ```code```
_MD_INLINE_CODE_RE = re.compile(r"`[^`]+`")               # `inline code`

# HTML entities common in Reddit JSON
_HTML_ENTITIES = {
    "&amp;": "&",
    "&lt;": "<",
    "&gt;": ">",
    "&quot;": '"',
    "&#39;": "'",
    "&apos;": "'",
    "&#x27;": "'",
    "&nbsp;": " ",
}

# Excessive punctuation
_EXCESSIVE_PUNCT_RE = re.compile(r"([!?.]){3,}")           # !!!! → !!

# Bot / auto-generated patterns to skip entirely
_BOT_PATTERNS: list[str] = [
    "I am a bot",
    "i am a bot",
    "^I am a bot",
    "This action was performed automatically",
    "beep boop",
    "AutoModerator",
    "Automoderator",
    "[removed]",
    "[deleted]",
    "This thread is archived",
    "Your post has been removed",
]


def _decode_html_entities(text: str) -> str:
    for entity, replacement in _HTML_ENTITIES.items():
        text = text.replace(entity, replacement)
    return text


def clean_text(text: str, remove_urls: bool = True) -> str:
    """
    Clean comment text for LLM training.

    Preserves:
    - Natural conversational language (slang, mixed-script is fine)
    - Emojis (useful for sentiment/tone in training data)
    - Punctuation (moderated — removes excessive repetition)

    Removes:
    - URLs
    - Markdown formatting syntax
    - HTML entities
    - Excessive whitespace
    """
    if not text:
        return ""

    # 1. Unicode normalization (NFC — canonical composed form)
    text = unicodedata.normalize("NFC", text)

    # 2. Decode HTML entities (&amp; → &, etc.)
    text = _decode_html_entities(text)

    # 3. Strip Reddit/Markdown code blocks (remove entirely — not useful for NLP)
    text = _MD_CODE_BLOCK_RE.sub("", text)
    text = _MD_INLINE_CODE_RE.sub("", text)

    # 4. Remove URLs
    if remove_urls:
        text = _URL_RE.sub("", text)

    # 5. Strip markdown formatting (keep the text, remove the syntax)
    text = _MD_LINK_RE.sub(r"\1", text)           # [text](url) → text
    text = _MD_BOLD_RE.sub(r"\1", text)           # **bold** → bold
    text = _MD_ITALIC_RE.sub(r"\1", text)         # *italic* → italic
    text = _MD_STRIKETHROUGH_RE.sub(r"\1", text)  # ~~text~~ → text
    text = _MD_QUOTE_RE.sub("", text)             # > quotes → removed
    text = _MD_HEADER_RE.sub("", text)            # ## Header → removed
    text = _MD_HR_RE.sub("", text)                # --- → removed

    # 6. Moderate excessive punctuation (!!!!! → !!!)
    text = _EXCESSIVE_PUNCT_RE.sub(r"\1\1\1", text)

    # 7. Normalize whitespace (collapse multiple spaces/newlines)
    # Preserve single newlines for multi-line comments
    text = re.sub(r"\n{3,}", "\n\n", text)         # max 2 consecutive newlines
    text = re.sub(r"[ \t]+", " ", text)            # collapse spaces/tabs
    text = text.strip()

    return text


def is_valid_comment(
    raw_text: str,
    min_length: int = 5,
    max_length: int = 10_000,
) -> bool:
    """
    Return True if the comment is worth keeping.
    Filters out deleted/bot/spam/trivially short comments.
    """
    if not raw_text or not raw_text.strip():
        return False

    stripped = raw_text.strip()

    # Length gates
    if len(stripped) < min_length or len(stripped) > max_length:
        return False

    # Bot/deleted patterns
    for pattern in _BOT_PATTERNS:
        if pattern in stripped:
            return False

    # Reject comments that are ONLY punctuation/numbers
    if re.fullmatch(r"[^a-zA-Z\u0B80-\u0BFF\u0900-\u097F\u4E00-\u9FFF]+", stripped):
        return False

    return True


def content_hash(text: str) -> str:
    """
    Short SHA-256 hash of normalized text for deduplication.
    Stored in DB and used to skip re-inserting identical comments.
    """
    normalized = text.strip().lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]
