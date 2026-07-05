import httpx
import yt_dlp
import asyncio

async def test_reddit():
    url = "https://www.reddit.com/search.json"
    params = {
        "q": "Chennai food da",
        "sort": "relevance",
        "t": "all",
        "limit": 5,
        "type": "link",
    }
    
    # Try custom descriptive user-agent
    headers = {
        "User-Agent": "android:com.commentharvest.scraper:v1.0.0 (by /u/commentharvest_bot)"
    }
    
    async with httpx.AsyncClient(headers=headers, follow_redirects=True) as client:
        try:
            resp = await client.get(url, params=params)
            print("Reddit status code with descriptive UA:", resp.status_code)
            if resp.status_code == 200:
                print("Reddit Search Success! First title:", resp.json()["data"]["children"][0]["data"]["title"])
        except Exception as e:
            print("Reddit failed:", e)

def test_youtube():
    # Try extracting info for the failing video id: YdpQlpTe-Zo
    # We use format 'best' to see if it fixes the format error.
    ydl_opts = {
        'skip_download': True,
        'writecomments': True,
        'ignoreerrors': False,
        'format': 'best', # explicitly select best available format
        'extractor_args': {
            'youtube': {
                'max_comments': ['10,2,2,2'],
            }
        }
    }
    
    url = "https://www.youtube.com/watch?v=YdpQlpTe-Zo"
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            comments = info.get("comments", [])
            print(f"YouTube Success! Title: {info.get('title')}, Comments: {len(comments)}")
    except Exception as e:
        print("YouTube failed:", e)

if __name__ == "__main__":
    print("Testing Reddit...")
    asyncio.run(test_reddit())
    print("\nTesting YouTube...")
    test_youtube()
