import os
import json
import feedparser
import requests

TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

# === Сюда вставь свои два Channel ID ===
RSS_FEEDS = [
    "https://www.youtube.com/feeds/videos.xml?channel_id=UCCkVBHWbA2fQlkQgSDSVzkQ",  # первый канал
    "https://www.youtube.com/feeds/videos.xml?channel_id=UCoxVyr6d4OBKEY1dHhtEkRg"   # второй канал
]

SEEN_FILE = "seen.json"

def load_seen():
    if os.path.exists(SEEN_FILE):
        with open(SEEN_FILE, "r") as f:
            return set(json.load(f))
    return set()

def save_seen(seen):
    with open(SEEN_FILE, "w") as f:
        json.dump(list(seen), f)

def send_photo(photo_url, caption):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendPhoto"
    data = {
        "chat_id": CHAT_ID,
        "photo": photo_url,
        "caption": caption,
        "parse_mode": "HTML"
    }
    requests.post(url, data=data, timeout=30)

def main():
    seen = load_seen()
    new_seen = set(seen)

    for feed_url in RSS_FEEDS:
        feed = feedparser.parse(feed_url)
        
        for entry in reversed(feed.entries[:5]):
            video_id = entry.get("yt_videoid")
            if not video_id:
                video_id = entry.link.split("v=")[-1].split("&")[0]
            
            if video_id in seen:
                continue

            title = entry.title
            link = entry.link

            # Берём превью
            thumbnail = None
            if "media_thumbnail" in entry and entry.media_thumbnail:
                thumbnail = entry.media_thumbnail[0]["url"]
            elif hasattr(entry, "media_content") and entry.media_content:
                thumbnail = entry.media_content[0].get("url")

            caption = f"<b>{title}</b>\n\n<a href=\"{link}\">Смотреть на YouTube</a>"

            try:
                if thumbnail:
                    send_photo(thumbnail, caption)
                else:
                    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
                    requests.post(url, data={
                        "chat_id": CHAT_ID,
                        "text": caption,
                        "parse_mode": "HTML",
                        "disable_web_page_preview": False
                    }, timeout=30)
                
                print(f"Отправлено: {title}")
                new_seen.add(video_id)
            except Exception as e:
                print(f"Ошибка при отправке: {e}")

    save_seen(new_seen)

if __name__ == "__main__":
    main()
