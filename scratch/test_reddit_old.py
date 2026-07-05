import httpx
import asyncio

async def test_old_reddit():
    url = "https://old.reddit.com/search.json"
    params = {
        "q": "Chennai food da",
        "sort": "relevance",
        "t": "all",
        "limit": 5,
        "type": "link",
    }
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
    }
    
    async with httpx.AsyncClient(headers=headers, follow_redirects=True) as client:
        try:
            resp = await client.get(url, params=params)
            print("old.reddit.com status code:", resp.status_code)
            if resp.status_code == 200:
                print("Search Success on old.reddit.com!")
                children = resp.json().get("data", {}).get("children", [])
                print(f"Found {len(children)} posts.")
                if children:
                    print("First post title:", children[0]["data"]["title"])
        except Exception as e:
            print("Failed:", e)

if __name__ == "__main__":
    asyncio.run(test_old_reddit())
