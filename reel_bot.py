"""Library: trends -> Hinglish scripts -> voice -> AI visuals (no key) -> subtitles -> hosted mp4."""
import os, json, re, asyncio, random, subprocess, time, datetime, textwrap, urllib.parse, math
import requests, edge_tts, numpy as np
from anthropic import Anthropic
from PIL import Image, ImageDraw, ImageFont
from moviepy.editor import (VideoClip, VideoFileClip, AudioFileClip, AudioClip, ImageClip,
                            CompositeVideoClip, CompositeAudioClip, concatenate_videoclips, vfx)

NICHE = os.getenv("NICHE", "money saving tips, online shopping deals, side income ideas")
MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
VOICE = os.getenv("VOICE", "hi-IN-SwaraNeural")   # male: hi-IN-MadhurNeural
REPO  = os.getenv("GITHUB_REPOSITORY", "")
W, H = 1080, 1920
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
OUT = "out"; os.makedirs(OUT, exist_ok=True)


# ---------------------------------------------------------------- research + script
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
For each, write ONE original Instagram Reel script (25-35 sec). Rules:
- First line = a shocking / curiosity hook that stops the scroll (a question, a surprising fact, or a bold claim you can back up).
- Short punchy lines, a twist or surprising fact in the middle, last line = a CTA (follow / save / comment).
- Every reel must feel different from the others.
Return ONLY a JSON array of {n} objects:
{{"topic":"short topic","search_query":"2-3 english words for stock video",
 "lines":[{{"sub":"short Hinglish line in Roman script (max 8 words)","voice":"same line in Devanagari Hindi for TTS","visual":"English image prompt (max 15 words) describing one striking cinematic image for this line, no text, no real people"}}],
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


# ---------------------------------------------------------------- visuals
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
        return []          # no stock-video key -> AI images / animated background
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

def ai_image(prompt, path, seed):
    """Free AI image (no API key). Returns True if an image was saved."""
    url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt) +
           f"?width=1080&height=1920&nologo=true&seed={seed}")
    for _ in range(2):
        try:
            r = requests.get(url, timeout=120)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image") and len(r.content) > 20000:
                open(path, "wb").write(r.content)
                return True
            print("image http", r.status_code, len(r.content))
        except Exception as e:
            print("image failed:", e)
        time.sleep(4)
    return False

def kb_clip(path, d, i):
    """Ken Burns: slow zoom + drift over a still image, so it feels like video."""
    img = Image.open(path).convert("RGB")
    r = W / H
    if img.width / img.height > r:
        nw = int(img.height * r); x = (img.width - nw) // 2
        img = img.crop((x, 0, x + nw, img.height))
    else:
        nh = int(img.width / r); y = (img.height - nh) // 2
        img = img.crop((0, y, img.width, y + nh))
    BW, BH = int(W * 1.3), int(H * 1.3)
    img = img.resize((BW, BH), Image.LANCZOS)
    zin = (i % 2 == 0); dx = random.choice([-1, 1]); dy = random.choice([-1, 1])
    def frame(t):
        p = min(max(t / d, 0), 1) if d else 0
        q = 1.3 + 0.28 * (p if zin else 1 - p)
        ww, wh = BW / q, BH / q
        cx = BW / 2 + dx * (p - 0.5) * 0.05 * BW
        cy = BH / 2 + dy * (p - 0.5) * 0.05 * BH
        x0 = min(max(cx - ww / 2, 0), BW - ww); y0 = min(max(cy - wh / 2, 0), BH - wh)
        return np.array(img.crop((int(x0), int(y0), int(x0 + ww), int(y0 + wh))).resize((W, H), Image.BILINEAR))
    return VideoClip(frame, duration=d)

if re.search(r"dark|horror|mystery|creepy|crime|haunt|ghost|story", NICHE, re.I):
    PALETTES = [((10, 10, 30), (90, 0, 45)), ((0, 0, 0), (40, 40, 80)),
                ((25, 0, 35), (120, 10, 70)), ((5, 20, 30), (10, 90, 100))]
else:
    PALETTES = [((255, 94, 98), (255, 195, 113)), ((67, 206, 162), (24, 90, 157)),
                ((142, 45, 226), (74, 0, 224)), ((17, 153, 142), (56, 239, 125)),
                ((252, 70, 107), (63, 94, 251)), ((247, 151, 30), (255, 210, 0))]

def anim_bg(d, pal, seed):
    """Fallback with no images: moving gradient + floating glowing dots."""
    rnd = random.Random(seed); w, h = W // 4, H // 4
    c1, c2 = np.array(pal[0], float), np.array(pal[1], float)
    parts = [(rnd.random(), rnd.random(), rnd.uniform(5, 26), rnd.uniform(0.02, 0.09), rnd.random() * 6.28)
             for _ in range(22)]
    yy = np.linspace(0, 1, h)[:, None]
    def frame(t):
        k = np.clip(yy * 0.7 + (0.5 + 0.5 * np.sin(t * 0.8 + yy * 3)) * 0.3, 0, 1)
        arr = np.broadcast_to(c1 * (1 - k[..., None]) + c2 * k[..., None], (h, w, 3)).astype("uint8")
        im = Image.fromarray(arr).convert("RGBA")
        ov = Image.new("RGBA", (w, h), (0, 0, 0, 0)); dr = ImageDraw.Draw(ov)
        for x, y, rad, sp, ph in parts:
            cx = (x * w + 14 * math.sin(t * 0.9 + ph)) % w
            cy = h - ((y + sp * t) % 1.0) * h
            dr.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=(255, 255, 255, 45))
        return np.array(Image.alpha_composite(im, ov).convert("RGB").resize((W, H), Image.BILINEAR))
    return VideoClip(frame, duration=d)

