import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncio
from curl_cffi import requests
from scrapers.reddit_scraper import RedditScraper
from scrapers.stealth.rate_limiter import RateLimiter
from scrapers.stealth.proxy_manager import ProxyManager
from pipeline.processor import process_comments_batch
from config import settings

async def test_comments():
    rate_limiter = RateLimiter(min_delay=0.1, max_delay=0.2)
    proxy = ProxyManager(enabled=False)
    
    async with RedditScraper(rate_limiter, proxy, max_comments_per_post=20) as scraper:
        # Let's search
        posts = await scraper.search_posts("Chennai food da", max_posts=1)
        if not posts:
            print("No posts found.")
            return
        
        raw_post = posts[0]
        post = scraper._parse_post(raw_post)
        print("Scraping comments for post:", post["title"])
        
        raw_comments = await scraper.get_comments(post)
        print(f"Total raw comments fetched: {len(raw_comments)}")
        
        # Test language filter list from settings
        print("Language filter configured in settings:", settings.language_filter_list)
        
        processed, discarded = process_comments_batch(
            raw_comments,
            language_filter=settings.language_filter_list
        )
        print(f"Processed comments: {len(processed)}")
        print(f"Discarded comments: {discarded}")
        
        if raw_comments:
            print("\nFirst raw comment body:", raw_comments[0].get("body"))
            if processed:
                print("First processed comment body:", processed[0].get("body_cleaned"))
                print("Detected language:", processed[0].get("language"))

if __name__ == "__main__":
    asyncio.run(test_comments())
