from curl_cffi import requests

def test_subreddit_json():
    url = "https://www.reddit.com/r/Chennai.json"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
    }
    
    resp = requests.get(url, headers=headers, impersonate="chrome")
    print("[Subreddit Chennai.json] Status:", resp.status_code)
    if resp.status_code == 200:
        print("[Subreddit Chennai.json] Success!")
        try:
            print("First title:", resp.json()["data"]["children"][0]["data"]["title"])
        except Exception as e:
            print("Failed parsing:", e)
    else:
        print("[Subreddit Chennai.json] Blocked.")

if __name__ == "__main__":
    test_subreddit_json()
