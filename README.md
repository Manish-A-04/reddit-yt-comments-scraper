# CommentHarvest 🌾

> Reddit & YouTube comment scraper for LLM training data — **no API keys required**.

---

## Features

- ✅ **Zero credentials** — Reddit's `.json` trick + `yt-dlp` for YouTube
- ✅ **Anti-detection** — rotating UAs, random jitter, exponential backoff, session persistence
- ✅ **PostgreSQL storage** — structured schema with indexes optimized for NLP queries
- ✅ **Full comment trees** — nested replies captured at any depth
- ✅ **Language detection** — auto-tags comments with ISO language codes (great for Tanglish filtering)
- ✅ **Training-ready export** — JSONL, CSV, or HuggingFace Dataset format
- ✅ **Rich CLI** — beautiful progress bars and tables

---

## Quick Start

### 1. Prerequisites

- Python 3.11+
- Docker Desktop (for PostgreSQL)

### 2. Clone & Setup

```bash
cd data-scraper

# Copy and configure settings
cp .env.example .env
# Edit .env if needed (default DB password: harvest2024)

# Create virtual environment
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Linux/Mac

# Install dependencies
pip install -r requirements.txt
```

### 3. Start PostgreSQL

```bash
docker compose up -d
```

Wait ~10 seconds for Postgres to be ready.

### 4. Initialize the Database

```bash
python main.py db init
```

### 5. Scrape!

```bash
# Scrape Reddit only
python main.py scrape reddit --query "Chennai street food" --limit 20

# Scrape YouTube only
python main.py scrape youtube --query "Tamil cinema 2024" --limit 10

# Scrape both platforms
python main.py scrape both --query "Kamal Haasan interview" --limit 15

# With verbose logging
python main.py --verbose scrape reddit --query "Tanglish memes" --limit 5
```

### 6. Check Status

```bash
python main.py status
```

### 7. Export for Training

```bash
# JSONL (recommended for most LLM training frameworks)
python main.py export --format jsonl

# Only Tamil + English comments (for Tanglish LLM)
python main.py export --format jsonl --lang ta,en

# HuggingFace Dataset format with train/val split
python main.py export --format hf_dataset --lang ta,en

# CSV with minimum score filter
python main.py export --format csv --min-score 5
```

---

## Configuration (`.env`)

| Key | Default | Description |
|-----|---------|-------------|
| `DB_HOST` | `localhost` | PostgreSQL host |
| `DB_PASSWORD` | `harvest2024` | PostgreSQL password |
| `REQUEST_DELAY_MIN` | `2.0` | Min seconds between requests |
| `REQUEST_DELAY_MAX` | `5.0` | Max seconds between requests |
| `MAX_POSTS_PER_QUERY` | `20` | Posts/videos per scrape |
| `MAX_COMMENTS_PER_POST` | `500` | Max comments per post |
| `REDDIT_SUBREDDITS` | *(empty)* | Restrict to specific subreddits |
| `LANGUAGE_FILTER` | *(empty)* | e.g. `ta,en` for Tanglish |
| `YT_MAX_COMMENTS` | `200,20,10,10` | yt-dlp comment limits |
| `PROXY_ENABLED` | `false` | Enable proxy rotation |

---

## For Tanglish (Tamil + English) LLM

Set in `.env`:
```
LANGUAGE_FILTER=ta,en
REDDIT_SUBREDDITS=Chennai,kollywood,TamilNadu,india,Cricket
```

Good search queries for Tanglish data:
```bash
python main.py scrape both --query "Chennai traffic da" --limit 20
python main.py scrape both --query "Tamil memes" --limit 20
python main.py scrape youtube --query "Vijay Thalapathy fan" --limit 15
python main.py scrape reddit --query "Chennai food recommendations" --limit 25
```

---

## Database Schema

```
scrape_sessions → posts → comments
                            ↓
                     training_exports (audit trail)
```

Direct PostgreSQL access:
```bash
docker exec -it comment_harvest_db psql -U postgres -d comment_harvest

-- Check language distribution
SELECT * FROM language_breakdown;

-- Check comment stats per post
SELECT * FROM comment_stats LIMIT 10;

-- Find all Tanglish comments
SELECT body_cleaned FROM comments WHERE language IN ('ta', 'en') LIMIT 20;
```

---

## JSONL Export Format

Each line in the exported file:
```json
{"text": "the comment text here", "source": "reddit", "language": "en", "score": 42, "depth": 0}
```

Compatible with: LLaMA-Factory, Axolotl, HuggingFace Trainer, TRL, OpenLLM.

---

## Project Structure

```
data-scraper/
├── main.py                    # CLI entry point
├── config.py                  # Pydantic settings
├── docker-compose.yml         # PostgreSQL container
├── requirements.txt
├── .env.example
│
├── db/
│   ├── schema.sql             # PostgreSQL schema (auto-applied)
│   ├── connection.py          # asyncpg pool
│   └── queries.py             # All SQL operations
│
├── scrapers/
│   ├── reddit_scraper.py      # Reddit .json endpoint scraper
│   ├── youtube_scraper.py     # yt-dlp powered YouTube scraper
│   └── stealth/
│       ├── user_agents.py     # 50+ rotating UA strings
│       ├── rate_limiter.py    # Adaptive rate limiting
│       └── proxy_manager.py   # Optional proxy rotation
│
├── pipeline/
│   ├── cleaner.py             # Text cleaning (markdown, HTML, URLs)
│   ├── language_detector.py   # langdetect integration
│   └── processor.py           # Batch processing pipeline
│
├── orchestrator/
│   └── orchestrator.py        # Session lifecycle management
│
└── exporter/
    └── exporter.py            # JSONL / CSV / HF Dataset export
```

---

## Troubleshooting

**`asyncpg.exceptions.ConnectionRefusedError`**: PostgreSQL not running.
→ Run `docker compose up -d` and wait 10s.

**Reddit returns 429**: Too many requests.
→ Increase `REQUEST_DELAY_MIN` and `REQUEST_DELAY_MAX` in `.env`.

**yt-dlp fails for some videos**: Comments may be disabled on those videos.
→ Normal — the scraper skips and continues to next video.

**No Tamil comments found**: langdetect may classify Tanglish as 'en'.
→ Set `LANGUAGE_FILTER=ta,en,unknown` to catch all potential Tanglish.
