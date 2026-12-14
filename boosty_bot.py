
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

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0",
    "Referer": "https://boosty.to/"
})


def save_state(seen):
    temp = DB.with_suffix(".tmp")
    temp.write_text(
        json.dumps({
            "initialized": True,
            "seen": sorted(seen)
        }, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    temp.replace(DB)


def get_all_posts():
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

        response = session.get(API, params=params, timeout=30)
        response.raise_for_status()
        result = response.json()

        data = result.get("data")
        extra = result.get("extra") or {}

        if not isinstance(data, list):
            raise RuntimeError("Неверный ответ Boosty API")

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
    response = session.get(
        f"{API}{post_id}",
        params={
            "comments_limit": 0,
            "reply_limit": 0
        },
        timeout=30
    )

    response.raise_for_status()
    result = response.json()

    if isinstance(result.get("data"), dict):
        return result["data"]

    return result


def find_original_image(post):
    images = []

    def scan(blocks):
        if isinstance(blocks, dict):
            if blocks.get("type") == "image":
                url = blocks.get("url")
                if isinstance(url, str):
                    parsed = urlparse(url)
                    if parsed.scheme == "https":
                        images.append(url)

            for value in blocks.values():
                if isinstance(value, (dict, list)):
                    scan(value)

        elif isinstance(blocks, list):
            for item in blocks:
                scan(item)

    # Сначала ищем изображения в основном содержимом.
    scan(post.get("data", []))

    # Если там нет изображения, проверяем обложку/тизер.
    if not images:
        scan(post.get("teaser", []))

    return images[0] if images else None


def send_post(post):
    post_id = str(post.get("id") or post.get("postId"))

    details = get_post_details(post_id)

    title = (
        details.get("title")
        or post.get("title")
        or "Новая публикация"
    )

    image_url = find_original_image(details)

    if not image_url:
        raise RuntimeError(
            f"Не найдено оригинальное изображение поста {post_id}"
        )

    post_url = f"https://boosty.to/{BLOG}/posts/{post_id}"

    # Загружаем оригинальное изображение.
    image_response = session.get(
        image_url,
        timeout=60
    )
    image_response.raise_for_status()

    image_data = image_response.content

    if len(image_data) > 10 * 1024 * 1024:
        raise RuntimeError(
            f"Изображение слишком большое: {len(image_data)} байт"
        )

    content_type = image_response.headers.get(
        "Content-Type", "image/jpeg"
    ).split(";")[0]

    extension = {
        "image/png": "png",
        "image/webp": "webp",
        "image/jpeg": "jpg"
    }.get(content_type, "jpg")

    caption = (
        f"<b>{html.escape(title)}</b>\n\n"
        f'<a href="{html.escape(post_url, quote=True)}">'
        "Открыть публикацию на Boosty</a>"
    )

    # Отправляем изображение с названием и ссылкой.
    response = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendPhoto",
        data={
            "chat_id": CHAT_ID,
            "caption": caption[:1024],
            "parse_mode": "HTML"
        },
        files={
            "photo": (
                f"boosty_{post_id}.{extension}",
                image_data,
                content_type
            )
        },
        timeout=60
    )

    response.raise_for_status()
    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(
            f"Telegram не принял изображение: {result}"
        )

    print("Успешно опубликовано:", title)


def main():
    posts = get_all_posts()

    if DB.exists():
        old_data = json.loads(
            DB.read_text(encoding="utf-8")
        )
    else:
        old_data = None

    # Если база ещё не инициализирована,
    # сохраняем старые публикации без отправки.
    if (
        not isinstance(old_data, dict)
        or not old_data.get("initialized")
    ):
        seen = set()

        if isinstance(old_data, list):
            seen.update(str(x) for x in old_data)

        for post in posts:
            post_id = post.get("id") or post.get("postId")
            seen.add(str(post_id))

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

    sent = 0
    failed = 0

    # Публикуем новые записи от старых к свежим.
    for post in reversed(new_posts):
        post_id = str(post.get("id") or post.get("postId"))

        try:
            send_post(post)

            # Сохраняем ID только после успешной отправки.
            seen.add(post_id)
            save_state(seen)
            sent += 1

        except Exception as error:
            failed += 1
            print(
                f"Ошибка публикации {post_id}: {error}"
            )

    print(
        f"Проверка завершена. "
        f"Отправлено: {sent}. Ошибок: {failed}."
    )


if __name__ == "__main__":
    main()
    
