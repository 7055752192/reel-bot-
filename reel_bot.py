"""Library: trends -> Hinglish scripts -> voice -> stock video -> subtitles -> hosted mp4."""
import os, json, re, asyncio, random, subprocess, time, datetime, textwrap
import requests, edge_tts, numpy as np
from anthropic import Anthropic
from PIL import Image, ImageDraw, ImageFont
from moviepy.editor import (VideoClip, VideoFileClip, AudioFileClip, ImageClip,
                            CompositeVideoClip, concatenate_videoclips, vfx)

NICHE = os.getenv("NICHE", "money saving tips, online shopping deals, side income ideas")
MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
VOICE = os.getenv("VOICE", "hi-IN-SwaraNeural")   # male: hi-IN-MadhurNeural
REPO  = os.getenv("GITHUB_REPOSITORY", "")
W, H = 1080, 1920
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
OUT = "out"; os.makedirs(OUT, exist_ok=True)

def get_trends():
    out = []
    try:
        from pytrends.request import TrendReq
        out += TrendReq(hl="en-IN", tz=330).trending_searches(pn="india")[0].tolist()[:20]
    except Exception as e:
        print("google trends failed:", e)
    yt = os.getenv("YOUTUBE_API_KEY")          # optional: trending videos/shorts in India
    if yt:
        try:
            r = requests.get("https://www.googleapis.com/youtube/v3/videos", timeout=30, params={
                "part": "snippet", "chart": "mostPopular", "regionCode": "IN",
                "maxResults": 30, "key": yt}).json()
            out += [i["snippet"]["title"] for i in r.get("items", [])]
        except Exception as e:
            print("youtube failed:", e)
    return out

def gemini_text(prompt):
    """Free Google Gemini API. Auto-picks an available Flash model, tries several if one fails."""
    key = os.environ["GEMINI_API_KEY"]
    base = "https://generativelanguage.googleapis.com/v1beta"
    names = []
    try:
        ms = requests.get(f"{base}/models", params={"key": key, "pageSize": 200}, timeout=30).json().get("models", [])
        for m in ms:
            n = m["name"].split("/")[-1]
            if "generateContent" in m.get("supportedGenerationMethods", []) and "flash" in n \
               and not any(x in n for x in ("image", "tts", "live", "audio", "embed", "robotics", "computer", "exp")):
                names.append(n)
    except Exception as e:
        print("model list failed:", e)
    names = sorted(set(names), reverse=True)[:6] or ["gemini-2.5-flash"]
    for n in names:
        r = requests.post(f"{base}/models/{n}:generateContent", params={"key": key}, timeout=180, json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 8192}})
        if r.status_code == 200:
            try:
                return r.json()["candidates"][0]["content"]["parts"][0]["text"]
            except Exception:
                continue
        print("gemini", n, r.status_code, r.text[:200])
    raise RuntimeError("Gemini failed on all models")

def write_scripts(trends, n=5):
    prompt = f"""Aaj ki date {datetime.date.today()}. Trending in India right now (Google Trends + YouTube): {trends}.
Page niche: {NICHE}.
Choose the {n} most VIRAL-potential, different topics that fit the niche (use a trend where it fits, otherwise a proven evergreen viral idea).
For each, write ONE original Instagram Reel script (25-35 sec): scroll-stopping hook first line, value in the middle, CTA at end.
Return ONLY a JSON array of {n} objects:
{{"topic":"short topic","search_query":"2-3 english words for stock video",
 "lines":[{{"sub":"short Hinglish line in Roman script (max 8 words)","voice":"same line in Devanagari Hindi for TTS"}}],
 "caption":"Hinglish caption","hashtags":"10 hashtags"}}
8-10 lines each. Casual Hinglish. Do not make false claims or fake income promises."""
    if os.getenv("GEMINI_API_KEY"):
        txt = gemini_text(prompt)
    else:
        r = Anthropic().messages.create(model=MODEL, max_tokens=8000,
                                        messages=[{"role": "user", "content": prompt}])
        txt = r.content[0].text
    return json.loads(re.sub(r"```json|```", "", txt).strip())

async def tts(text, path):
    await edge_tts.Communicate(text, VOICE, rate="+8%").save(path)

