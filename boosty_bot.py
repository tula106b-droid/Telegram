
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


def save_state(seen, initialized):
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
            "is_only_allowed": "false",
        }

        if offset:
            params["offset"] = offset

        response = session.get(API, params=params, timeout=30)
        response.raise_for_status()
        result = response.json()

        data = result.get("data")
        extra = result.get("extra") or {}

        if not isinstance(data, list):
            raise RuntimeError("Неожиданный ответ Boosty API")

        if not data:
            break

        posts.extend(
            post for post in data
            if isinstance(post, dict)
            and (post.get("id") or post.get("postId"))
        )

        if extra.get("isLast") is True:
            break

        next_offset = extra.get("offset")

        if not next_offset:
            if len(data) < LIMIT:
                break
            raise RuntimeError(
                "Boosty не вернул следующий offset. "
                "История не считается загруженной."
            )

        if next_offset in used_offsets:
            raise RuntimeError("Boosty повторил offset. Остановка.")

        used_offsets.add(next_offset)
        offset = next_offset

    if not posts:
        raise RuntimeError(
            "Boosty не вернул публикации. База не изменена."
        )

    return posts


def send_post(post):
    post_id = str(post.get("id") or post.get("postId"))
    title = html.escape(post.get("title") or "Новая публикация")

    url = f"https://boosty.to/{BLOG}/posts/{post_id}"
    supplied_url = post.get("url")

    if supplied_url:
        parsed = urlparse(supplied_url)
        if parsed.scheme == "https" and parsed.netloc == "boosty.to":
            url = supplied_url

    message = (
        "🆕 <b>Новая публикация на Boosty</b>\n\n"
        f"<b>{title}</b>\n\n"
        f'<a href="{html.escape(url, quote=True)}">'
        "Открыть публикацию</a>"
    )

    response = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        json={
            "chat_id": CHAT_ID,
            "text": message,
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        },
        timeout=30,
    )
    response.raise_for_status()

    result = response.json()
    if not result.get("ok"):
        raise RuntimeError("Telegram не подтвердил отправку")


def main():
    posts = get_all_posts()

    if DB.exists():
        old_data = json.loads(DB.read_text(encoding="utf-8"))
    else:
        old_data = None

    # Первый запуск новой версии:
    # собираем всю историю, ничего не публикуем.
    if not isinstance(old_data, dict) or not old_data.get("initialized"):
        seen = set()

        if isinstance(old_data, list):
            seen.update(str(item) for item in old_data)

        for post in posts:
            post_id = post.get("id") or post.get("postId")
            seen.add(str(post_id))

        save_state(seen, True)
        print(
            f"Первичная загрузка завершена. "
            f"Сохранено ID: {len(seen)}. "
            "Публикации в Telegram не отправлялись."
        )
        return

    seen = set(old_data.get("seen", []))

    new_posts = [
        post for post in posts
        if str(post.get("id") or post.get("postId")) not in seen
    ]

    # Сначала старые из найденных новых, затем самые свежие.
    for post in reversed(new_posts):
        post_id = str(post.get("id") or post.get("postId"))

        send_post(post)

        seen.add(post_id)
        save_state(seen, True)

        print("Опубликовано:", post.get("title", "Без названия"))

    print("Проверка завершена. Новых публикаций:", len(new_posts))


if __name__ == "__main__":
    main()
        
