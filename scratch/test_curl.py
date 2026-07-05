import subprocess
import json

def test_curl_json():
    url = "https://www.reddit.com/search.json?q=Chennai&limit=3"
    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    
    cmd = [
        "curl",
        "-L",
        "-A", ua,
        "-H", "Accept: application/json",
        "-H", "Accept-Language: en-US,en;q=0.9",
        url
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        print("curl return code:", res.returncode)
        print("curl stdout prefix:", res.stdout[:200])
        # Try to parse JSON
        try:
            data = json.loads(res.stdout)
            children = data.get("data", {}).get("children", [])
            print(f"Success via curl with Accept header! Found {len(children)} posts.")
            if children:
                print("First title:", children[0]["data"]["title"])
        except Exception as e:
            print("Failed to parse JSON:", e)
    except Exception as e:
        print("Subprocess failed:", e)

if __name__ == "__main__":
    test_curl_json()
