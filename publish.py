"""Every ~10 min: handle Telegram buttons + auto-post pending reels (4 per day)."""
import os, json, time, requests

TG, CHAT = os.environ["TELEGRAM_BOT_TOKEN"], int(os.environ["TELEGRAM_CHAT_ID"])
IG_ID, IG_TOKEN = os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"]
API = f"https://api.telegram.org/bot{TG}"
G = os.getenv("IG_API_BASE", "https://graph.facebook.com/v21.0")
AUTO = os.getenv("AUTO_POST", "1") == "1"   # 0 kar do to sirf Approve button se post hogi
POSTS_PER_DAY = 4
GAP = 24 * 3600 // POSTS_PER_DAY             # 4 reels roz = har 6 ghante mein 1
load = lambda p, d: json.load(open(p)) if os.path.exists(p) else d
pending, state = load("pending.json", {}), load("state.json", {"offset": 0})


def say(t):
    try:
        requests.post(f"{API}/sendMessage", data={"chat_id": CHAT, "text": t[:4000]}, timeout=30)
    except Exception:
        pass


def already_posted(caption):
    try:
        r = requests.get(f"{G}/{IG_ID}/media", params={"fields": "caption", "limit": 5,
            "access_token": IG_TOKEN}, timeout=60).json()
        return any((m.get("caption") or "").startswith(caption[:40]) for m in r.get("data", []))
    except Exception:
        return False


def container_status(cid):
    try:
        return requests.get(f"{G}/{cid}", params={"fields": "status_code,status",
            "access_token": IG_TOKEN}, timeout=60).json()
    except Exception as e:
        return {"error": str(e)}


def post_instagram(url, caption):
    # 1) container banao
    r = requests.post(f"{G}/{IG_ID}/media", data={"media_type": "REELS", "video_url": url,
        "caption": caption, "access_token": IG_TOKEN}, timeout=60).json()
    if "id" not in r:
        raise RuntimeError("create fail: " + str(r)[:300])
    cid = r["id"]

    # 2) Instagram ke video process karne ka wait
    st = {}
    for _ in range(40):
        st = container_status(cid)
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") == "ERROR":
            raise RuntimeError("IG processing error: " + str(st)[:300])
        time.sleep(15)
    else:
        raise RuntimeError("IG processing timeout: " + str(st)[:300])

    # 3) publish (4 koshish)
    time.sleep(30)   # FINISHED ke baad thoda ruko
    last = None
    for attempt in range(4):
        p = requests.post(f"{G}/{IG_ID}/media_publish",
            data={"creation_id": cid, "access_token": IG_TOKEN}, timeout=60).json()
        if "id" in p:
            return p
        last = p
        time.sleep(45)
        if already_posted(caption):   # error aaya par reel live ho chuki
            return {"id": "already-live"}
    raise RuntimeError(f"publish fail: {str(last)[:250]} | video: {url} | container: {container_status(cid)}")


def do_post(rid, item):
    try:
        post_instagram(item["url"], item["caption"])
        item["status"] = "posted"
        state["last_post"] = time.time()
        say(f"✅ Instagram par post ho gayi ({rid})")
    except Exception as e:
        item["tries"] = item.get("tries", 0) + 1
        if item["tries"] >= 3:
            item["status"] = "failed"
        say(f"⚠️ Post fail ({rid}, try {item['tries']}): {e}")


# 1) Telegram buttons
for u in requests.get(f"{API}/getUpdates", params={"offset": state["offset"]}, timeout=60).json().get("result", []):
    state["offset"] = u["update_id"] + 1
    cb = u.get("callback_query")
    if not cb or cb["from"]["id"] != CHAT:
        continue
    act, rid = cb["data"].split(":")
    item = pending.get(rid)
    requests.post(f"{API}/answerCallbackQuery", data={"callback_query_id": cb["id"]}, timeout=30)
    if not item or item["status"] != "pending":
        continue
    if act == "no":
        item["status"] = "rejected"
        say(f"❌ Reject kar di ({rid})")
    else:
        do_post(rid, item)

# 2) Auto-post: roz 4 reels (har 6 ghante mein 1)
if AUTO and time.time() - state.get("last_post", 0) > GAP:
    waiting = [rid for rid in sorted(pending) if pending[rid]["status"] == "pending"]
    if waiting:
        state["empty_warned"] = False
        do_post(waiting[0], pending[waiting[0]])
    elif not state.get("empty_warned"):
        say("📭 Post karne ke liye koi pending reel nahi bachi. Generate workflow check karo.")
        state["empty_warned"] = True

json.dump(pending, open("pending.json", "w"), indent=1)
json.dump(state, open("state.json", "w"))