_VIG = None
def vignette(d):
    """Dark top/bottom so subtitles stay readable on any picture."""
    global _VIG
    if _VIG is None:
        y = np.linspace(0, 1, H)[:, None]
        a = 0.25 + 0.45 * np.maximum(np.abs(y - 0.5) * 2, 0) ** 2
        rgba = np.zeros((H, W, 4), "uint8"); rgba[..., 3] = np.broadcast_to(a * 255, (H, W)).astype("uint8")
        _VIG = rgba
    return ImageClip(_VIG).set_duration(d)

def sub_clip(text, dur, y_pos=1150, hook=False):
    size = 88 if hook else 74
    font = ImageFont.truetype(FONT, size)
    lines = textwrap.wrap(text.upper(), 16 if hook else 18)
    lh = size + 22
    img = Image.new("RGBA", (W, lh * len(lines) + 70), (0, 0, 0, 0))
    d = ImageDraw.Draw(img); y = 20
    for ln in lines:
        w = d.textlength(ln, font=font)
        d.rounded_rectangle(((W - w) / 2 - 28, y - 6, (W + w) / 2 + 28, y + size + 12), radius=22, fill=(0, 0, 0, 150))
        d.text(((W - w) / 2, y), ln, font=font, fill=(255, 221, 0) if hook else "white",
               stroke_width=3, stroke_fill="black")
        y += lh
    return ImageClip(np.array(img)).set_duration(dur).set_position(("center", y_pos))

def ambient(total):
    """Soft background music made in code (no files, no copyright)."""
    notes = [(110.0, 130.81, 164.81), (98.0, 123.47, 146.83), (87.31, 110.0, 130.81), (98.0, 123.47, 146.83)]
    def mf(t):
        t = np.atleast_1d(t).astype(float)
        idx = (t // 6).astype(int) % len(notes)
        sig = np.zeros_like(t)
        for k in range(3):
            f = np.array([notes[i][k] for i in idx])
            sig += np.sin(2 * np.pi * f * t)
        env = 0.5 - 0.5 * np.cos(2 * np.pi * t / 6)
        sig = sig / 3 * env * 0.07
        return np.stack([sig, sig], axis=1)
    return AudioClip(mf, duration=total, fps=44100)


# ---------------------------------------------------------------- build
def build(script, tag):
    lines = script["lines"]
    stock = []
    try:
        stock = pexels_clips(script["search_query"], 5)
    except Exception as e:
        print("stock failed:", e)
    imgs = []
    if not stock and os.getenv("AI_IMAGES", "1") == "1":
        nimg = min(5, len(lines))
        for j in range(nimg):
            first = lines[j * len(lines) // nimg]
            prompt = (first.get("visual") or script["topic"]) + \
                     ", cinematic, dramatic lighting, vertical photo, highly detailed, no text"
            p = f"{OUT}/{tag}_img{j}.jpg"
            if ai_image(prompt, p, random.randint(1, 99999)): imgs.append(p)
            time.sleep(1.5)
    print(f"[{tag}] visuals: stock={len(stock)} ai_images={len(imgs)}")
    pal = random.Random(tag).choice(PALETTES)
    segs = []
    for i, ln in enumerate(lines):
        mp3 = f"{OUT}/{tag}_v{i}.mp3"; asyncio.run(tts(ln["voice"], mp3))
        a = AudioFileClip(mp3); d = a.duration + 0.15
        if stock:
            c = VideoFileClip(stock[i % len(stock)]).without_audio()
            c = c.resize(max(W / c.w, H / c.h))
            c = c.crop(x_center=c.w / 2, y_center=c.h / 2, width=W, height=H).fx(vfx.loop, duration=d)
        elif imgs:
            c = kb_clip(imgs[min(i * len(imgs) // len(lines), len(imgs) - 1)], d, i)
        else:
            c = anim_bg(d, pal, i)
        layers = [c, vignette(d), sub_clip(ln["sub"], d, 1050 if i else 900, hook=(i == 0))]
        segs.append(CompositeVideoClip(layers, size=(W, H)).set_duration(d).set_audio(a))
    final = concatenate_videoclips(segs, method="compose")
    voice = final.audio
    total = final.duration
    def bar(t):
        f = np.zeros((16, W, 3), "uint8"); f[:, :int(W * min(t / total, 1))] = (255, 221, 0)
        return f
    bar_clip = VideoClip(bar, duration=total).set_position((0, 70))
    final = CompositeVideoClip([final, bar_clip], size=(W, H)).set_duration(total)
    final = final.set_audio(CompositeAudioClip([voice, ambient(total)]))
    path = f"{OUT}/reel_{tag}.mp4"
    final.write_videofile(path, fps=30, codec="libx264", audio_codec="aac", audio_fps=44100,
                          bitrate="3500k", preset="veryfast", logger=None)
    return path

def host_public(path):
    tag = "reels-" + datetime.date.today().isoformat()
    subprocess.run(["gh", "release", "create", tag, "--notes", "auto"], check=False)
    subprocess.run(["gh", "release", "upload", tag, path, "--clobber"], check=True)
    return f"https://github.com/{REPO}/releases/download/{tag}/{os.path.basename(path)}"
