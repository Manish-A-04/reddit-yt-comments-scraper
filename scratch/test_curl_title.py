import subprocess
from bs4 import BeautifulSoup # if beautifulsoup4 is installed, otherwise regex

def test_curl_title():
    url = "https://www.reddit.com/search.json?q=Chennai&limit=3"
    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    
    cmd = [
        "curl",
        "-L",
        "-A", ua,
        url
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        html = res.stdout
        print("HTML length:", len(html))
        # Find title
        import re
        titles = re.findall(r"<title>(.*?)</title>", html, re.IGNORECASE)
        print("Page Titles:", titles)
        # print first 500 chars of body
        body_start = html.find("<body")
        if body_start != -1:
            print("Body preview:", html[body_start:body_start+400])
        else:
            print("Full preview:", html[:400])
    except Exception as e:
        print("Failed:", e)

if __name__ == "__main__":
    test_curl_title()
