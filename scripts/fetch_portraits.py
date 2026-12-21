"""Fetch static artwork on installation, never during chat."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import urllib.request
from urllib.parse import urlsplit

dashboard = Path(__file__).resolve().parents[1] / "dashboard"


def fetch(pair):
    name, urls = pair
    if name not in {"luffy","zoro","naruto","goku","gojo"}:
        return
    destination = dashboard / "portraits" / (name+".img")
    if destination.is_file():
        return
    for url in urls:
        try:
            if urlsplit(url).scheme != "https":
                continue
            with urllib.request.urlopen(url,timeout=9) as response:
                data = response.read(8*1024*1024+1)
            if not 4096 < len(data) <= 8*1024*1024:
                continue
            if not (data.startswith((b"\xff\xd8\xff",b"\x89PNG\r\n\x1a\n")) or
                    (data.startswith(b"RIFF") and data[8:12]==b"WEBP")):
                continue
            destination.write_bytes(data)
            print("Saved",name,"from",urlsplit(url).hostname)
            return
        except OSError:
            continue
    print("No picture for",name,"- use Choose portrait in Cedar.")


if __name__=="__main__":
    (dashboard/"portraits").mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(fetch,json.loads((dashboard/"portraits.json").read_text()).items()))
