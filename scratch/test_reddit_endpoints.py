import subprocess
import json

def test_endpoint(name, url, headers=None):
    cmd = ["curl", "-L"]
    if headers:
        for k, v in headers.items():
            cmd.extend(["-H", f"{k}: {v}"])
    cmd.append(url)
    
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        is_json = False
        try:
            json.loads(res.stdout)
            is_json = True
        except:
            pass
        
        print(f"[{name}] Return code: {res.returncode}, Output len: {len(res.stdout)}, Is JSON: {is_json}")
        if is_json:
            print(f"[{name}] Success!")
            return True
        else:
            print(f"[{name}] Sample: {res.stdout[:150]}")
    except Exception as e:
        print(f"[{name}] Failed: {e}")
    return False

if __name__ == "__main__":
    # Test 1: Subreddit hot.json with Browser UA
    test_endpoint(
        "Subreddit hot.json (Browser UA)",
        "https://www.reddit.com/r/Chennai/hot.json?limit=3",
        {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    )
    
    # Test 2: Subreddit hot.json with Custom bot UA
    test_endpoint(
        "Subreddit hot.json (Custom bot UA)",
        "https://www.reddit.com/r/Chennai/hot.json?limit=3",
        {"User-Agent": "mytestbot/1.0.0 (by /u/testusername)"}
    )

    # Test 3: Search.json with Custom bot UA
    test_endpoint(
        "Search.json (Custom bot UA)",
        "https://www.reddit.com/search.json?q=Chennai&limit=3",
        {"User-Agent": "mytestbot/1.0.0 (by /u/testusername)"}
    )
