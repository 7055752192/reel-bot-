"""Daily: research trends, make 5 reels, send each to Telegram for Approve/Reject."""
import os, json, datetime, requests
from reel_bot import get_trends, write_scripts, build, host_public

TG, CHAT = os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]
API = f"https://api.telegram.org/bot{TG}"
pending = json.load(open("pending.json")) if os.path.exists("pending.json") else {}

today = datetime.date.today().strftime("%m%d")
requests.post(f"{API}/sendMessage", data={"chat_id": CHAT, "text": "🔎 Trends research ho gayi, aaj ki 5 reels ban rahi hain..."})
for i, s in enumerate(write_scripts(get_trends(), 5)):
    try:
        rid = f"{today}{i}"
        path = build(s, rid); url = host_public(path)
        caption = f"{s['caption']}\n\n{s['hashtags']}"
        pending[rid] = {"url": url, "caption": caption, "status": "pending"}
        kb = {"inline_keyboard": [[{"text": "✅ Approve", "callback_data": f"ok:{rid}"},
                                   {"text": "❌ Reject",  "callback_data": f"no:{rid}"}]]}
        with open(path, "rb") as f:
            requests.post(f"{API}/sendVideo", files={"video": f}, timeout=300, data={
                "chat_id": CHAT, "caption": f"Reel {i+1}: {s['topic']}\n\n{caption}"[:1000],
                "reply_markup": json.dumps(kb), "supports_streaming": "true"})
    except Exception as e:
        print("reel failed:", i, e)
json.dump(pending, open("pending.json", "w"), indent=1)
