import asyncio
from curl_cffi import requests

async def test_search_flow():
    # Create an async session with Chrome impersonation
    async with requests.AsyncSession(impersonate="chrome") as session:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": "https://www.google.com/",
        }
        
        # Step 1: Warm up session
        print("Warming up Reddit session...")
        resp = await session.get("https://www.reddit.com/", headers=headers)
        print("Warm up status:", resp.status_code)
        
        # Step 2: Search JSON
        search_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": "https://www.reddit.com/",
        }
        
        url = "https://www.reddit.com/search.json"
        params = {
            "q": "Chennai food da",
            "sort": "relevance",
            "t": "all",
            "limit": 5,
            "type": "link",
        }
        
        print("\nSearching...")
        resp_json = await session.get(url, params=params, headers=search_headers)
        print("Search status:", resp_json.status_code)
        if resp_json.status_code == 200:
            data = resp_json.json()
            posts = data.get("data", {}).get("children", [])
            print(f"Success! Found {len(posts)} posts.")
            for i, p in enumerate(posts):
                print(f"  [{i+1}] {p['data']['title']}")
        else:
            print("Failed. Body preview:", resp_json.text[:200])

if __name__ == "__main__":
    asyncio.run(test_search_flow())
