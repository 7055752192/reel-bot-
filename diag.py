import os, json, requests
G = "https://graph.facebook.com"
ID, T = os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"]
CHAT, TG = os.environ["TELEGRAM_CHAT_ID"], os.environ["TELEGRAM_BOT_TOKEN"]

def get(path, **p):
    p["access_token"] = T
    try: return requests.get(f"{G}/{path}", params=p, timeout=60).json()
    except Exception as e: return {"exception": str(e)}

out = {
 "account": get(ID, fields="username,media_count,followers_count"),
 "publish_limit": get(f"{ID}/content_publishing_limit", fields="quota_usage,config"),
 "token": get("debug_token", input_token=T).get("data", get("debug_token", input_token=T)),
 "recent_media": get(f"{ID}/media", fields="id,media_type,timestamp", limit=3),
}
txt = json.dumps(out, indent=1)[:3800]
print(txt)
requests.post(f"https://api.telegram.org/bot{TG}/sendMessage", data={"chat_id": CHAT, "text": "DIAG\n" + txt})
