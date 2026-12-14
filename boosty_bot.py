
import os
import json
import html
import requests
from pathlib import Path
from urllib.parse import urlparse

BLOG = "satantango"
API = f"https://api.boosty.to/v1/blog/{BLOG}/post/"
DB = Path("boosty_seen.json")
TOKEN = os.environ["BOOSTY_BOT_TOKEN"]
CHAT_ID = "@satantang"
LIMIT = 100


def save_state(seen, initialized=True):
    temp = DB.with_suffix(".tmp")
    temp.write_text(
        json.dumps({
            "initialized": initialized,
            "seen": sorted(seen)
        }, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    temp.replace(DB)


def get_all_posts():
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0"})

    posts = []
    offset = None
    used_offsets = set()

    while True:
        params = {
            "limit": LIMIT,
            "comments_limit": 0,
            "reply_limit": 0,
            "is_only_allowed": "false"
        }

        if offset:
            params["offset"] = offset

        r = session.get(API, params=params, timeout=30)
        r.raise_for_status()
        result = r.json()

        data = result.get("data")
        extra = result.get("extra") or {}

        if not isinstance(data, list):
            raise RuntimeError("Неожиданный ответ Boosty")

        if not data:
            break

        posts.extend(
            p for p in data
            if isinstance(p, dict)
            and (p.get("id") or p.get("postId"))
        )

        if extra.get("isLast") is True:
            break

        next_offset = extra.get("offset")

        if not next_offset:
            if len(data) < LIMIT:
                break
            raise RuntimeError("Boosty не вернул offset")

        if next_offset in used_offsets:
            raise RuntimeError("Повтор offset")

        used_offsets.add(next_offset)
        offset = next_offset

    if not posts:
        raise RuntimeError("Boosty не вернул публикации")

    return posts


def get_post_details(post_id):
    url = f"{API}{post_id}"
    r = requests.get(
        url,
        params={"comments_limit": 0, "reply_limit": 0},
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=30
    )
    r.raise_for_status()
    result = r.json()

    if isinstance(result.get("data"), dict):
        return result["data"]

    return result


def find_images(obj):
    found = []

    def walk(item):
        if isinstance(item, dict):
            kind = str(item.get("type", "")).lower()

            if "image" in kind or "photo" in kind:
                for key in ("url", "src", "original", "imageUrl"):
                    value = item.get(key)
                    if isinstance(value, str):
                        found.append(value)

                for key in ("content", "image", "media", "data"):
                    if key in item:
                        walk(item[key])

            else:
                for value in item.values():
                    walk(value)

        elif isinstance(item, list):
            for value in item:
                walk(value)

    walk(obj)

    valid = []
    for url in found:
        parsed = urlparse(url)
        if parsed.scheme == "https" and url not in valid:
            valid.append(url)

    return valid


def send_post(post):
    post_id = str(post.get("id") or post.get("postId"))

    details = get_post_details(post_id)

    title = (
        details.get("title")
        or post.get("title")
        or "Новая публикация"
    )

    title = html.escape(title)

    url = f"https://boosty.to/{BLOG}/posts/{post_id}"

    images = find_images(details)

    if not images:
        raise RuntimeError(
            f"У публикации {post_id} не удалось найти изображение. "
            "Пост не отмечен отправленным."
        )

    caption = (
        f"<b>{title}</b>\n\n"
        f'<a href="{html.escape(url, quote=True)}">'
        "Открыть публикацию на Boosty</a>"
    )

    response = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendPhoto",
        json={
            "chat_id": CHAT_ID,
            "photo": images[0],
            "caption": caption,
            "parse_mode": "HTML"
        },
        timeout=60
    )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(
            "Telegram не подтвердил отправку: "
            + str(result)
        )

    print("Отправлено:", title)


def main():
    posts = get_all_posts()

    if DB.exists():
        old_data = json.loads(DB.read_text(encoding="utf-8"))
    else:
        old_data = None

    if not isinstance(old_data, dict) or not old_data.get("initialized"):
        seen = set()

        if isinstance(old_data, list):
            seen.update(str(x) for x in old_data)

        for post in posts:
            seen.add(str(post.get("id") or post.get("postId")))

        save_state(seen)
        print(
            "История сохранена:",
            len(seen),
            "публикаций. Отправки не было."
        )
        return

    seen = set(old_data.get("seen", []))

    new_posts = [
        p for p in posts
        if str(p.get("id") or p.get("postId")) not in seen
    ]

    for post in reversed(new_posts):
        post_id = str(post.get("id") or post.get("postId"))

        send_post(post)

        seen.add(post_id)
        save_state(seen)

    print(
        "Проверка завершена. Новых публикаций:",
        len(new_posts)
    )


if __name__ == "__main__":
    main()
    
