import os
import json
import feedparser
import requests
from datetime import datetime, timezone, timedelta

TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

# === Сюда вставь свои два YouTube Channel ID ===
RSS_FEEDS = [
    "https://www.youtube.com/feeds/videos.xml?channel_id=UCCkVBHWbA2fQlkQgSDSVzkQ",  # первый канал
    "https://www.youtube.com/feeds/videos.xml?channel_id=UCoxVyr6d4OBKEY1dHhtEkRg"   # второй канал
]

SEEN_FILE = "seen.json"
HOURS_LIMIT = 8  # Отправлять только видео/стримы за последние 8 часов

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

def is_recent(entry):
    """Проверяет, что видео/стрим опубликован не раньше чем HOURS_LIMIT часов назад"""
    try:
        published = entry.get("published_parsed") or entry.get("updated_parsed")
        if not published:
            return False
        
        pub_time = datetime(*published[:6], tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        return (now - pub_time) <= timedelta(hours=HOURS_LIMIT)
    except:
        return False

def main():
    seen = load_seen()
    new_seen = set(seen)

    for feed_url in RSS_FEEDS:
        feed = feedparser.parse(feed_url)
        
        for entry in reversed(feed.entries[:8]):  # смотрим последние 8
            video_id = entry.get("yt_videoid")
            if not video_id:
                try:
                    video_id = entry.link.split("v=")[-1].split("&")[0]
                except:
                    continue
            
            if video_id in seen:
                continue

            # Главный фильтр — только свежие видео и стримы
            if not is_recent(entry):
                continue

            title = entry.title
            link = entry.link

            # Превью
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
                print(f"Ошибка: {e}")

    save_seen(new_seen)

if __name__ == "__main__":
    main()
