import yt_dlp

def check_comments_resolved():
    url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ" # Rick Astley
    
    ydl_opts = {
        'skip_download': True,
        'getcomments': True, # crucial option for python API!
        'ignoreerrors': False,
        'format': 'best',
        'js_runtimes': {'node': {}},
        'remote_components': ['ejs:github'],
    }
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            comments = info.get("comments", [])
            print(f"Comments found: {len(comments)}")
            if comments:
                print("First comment:", comments[0].get("text")[:60])
                return True
    except Exception as e:
        print("Error fetching comments:", e)
    return False

if __name__ == "__main__":
    check_comments_resolved()
