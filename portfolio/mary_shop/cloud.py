"""Railway startup: one process, one seller, SQLite on the mounted disk."""
import hmac
import os
import re
import sqlite3
from urllib.error import HTTPError
import time
from pathlib import Path
if __package__:
    from . import bot
else:
    import bot


def bind(db, user, code, message):
    if not code.isascii() or not 12 <= len(code) <= 64 or not code.isalnum():
        return False
    if not hmac.compare_digest(message.encode(), ("/pair " + code).encode()):
        return False
    with db:
        return bool(db.execute(
            "INSERT OR IGNORE INTO owner(id,uid) VALUES(1,?)", (user,)
        ).rowcount)


def wait_for_owner(db, call, code):
    db.execute("CREATE TABLE IF NOT EXISTS owner(id INTEGER PRIMARY KEY CHECK(id=1),uid INTEGER NOT NULL)")
    row = db.execute("SELECT uid FROM owner WHERE id=1").fetchone()
    if row:
        return row[0]
    offset = 0
    print("Ожидание привязки продавца", flush=True)
    while True:
        try:
            events = call("getUpdates", offset=offset, timeout=25, allowed_updates=["message"])
            for event in events:
                offset = event["update_id"] + 1
                msg = event.get("message", {})
                chat = msg.get("chat", {})
                user = chat.get("id")
                if chat.get("type") != "private" or not user or user != msg.get("from", {}).get("id"):
                    continue
                text = msg.get("text", "").strip()
                if bind(db, user, code, text):
                    try:
                        call("deleteMessage", chat_id=user, message_id=msg["message_id"])
                    except Exception:
                        pass
                    try:
                        call("sendMessage", chat_id=user, text="Вы подключены как продавец. Нажмите /start, чтобы открыть витрину.")
                    except Exception:
                        pass
                    return user
                if text == "/id":
                    reply = f"Ваш Telegram ID — {user}."
                elif text.startswith("/pair "):
                    reply = "Привязка не выполнена. Проверьте код в настройках сервера."
                else:
                    reply = "Витрина ещё настраивается. Приём заявок пока закрыт."
                call("sendMessage", chat_id=user, text=reply)
        except Exception as exc:
            print("Ошибка на этапе привязки", type(exc).__name__, flush=True)
            time.sleep(5)


def run():
    token = os.environ.get("BOT_TOKEN", "").strip()
    if not token:
        print("Ожидание BOT_TOKEN. Добавьте переменную в Railway и примените изменения.", flush=True)
        while True:
            time.sleep(3600)
    token = token.removeprefix("BOT_TOKEN=").strip().strip("\"'").removeprefix("bot")
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        raise SystemExit("Ошибка формата BOT_TOKEN. Скопируйте токен целиком из BotFather.")
    os.environ["BOT_TOKEN"] = token
    stage = "getMe"
    try:
        info = bot.api("getMe")
        if info["username"].lower() != "mary_beauty_vlg_bot":
            raise SystemExit("Токен относится к другому боту. Запуск остановлен.")
        stage = "getWebhookInfo"
        if bot.api(stage).get("url"):
            raise SystemExit("Активен webhook. Запуск остановлен.")
    except HTTPError as exc:
        raise SystemExit(f"Ошибка Telegram {stage} HTTP {exc.code}") from None
    except Exception as exc:
        raise SystemExit("Проверка Telegram не пройдена: " + type(exc).__name__) from None
    if not os.getenv("ADMIN_ID"):
        path = Path(os.environ.get("SHOP_DB", "/data/orders.db"))
        with sqlite3.connect(path) as db:
            admin = wait_for_owner(db, bot.api, os.environ.get("SELLER_CODE", "").strip())
        db.close()
        os.environ["ADMIN_ID"] = str(admin)
    bot.main()


if __name__ == "__main__":
    run()
