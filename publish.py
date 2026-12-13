"""Every ~10 min: read Telegram button presses, post approved reels to Instagram."""
import os, json, time, requests

TG, CHAT = os.environ["TELEGRAM_BOT_TOKEN"], int(os.environ["TELEGRAM_CHAT_ID"])
IG_ID, IG_TOKEN = os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"]
API = f"https://api.telegram.org/bot{TG}"
G = os.getenv("IG_API_BASE", "https://graph.facebook.com")   # unversioned = app default; works with system-user (Facebook/Unified login) tokens
load = lambda p, d: json.load(open(p)) if os.path.exists(p) else d
pending, state = load("pending.json", {}), load("state.json", {"offset": 0})

def say(t): requests.post(f"{API}/sendMessage", data={"chat_id": CHAT, "text": t})

def post_instagram(url, caption):
    r = requests.post(f"{G}/{IG_ID}/media", data={"media_type": "REELS", "video_url": url,
        "caption": caption, "share_to_feed": "true", "access_token": IG_TOKEN}).json()
    if "id" not in r:
        raise RuntimeError("create fail: " + str(r)[:300])
    cid = r["id"]
    for _ in range(40):
        st = requests.get(f"{G}/{cid}", params={"fields": "status_code", "access_token": IG_TOKEN}).json()
        if st.get("status_code") == "FINISHED": break
        if st.get("status_code") == "ERROR": raise RuntimeError("IG processing error: " + str(st)[:200])
        time.sleep(15)
    else:
        raise RuntimeError("IG processing timeout: " + str(st)[:200])
    p = requests.post(f"{G}/{IG_ID}/media_publish", data={"creation_id": cid, "access_token": IG_TOKEN}).json()
    if "id" not in p:
        raise RuntimeError("publish fail: " + str(p)[:300])
    return p

for u in requests.get(f"{API}/getUpdates", params={"offset": state["offset"]}).json().get("result", []):
    state["offset"] = u["update_id"] + 1
    cb = u.get("callback_query")
    if not cb or cb["from"]["id"] != CHAT: continue
    act, rid = cb["data"].split(":")
    item = pending.get(rid)
    requests.post(f"{API}/answerCallbackQuery", data={"callback_query_id": cb["id"]})
    if not item or item["status"] != "pending": continue
    if act == "no":
        item["status"] = "rejected"; say(f"❌ Reject kar di ({rid})")
    else:
        try:
            post_instagram(item["url"], item["caption"])
            item["status"] = "posted"; say(f"✅ Instagram par post ho gayi ({rid})")
        except Exception as e:
            item["status"] = "failed"; say(f"⚠️ Post fail ({rid}): {e}")

json.dump(pending, open("pending.json", "w"), indent=1)
json.dump(state, open("state.json", "w"))
