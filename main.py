
import os
import json
import html
import feedparser
import requests

from datetime import datetime, timezone, timedelta

TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

RSS_FEEDS = [
    "https://www.youtube.com/feeds/videos.xml?channel_id=UCCkVBHWbA2fQlkQgSDSVzkQ",
    "https://www.youtube.com/feeds/videos.xml?channel_id=UCoxVyr6d4OBKEY1dHhtEkRg"
]

SEEN_FILE = "seen.json"
HOURS_LIMIT = 8
INITIALIZED_FILE = "youtube_initialized.json"


def load_seen():
    if not os.path.exists(SEEN_FILE):
        return set()

    with open(SEEN_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, list):
        raise RuntimeError("Неверный формат seen.json")

    return set(data)


def save_seen(seen):
    temp = SEEN_FILE + ".tmp"

    with open(temp, "w", encoding="utf-8") as f:
        json.dump(sorted(seen), f, ensure_ascii=False)

    os.replace(temp, SEEN_FILE)


def is_recent(entry):
    published = entry.get("published_parsed") or entry.get("updated_parsed")

    if not published:
        return False

    pub_time = datetime(*published[:6], tzinfo=timezone.utc)
    age = datetime.now(timezone.utc) - pub_time

    return timedelta(minutes=-5) <= age <= timedelta(hours=HOURS_LIMIT)


def get_video_id(entry):
    video_id = entry.get("yt_videoid")

    if not video_id:
        video_id = entry.get("id", "").split(":")[-1]

    return video_id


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
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendPhoto"
        response = requests.post(
            url,
            data={
                "chat_id": CHAT_ID,
                "photo": thumbnail,
                "caption": caption,
                "parse_mode": "HTML"
            },
            timeout=30
        )
    else:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        response = requests.post(
            url,
            data={
                "chat_id": CHAT_ID,
                "text": caption,
                "parse_mode": "HTML"
            },
            timeout=30
        )

    response.raise_for_status()
    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(str(result))

    return True


def main():
    seen = load_seen()
    new_seen = set(seen)

    feeds = []
    errors = 0

    for feed_url in RSS_FEEDS:
        try:
            feed = feedparser.parse(feed_url)

            if feed.bozo and not feed.entries:
                print("Ошибка RSS:", feed_url)
                errors += 1
                continue

            feeds.append(feed.entries)

        except Exception as error:
            print("Ошибка получения RSS:", error)
            errors += 1

    if len(feeds) != len(RSS_FEEDS):
        raise RuntimeError(
            "Не все RSS-каналы доступны. История не инициализирована."
        )

    # Первый запуск: запоминаем существующие видео,
    # ничего не отправляя в Telegram.
    if not os.path.exists(INITIALIZED_FILE):
        for entries in feeds:
            for entry in entries:
                video_id = get_video_id(entry)
                if video_id:
                    new_seen.add(video_id)

        save_seen(new_seen)

        with open(INITIALIZED_FILE, "w", encoding="utf-8") as f:
            json.dump({"initialized": True}, f)

        print("Первичная история создана.")
        print("Старые видео не отправлялись.")
        print("Всего сохранено ID:", len(new_seen))
        return

    sent = 0

    for entries in feeds:
        for entry in reversed(entries):
            video_id = get_video_id(entry)

            if not video_id or video_id in new_seen:
                continue

            if not is_recent(entry):
                new_seen.add(video_id)
                continue

            try:
                send_telegram(entry)

                new_seen.add(video_id)
                save_seen(new_seen)

                sent += 1
                print("Отправлено:", entry.get("title"))

            except Exception as error:
                errors += 1
                print("Ошибка отправки:", video_id, error)

    save_seen(new_seen)

    print(
        f"Проверка завершена. Отправлено: {sent}. Ошибок: {errors}."
    )
    print("Всего сохранено ID:", len(new_seen))


if __name__ == "__main__":
    main()
    
