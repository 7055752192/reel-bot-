import os
import time
import json
import random
import hashlib
import requests

API_KEY = os.environ.get("PIXABAY_API_KEY", "").strip()
CACHE_DIR = "cache/pixabay"
os.makedirs(CACHE_DIR, exist_ok=True)


def _cache_path(query):
    h = hashlib.md5(query.lower().encode()).hexdigest()
    return os.path.join(CACHE_DIR, f"{h}.json")


def search_videos(query, per_page=5, max_retries=4):
    if not API_KEY:
        raise RuntimeError("PIXABAY_API_KEY set nahi hai")

    cp = _cache_path(query)
    if os.path.exists(cp):
        with open(cp) as f:
            return json.load(f)

    params = {
        "key": API_KEY,
        "q": query,
        "per_page": per_page,
        "safesearch": "true",
    }

    for attempt in range(max_retries):
        r = requests.get("https://pixabay.com/api/videos/", params=params, timeout=30)

        if r.status_code == 200:
            hits = r.json().get("hits", [])
            with open(cp, "w") as f:
                json.dump(hits, f)
            time.sleep(1)  # har request ke baad chhota gap
            return hits

        if r.status_code == 429 or "Rate limit" in r.text:
            wait = 60 * (attempt + 1)
            print(f"Rate limit hit. {wait} second wait...")
            time.sleep(wait)
            continue

        raise RuntimeError(f"Pixabay error {r.status_code}: {r.text[:200]}")

    raise RuntimeError("Pixabay rate limit: retries khatam")


def download_clip(query, out_path):
    hits = search_videos(query)
    if not hits:
        print(f"'{query}' ke liye koi clip nahi mili")
        return None

    hit = random.choice(hits)
    videos = hit["videos"]
    url = (videos.get("medium") or videos.get("small") or videos.get("large"))["url"]

    r = requests.get(url, timeout=120)
    r.raise_for_status()
    with open(out_path, "wb") as f:
        f.write(r.content)
    return out_path