def pixabay_clips(query, n):
    key = os.environ["PIXABAY_API_KEY"]
    hits = []
    for q in (query, "lifestyle"):
        r = requests.get("https://pixabay.com/api/videos/", timeout=30,
            params={"key": key, "q": q, "per_page": 30, "safesearch": "true"}).json()
        hits = r.get("hits", [])
        if hits: break
    def best(v):
        vs = v["videos"]
        return vs.get("large") if vs.get("large", {}).get("url") else (vs.get("medium") or vs.get("small"))
    portrait = [v for v in hits if best(v)["height"] > best(v)["width"]]
    pool = portrait if len(portrait) >= 3 else hits
    paths = []
    for i, v in enumerate(random.sample(pool, min(n, len(pool)))):
        p = f"{OUT}/stock_{query.replace(' ','_')}_{i}.mp4"
        open(p, "wb").write(requests.get(best(v)["url"], timeout=120).content)
        paths.append(p)
    return paths

def pexels_clips(query, n):
    if os.getenv("PIXABAY_API_KEY"):
        return pixabay_clips(query, n)
    if not os.getenv("PEXELS_API_KEY"):
        return []          # no stock-video key -> text-on-gradient reels
    r = requests.get("https://api.pexels.com/videos/search", timeout=30,
        headers={"Authorization": os.environ["PEXELS_API_KEY"]},
        params={"query": query, "orientation": "portrait", "per_page": 15}).json()
    paths = []
    for i, v in enumerate(random.sample(r["videos"], min(n, len(r["videos"])))):
        files = [f for f in v["video_files"] if f["height"] > f["width"] and f["width"] <= 1080] or v["video_files"]
        f = max(files, key=lambda x: x["width"])
        p = f"{OUT}/stock_{query.replace(' ','_')}_{i}.mp4"
        open(p, "wb").write(requests.get(f["link"], timeout=120).content)
        paths.append(p)
    return paths

def sub_clip(text, dur, y_pos=1150):
    img = Image.new("RGBA", (W, 400), (0, 0, 0, 0))
    d = ImageDraw.Draw(img); font = ImageFont.truetype(FONT, 78); y = 0
    for ln in textwrap.wrap(text.upper(), 18):
        w = d.textlength(ln, font=font)
        d.text(((W - w) / 2, y), ln, font=font, fill="white", stroke_width=6, stroke_fill="black")
        y += 95
    return ImageClip(np.array(img)).set_duration(dur).set_position(("center", y_pos))

PALETTES = [((255, 94, 98), (255, 195, 113)), ((67, 206, 162), (24, 90, 157)),
            ((142, 45, 226), (74, 0, 224)), ((17, 153, 142), (56, 239, 125)),
            ((252, 70, 107), (63, 94, 251)), ((247, 151, 30), (255, 210, 0))]

def gradient_bg(d, pal):
    c1, c2 = np.array(pal[0], float), np.array(pal[1], float)
    yy = np.linspace(0, 1, H)[:, None]
    def frame(t):
        k = np.clip(yy * 0.7 + (0.5 + 0.5 * np.sin(t * 0.8 + yy * 3)) * 0.3, 0, 1)
        arr = c1 * (1 - k[..., None]) + c2 * k[..., None]
        return np.broadcast_to(arr, (H, W, 3)).astype("uint8")
    return VideoClip(frame, duration=d)

def build(script, tag):
    stock = pexels_clips(script["search_query"], 5)
    segs = []
    for i, ln in enumerate(script["lines"]):
        mp3 = f"{OUT}/{tag}_v{i}.mp3"; asyncio.run(tts(ln["voice"], mp3))
        a = AudioFileClip(mp3); d = a.duration + 0.15
        if stock:
            c = VideoFileClip(stock[i % len(stock)]).without_audio()
            c = c.resize(max(W / c.w, H / c.h))
            c = c.crop(x_center=c.w / 2, y_center=c.h / 2, width=W, height=H).fx(vfx.loop, duration=d)
            ypos = 1150
        else:
            c = gradient_bg(d, PALETTES[sum(map(ord, tag)) % len(PALETTES)])
            ypos = 780
        segs.append(CompositeVideoClip([c, sub_clip(ln["sub"], d, ypos)], size=(W, H)).set_duration(d).set_audio(a))
    path = f"{OUT}/reel_{tag}.mp4"
    concatenate_videoclips(segs, method="compose").write_videofile(
        path, fps=30, codec="libx264", audio_codec="aac", bitrate="3500k", preset="veryfast", logger=None)
    return path

def host_public(path):
    tag = "reels-" + datetime.date.today().isoformat()
    subprocess.run(["gh", "release", "create", tag, "--notes", "auto"], check=False)
    subprocess.run(["gh", "release", "upload", tag, path, "--clobber"], check=True)
    return f"https://github.com/{REPO}/releases/download/{tag}/{os.path.basename(path)}"
