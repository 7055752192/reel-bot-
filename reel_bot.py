"""Library: trends -> Hinglish explainer script (with card specs) -> voice -> motion-graphic cards -> mp4.
Style: dark background + gold accent, big condensed numbers, animated bars/tags (drawn in code, no stock/API keys)."""
import os, json, re, asyncio, random, subprocess, datetime, textwrap, math
import requests, edge_tts, numpy as np
from anthropic import Anthropic
from PIL import Image, ImageDraw, ImageFont
from moviepy.editor import (VideoClip, AudioFileClip, AudioClip, ImageClip, CompositeVideoClip,
                            CompositeAudioClip, concatenate_videoclips, vfx)

NICHE = os.getenv("NICHE", "money & economy explainers: rupee, dollar, gold, oil, inflation, banking, saving and investing basics")
MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
VOICE = os.getenv("VOICE", "hi-IN-SwaraNeural")   # male: hi-IN-MadhurNeural
REPO  = os.getenv("GITHUB_REPOSITORY", "")
FPS   = 24
W, H  = 1080, 1920
OUT = "out"; os.makedirs(OUT, exist_ok=True)
GOLD = (232, 184, 75); CREAM = (236, 228, 208); MUTED = (150, 140, 120); DARK = (14, 14, 16)

# ---------------------------------------------------------------- fonts
F_SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
F_BIG = os.path.join(OUT, "Anton-Regular.ttf")
if not os.path.exists(F_BIG):
    try:
        r = requests.get("https://raw.githubusercontent.com/google/fonts/main/ofl/anton/Anton-Regular.ttf", timeout=60)
        if r.status_code == 200 and len(r.content) > 50000:
            open(F_BIG, "wb").write(r.content)
    except Exception as e:
        print("font download failed:", e)
if not os.path.exists(F_BIG):
    F_BIG = F_SANS

def font(path, size):
    try: return ImageFont.truetype(path, size)
    except Exception: return ImageFont.truetype(F_SANS, size)


# ---------------------------------------------------------------- research + script
def get_trends():
    out = []
    try:
        from pytrends.request import TrendReq
        out += TrendReq(hl="en-IN", tz=330).trending_searches(pn="india")[0].tolist()[:20]
    except Exception as e:
        print("google trends failed:", e)
    yt = os.getenv("YOUTUBE_API_KEY")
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
Choose the {n} most VIRAL-potential, different topics for this niche (use a trend where it fits, otherwise a proven evergreen curiosity topic).
For each, write ONE Instagram Reel explainer script (30-40 sec) told as an animated infographic story.
Rules:
- 8 to 10 lines. First line = scroll-stopping hook (shocking fact or question). Last line = CTA (follow / save / comment).
- Short punchy Hinglish lines. Build a mini story: surprising fact, a comparison, a number, a twist.
- FACTS: use only widely known, verifiable facts and rounded numbers. Never invent statistics, no investment/trading advice, no income promises.
- Every line has a "card" that is shown on screen. Use at least 4 different card types in each reel.
Card types (use exactly these keys):
 {{"type":"title","text":"max 6 words","small":"tiny label e.g. year/category (optional)"}}
 {{"type":"stat","big":"one number with unit, e.g. 8,133 t or 40% or ₹90","small":"short label"}}
 {{"type":"bars","title":"short title","items":[["label",number],["label",number]]}}   (2-4 items, numbers only)
 {{"type":"tag","top":"$1","bottom":"₹90"}}   (price / exchange / before-after)
 {{"type":"versus","title":"optional","left":["label","value"],"right":["label","value"]}}
 {{"type":"list","title":"short title","items":["item","item","item"]}}   (2-4 items, max 4 words each)
