from curl_cffi import requests

def test_session():
    # Use Session to persist cookies
    session = requests.Session()
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.google.com/",
    }
    
    # Step 1: Visit main site to get cookies
    print("Visiting main site...")
    resp1 = session.get("https://www.reddit.com/", headers=headers, impersonate="chrome")
    print("Main site status:", resp1.status_code)
    print("Cookies received:", session.cookies.get_dict())
    
    # Step 2: Request JSON
    headers_json = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.reddit.com/",
        "DNT": "1",
    }
    
    print("\nVisiting JSON endpoint...")
    resp2 = session.get("https://www.reddit.com/r/Chennai.json", headers=headers_json, impersonate="chrome")
    print("JSON endpoint status:", resp2.status_code)
    if resp2.status_code == 200:
        print("Success! JSON payload parsed.")
        print(resp2.json().get("data", {}).get("children", [])[0]["data"]["title"])
    else:
        print("Failed. Sample:", resp2.text[:200])

if __name__ == "__main__":
    test_session()
