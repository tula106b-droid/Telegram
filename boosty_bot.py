
import os
import json
import html
import requests
from pathlib import Path

BLOG = "satantango"
API = f"https://api.boosty.to/v1/blog/{BLOG}/post/"
DB = Path("boosty_seen.json")
TOKEN = os.environ["BOOSTY_BOT_TOKEN"]
CHAT_ID = "@satantang"


def get_posts():
    response = requests.get(
        API,
        params={
            "limit": 50,
            "comments_limit": 0,
            "reply_limit": 0,
            "is_only_allowed": "false",
        },
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=30,
    )
    response.raise_for_status()
    data = response.json().get("data")

    if not isinstance(data, list):
        raise RuntimeError("Неожиданный ответ Boosty API")

    posts = []
    for post in data:
        if not isinstance(post, dict):
            continue
        post_id = post.get("id") or post.get("postId")
        if not post_id:
            continue
        posts.append(post)

    if not posts:
        raise RuntimeError("Boosty не вернул публикации. Базу не изменяем.")

    return posts


def send_post(post):
    post_id = str(post.get("id") or post.get("postId"))
    title = html.escape(post.get("title") or "Новая публикация")
    url = post.get("url") or f"https://boosty.to/{BLOG}/posts/{post_id}"

    message = (
        f"🆕 <b>Новая публикация на Boosty</b>\n\n"
        f"<b>{title}</b>\n\n"
        f'<a href="{html.escape(url, quote=True)}">'
        f"Открыть публикацию</a>"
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

    if not response.json().get("ok"):
        raise RuntimeError("Telegram не подтвердил отправку")


def main():
    posts = get_posts()
    current_ids = {
        str(p.get("id") or p.get("postId")) for p in posts
    }

    if not DB.exists():
        DB.write_text(
            json.dumps(sorted(current_ids), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"Первый запуск: сохранено {len(current_ids)} старых постов.")
        return

    seen = set(json.loads(DB.read_text(encoding="utf-8")))
    new_posts = [
        p for p in posts
        if str(p.get("id") or p.get("postId")) not in seen
    ]

    for post in reversed(new_posts):
        send_post(post)
        seen.add(str(post.get("id") or post.get("postId")))
        DB.write_text(
            json.dumps(sorted(seen), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print("Опубликован:", post.get("title", "Без названия"))

    print("Проверка завершена. Новых постов:", len(new_posts))


if __name__ == "__main__":
    main()
  