Return ONLY a JSON array of {n} objects:
{{"topic":"short topic","lines":[{{"sub":"Hinglish line in Roman script (max 9 words)","voice":"same line in Devanagari Hindi for TTS","card":{{...}}}}],
 "caption":"Hinglish caption with a hook","hashtags":"10 hashtags"}}"""
    if os.getenv("GEMINI_API_KEY"):
        txt = gemini_text(prompt)
    else:
        r = Anthropic().messages.create(model=MODEL, max_tokens=8000,
                                        messages=[{"role": "user", "content": prompt}])
        txt = r.content[0].text
    return json.loads(re.sub(r"```json|```", "", txt).strip())

async def tts(text, path):
    await edge_tts.Communicate(text, VOICE, rate="+8%").save(path)


# ---------------------------------------------------------------- motion-graphic cards
def ease(p): p = min(max(p, 0), 1); return 1 - (1 - p) ** 3
def fade(c, a): return tuple(int(v * a + DARK[k] * (1 - a)) for k, v in enumerate(c))

_BG = None
def bg():
    global _BG
    if _BG is None:
        yy, xx = np.mgrid[0:H, 0:W]
        r = np.sqrt(((xx - W / 2) / (W * 0.8)) ** 2 + ((yy - H * 0.42) / (H * 0.55)) ** 2)
        v = np.clip(1 - r, 0, 1) ** 1.4
        base = np.array(DARK, float); glow = np.array([46, 44, 40], float)
        _BG = (base + (glow - base) * v[..., None]).astype("uint8")
    return _BG

def new_img(): return Image.fromarray(bg().copy())

def ctext(d, text, f, y, fill, spacing=0):
    w = d.textlength(text, font=f) + spacing * max(len(text) - 1, 0)
    x = (W - w) / 2
    if spacing:
        for ch in text:
            d.text((x, y), ch, font=f, fill=fill); x += d.textlength(ch, font=f) + spacing
    else:
        d.text((x, y), text, font=f, fill=fill)

def wrap_px(d, text, f, maxw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= maxw or not cur: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

def parse_num(s):
    m = re.search(r"\d[\d,]*\.?\d*", str(s))
    if not m: return None
    try: return m.start(), m.end(), float(m.group().replace(",", "")), ("." in m.group())
    except ValueError: return None

def card_title(c, d):
    text = str(c.get("text", ""))[:60].upper(); small = str(c.get("small", ""))[:40].upper()
    fb = font(F_BIG, 150); fs = font(F_SANS, 40); dm = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    lines = wrap_px(dm, text, fb, 900); lh = 175; y0 = 860 - lh * len(lines) / 2
    def frame(t):
        im = new_img(); dr = ImageDraw.Draw(im)
        if small: ctext(dr, small, fs, y0 - 110, fade(GOLD, ease(t / 0.5)), spacing=6)
        for k, ln in enumerate(lines):
            a = ease((t - 0.18 * k) / 0.5); yy = y0 + k * lh + (1 - a) * 60
            ctext(dr, ln, fb, yy, fade(CREAM if k else GOLD, a))
        bw = 420 * ease((t - 0.2 * len(lines)) / 0.7)
        dr.rectangle((W / 2 - bw / 2, y0 + lh * len(lines) + 30, W / 2 + bw / 2, y0 + lh * len(lines) + 37), fill=GOLD)
        return np.array(im)
    return VideoClip(frame, duration=d)

def card_stat(c, d):
    big = str(c.get("big", "")); small = str(c.get("small", ""))[:60]
    pf = parse_num(big); fb = font(F_BIG, 270 if len(big) < 8 else (200 if len(big) < 11 else 150)); fs = font(F_SANS, 40)
    def frame(t):
        p = ease(t / min(d * 0.55, 1.4)); a = ease(t / 0.5); txt = big
        if pf:
            s, e, v, dec = pf; cur = v * p
            txt = big[:s] + (f"{cur:,.1f}" if dec else f"{int(round(cur)):,}") + big[e:]
        im = new_img(); dr = ImageDraw.Draw(im); y = 760 + (1 - ease(t / 0.6)) * 70
        ctext(dr, txt, fb, y, fade(GOLD, a))
        bw = 520 * ease((t - 0.2) / 0.8)
        dr.rectangle((W / 2 - bw / 2, y + 340, W / 2 + bw / 2, y + 348), fill=GOLD)
        ctext(dr, small.upper(), fs, y + 385, fade(CREAM, ease((t - 0.4) / 0.6)), spacing=4)
        return np.array(im)
    return VideoClip(frame, duration=d)

def card_bars(c, d):
    items = [(str(a)[:14], float(b)) for a, b in c.get("items", [])][:4]
    if len(items) < 2: raise ValueError("bars needs 2+ items")
    title = str(c.get("title", ""))[:40]
    fb = font(F_BIG, 90); fl = font(F_SANS, 34); ft = font(F_SANS, 40)
    mx = max(v for _, v in items) or 1; n = len(items)
    bw = 230 if n <= 3 else 180; gap = 110 if n <= 3 else 60
    x0 = (W - (n * bw + (n - 1) * gap)) / 2; base = 1300; maxh = 640
    def frame(t):
        im = new_img(); dr = ImageDraw.Draw(im)
        ctext(dr, title.upper(), ft, 380, CREAM, spacing=4)
        for k, (lab, v) in enumerate(items):
            p = ease((t - 0.15 * k) / 1.1); h = max(maxh * (v / mx) * p, 4); x = x0 + k * (bw + gap)
            dr.rounded_rectangle((x, base - h, x + bw, base), radius=14, fill=GOLD if k == n - 1 else (70, 68, 64))
            s = f"{v:,.0f}" if v >= 10 else f"{v:g}"
            w = dr.textlength(s, font=fb); dr.text((x + (bw - w) / 2, base - h - 110), s, font=fb, fill=CREAM)
            w = dr.textlength(lab.upper(), font=fl); dr.text((x + (bw - w) / 2, base + 30), lab.upper(), font=fl, fill=MUTED)
        dr.rectangle((x0 - 40, base, x0 + n * bw + (n - 1) * gap + 40, base + 5), fill=(90, 86, 78))
        return np.array(im)
    return VideoClip(frame, duration=d)

def card_tag(c, d):
    top = str(c.get("top", ""))[:10]; bottom = str(c.get("bottom", ""))[:10]
    ft = font(F_BIG, 150); fb = font(F_BIG, 190)
    def frame(t):
        tag = Image.new("RGBA", (560, 760), (0, 0, 0, 0)); g = ImageDraw.Draw(tag)
        g.polygon([(280, 0), (540, 160), (540, 740), (20, 740), (20, 160)], fill=(26, 24, 22, 255), outline=GOLD, width=6)
        g.ellipse((256, 130, 304, 178), outline=GOLD, width=6)
        w = g.textlength(top, font=ft); g.text((280 - w / 2, 250), top, font=ft, fill=CREAM)
        g.line((90, 480, 470, 480), fill=GOLD, width=4)
        w = g.textlength(bottom, font=fb); g.text((280 - w / 2, 510), bottom, font=fb, fill=GOLD)
        ang = 14 * math.exp(-1.6 * t) * math.cos(6 * t)
        rot = tag.rotate(ang, resample=Image.BICUBIC, center=(280, 0))
        im = new_img().convert("RGBA"); im.alpha_composite(rot, (260, int(380 + (1 - ease(t / 0.5)) * -300)))
        return np.array(im.convert("RGB"))
    return VideoClip(frame, duration=d)

def card_versus(c, d):
    L = [str(x)[:16] for x in c.get("left", ["", ""])][:2]; R = [str(x)[:16] for x in c.get("right", ["", ""])][:2]
    title = str(c.get("title", ""))[:40]; fb = font(F_BIG, 130); fl = font(F_SANS, 36); fv = font(F_BIG, 90)
    def frame(t):
        im = new_img(); dr = ImageDraw.Draw(im)
        if title: ctext(dr, title.upper(), font(F_SANS, 40), 420, CREAM, spacing=4)
        for k, (lab, val, cx, col) in enumerate([(L[0], L[1], W * 0.27, CREAM), (R[0], R[1], W * 0.73, GOLD)]):
            a = ease((t - 0.25 * k) / 0.6); y = 800 + (1 - a) * 60
            f = fb if len(val) <= 6 else fv
            w = dr.textlength(val, font=f); dr.text((cx - w / 2, y), val, font=f, fill=fade(col, a))
            w = dr.textlength(lab.upper(), font=fl); dr.text((cx - w / 2, y + 190), lab.upper(), font=fl, fill=fade(MUTED, a))
        a = ease((t - 0.5) / 0.4); r = 62 * a
        dr.ellipse((W / 2 - r, 900 - r, W / 2 + r, 900 + r), outline=GOLD, width=5)
        if a > 0.6:
            w = dr.textlength("VS", font=fl); dr.text((W / 2 - w / 2, 880), "VS", font=fl, fill=GOLD)
        return np.array(im)
    return VideoClip(frame, duration=d)

def card_list(c, d):
    items = [str(x)[:34] for x in c.get("items", [])][:4]
    if not items: raise ValueError("list needs items")
    title = str(c.get("title", ""))[:40]; ft = font(F_BIG, 100); fi = font(F_SANS, 54)
    dm = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    def frame(t):
        im = new_img(); dr = ImageDraw.Draw(im)
        ctext(dr, title.upper(), ft, 560, GOLD)
        dr.rectangle((W / 2 - 160, 690, W / 2 + 160, 696), fill=GOLD)
        for k, it in enumerate(items):
            a = ease((t - 0.35 - 0.45 * k) / 0.5); y = 790 + k * 150 + (1 - a) * 40
            dr.rounded_rectangle((130, y + 12, 160, y + 42), radius=6, fill=fade(GOLD, a))
            dr.text((200, y), it.upper(), font=fi, fill=fade(CREAM, a))
        return np.array(im)
    return VideoClip(frame, duration=d)

CARDS = {"title": card_title, "stat": card_stat, "bars": card_bars, "tag": card_tag,
         "versus": card_versus, "list": card_list}

def make_card(spec, d, fallback_text):
    try:
        return CARDS[str(spec.get("type", "")).lower()](spec, d)
    except Exception as e:
        print("card fallback:", e)
        return card_title({"text": fallback_text}, d)

_VIG = None
def sub_clip(text, dur, y_pos=1500):
    f = font(F_SANS, 62)
    lines = textwrap.wrap(text.upper(), 22); lh = 96
    img = Image.new("RGBA", (W, lh * len(lines) + 40), (0, 0, 0, 0)); d = ImageDraw.Draw(img); y = 10
    for ln in lines:
        w = d.textlength(ln, font=f)
        d.rounded_rectangle(((W - w) / 2 - 26, y - 2, (W + w) / 2 + 26, y + 76), radius=20, fill=(0, 0, 0, 170))
        d.text(((W - w) / 2, y), ln, font=f, fill="white")
        y += lh
    return ImageClip(np.array(img)).set_duration(dur).set_position(("center", y_pos))

def ambient(total):
    notes = [(110.0, 130.81, 164.81), (98.0, 123.47, 146.83), (87.31, 110.0, 130.81), (98.0, 123.47, 146.83)]
    def mf(t):
        t = np.atleast_1d(t).astype(float); idx = (t // 6).astype(int) % len(notes)
        sig = np.zeros_like(t)
        for k in range(3):
            sig += np.sin(2 * np.pi * np.array([notes[i][k] for i in idx]) * t)
        env = 0.5 - 0.5 * np.cos(2 * np.pi * t / 6)
        sig = sig / 3 * env * 0.07
        return np.stack([sig, sig], axis=1)
    return AudioClip(mf, duration=total, fps=44100)


# ---------------------------------------------------------------- build
def build(script, tag):
    lines = script["lines"]
    segs = []
    for i, ln in enumerate(lines):
        mp3 = f"{OUT}/{tag}_v{i}.mp3"; asyncio.run(tts(ln["voice"], mp3))
        a = AudioFileClip(mp3); d = a.duration + 0.25
        spec = ln.get("card") or {}
        card = make_card(spec, d, ln.get("sub", ""))
        layers = [card]
        if str(spec.get("type", "")).lower() != "title":
            layers.append(sub_clip(ln["sub"], d))
        seg = CompositeVideoClip(layers, size=(W, H)).set_duration(d)
        seg = seg.fx(vfx.fadein, 0.1).fx(vfx.fadeout, 0.1).set_audio(a)
        segs.append(seg)
    final = concatenate_videoclips(segs, method="compose")
    voice = final.audio; total = final.duration
    def bar(t):
        f = np.zeros((16, W, 3), "uint8"); f[:, :int(W * min(t / total, 1))] = GOLD
        return f
    final = CompositeVideoClip([final, VideoClip(bar, duration=total).set_position((0, 70))],
                               size=(W, H)).set_duration(total)
    final = final.set_audio(CompositeAudioClip([voice, ambient(total)]))
    path = f"{OUT}/reel_{tag}.mp4"
    final.write_videofile(path, fps=FPS, codec="libx264", audio_codec="aac", audio_fps=44100,
                          audio_bitrate="128k", bitrate="3500k", preset="veryfast",
                          ffmpeg_params=["-movflags", "+faststart", "-pix_fmt", "yuv420p"], logger=None)
    return path

def host_public(path):
    tag = "reels-" + datetime.date.today().isoformat()
    subprocess.run(["gh", "release", "create", tag, "--notes", "auto"], check=False)
    subprocess.run(["gh", "release", "upload", tag, path, "--clobber"], check=True)
    return f"https://github.com/{REPO}/releases/download/{tag}/{os.path.basename(path)}"
