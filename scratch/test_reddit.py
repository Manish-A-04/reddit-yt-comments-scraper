import httpx
import asyncio

async def test_combination(name, client_args, headers, params):
    async with httpx.AsyncClient(**client_args) as client:
        try:
            url = "https://www.reddit.com/search.json"
            resp = await client.get(url, params=params, headers=headers)
            print(f"[{name}] status={resp.status_code}")
            if resp.status_code == 200:
                data = resp.json()
                children = data.get("data", {}).get("children", [])
                print(f"[{name}] Success! Found {len(children)} posts.")
                return True
        except Exception as e:
            print(f"[{name}] Error: {e}")
    return False

async def main():
    params = {
        "q": "Chennai",
        "limit": 3,
    }
    
    # 1. HTTP/1.1, Browser User-Agent
    headers1 = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    await test_combination("HTTP/1.1 + Browser UA", {}, headers1, params)
    
    # 2. HTTP/2, Browser User-Agent
    await test_combination("HTTP/2 + Browser UA", {"http2": True}, headers1, params)

    # 3. HTTP/2, custom descriptive User-Agent
    headers3 = {
        "User-Agent": "android:com.commentharvest.scraper:v1.0.0 (by /u/commentharvest_bot)"
    }
    await test_combination("HTTP/2 + Custom UA", {"http2": True}, headers3, params)

    # 4. HTTP/1.1, custom descriptive User-Agent
    await test_combination("HTTP/1.1 + Custom UA", {}, headers3, params)

    # 5. Browser-like headers with HTTP/2
    headers5 = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
    }
    await test_combination("HTTP/2 + Full Browser Headers", {"http2": True}, headers5, params)

if __name__ == "__main__":
    asyncio.run(main())
