import httpx
import asyncio

async def test_redirect():
    url = "https://www.reddit.com/search.json"
    params = {
        "q": "Chennai",
        "limit": 3,
    }
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    
    # Run with follow_redirects=False
    async with httpx.AsyncClient(headers=headers, follow_redirects=False) as client:
        try:
            resp = await client.get(url, params=params)
            print("Status:", resp.status_code)
            print("Headers:")
            for k, v in resp.headers.items():
                print(f"  {k}: {v}")
        except Exception as e:
            print("Failed:", e)

if __name__ == "__main__":
    asyncio.run(test_redirect())
