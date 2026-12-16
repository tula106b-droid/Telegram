
import os
import json
import feedparser
import requests
import html

from datetime import datetime, timezone, timedelta

TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

RSS_FEEDS = [
    "https://www.youtube.com/feeds/videos.xml?channel_id=UCCkVBHWbA2fQlkQgSDSVzkQ",
    "https://www.youtube.com/feeds/videos.xml?channel_id=UCoxVyr6d4OBKEY1dHhtEkRg"
]

SEEN_FILE = "seen.json"
HOURS_LIMIT = 8


def load_seen():
    if not os.path.exists(SEEN_FILE):
        return set()

    try:
        with open(SEEN_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return set(data) if isinstance(data, list) else set()
    except Exception as e:
        print(f"Ошибка чтения seen.json: {e}")
        raise


def save_seen(seen):
    temp_file = SEEN_FILE + ".tmp"

    with open(temp_file, "w", encoding="utf-8") as f:
        json.dump(sorted(seen), f, ensure_ascii=False)

    os.replace(temp_file, SEEN_FILE)


def is_recent(entry):
    try:
        published = entry.get("published_parsed") or entry.get("updated_parsed")

        if not published:
            return False

        pub_time = datetime(*published[:6], tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        age = now - pub_time

        return timedelta(minutes=-5) <= age <= timedelta(hours=HOURS_LIMIT)

    except Exception as e:
        print(f"Ошибка даты публикации: {e}")
        return False


def send_telegram(entry):
    title = html.escape(entry.get("title", "Новое видео"))
    link = entry.get("link", "")

    caption = (
        f"<b>{title}</b>\n\n"
        f'<a href="{html.escape(link, quote=True)}">Смотреть на YouTube</a>'
    )

    thumbnail = None

    if entry.get("media_thumbnail"):
        thumbnail = entry.media_thumbnail[0].get("url")

    elif entry.get("media_content"):
        thumbnail = entry.media_content[0].get("url")

    if thumbnail:
        api_url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendPhoto"
        response = requests.post(
            api_url,
            data={
                "chat_id": CHAT_ID,
                "photo": thumbnail,
                "caption": caption,
                "parse_mode": "HTML"
            },
            timeout=30
        )
    else:
        api_url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        response = requests.post(
            api_url,
            data={
                "chat_id": CHAT_ID,
                "text": caption,
                "parse_mode": "HTML",
                "disable_web_page_preview": False
            },
            timeout=30
        )

    response.raise_for_status()
    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(f"Telegram API error: {result}")

    return True


def main():
    seen = load_seen()
    new_seen = set(seen)

    sent = 0
    errors = 0

    for feed_url in RSS_FEEDS:
        try:
            feed = feedparser.parse(feed_url)

            if feed.bozo and not feed.entries:
                print(f"Ошибка RSS: {feed_url}")
                errors += 1
                continue

            for entry in reversed(feed.entries[:8]):
                video_id = entry.get("yt_videoid")

                if not video_id:
                    video_id = entry.get("id", "").split(":")[-1]

                if not video_id:
                    continue

                if video_id in new_seen:
                    continue

                if not is_recent(entry):
                    continue

                try:
                    send_telegram(entry)

                    # Запоминаем сразу, чтобы не отправить повторно
                    # даже при повторении ID в другом RSS-канале.
                    new_seen.add(video_id)
                    save_seen(new_seen)

                    sent += 1
                    print(f"Отправлено: {entry.get('title')} ({video_id})")

                except Exception as e:
                    errors += 1
                    print(f"Ошибка отправки {video_id}: {e}")

        except Exception as e:
            errors += 1
            print(f"Ошибка обработки RSS: {e}")

    save_seen(new_seen)

    print(f"Проверка завершена. Отправлено: {sent}. Ошибок: {errors}.")
    print(f"Всего сохранено ID: {len(new_seen)}")


if __name__ == "__main__":
    main()
    
