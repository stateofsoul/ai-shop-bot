"""One-time pairing on the same computer without pasting tokens into files."""

import getpass, os, secrets, time
from pathlib import Path

if __package__:
    from . import bot
else:
    import bot


def pair(call, code, now=time.monotonic):
    end = now() + 180
    offset = 0
    while now() < end:
        for event in call(
            "getUpdates", offset=offset, timeout=10, allowed_updates=["message"]
        ):
            offset = event["update_id"] + 1
            msg = event.get("message", {})
            chat = msg.get("chat", {})
            if (
                chat.get("type") == "private"
                and chat.get("id") == msg.get("from", {}).get("id")
                and chat.get("id", 0) > 0
                and msg.get("text", "").strip() == "/pair " + code
                and now() < end
            ):
                call(
                    "sendMessage",
                    chat_id=chat["id"],
                    text="Чат продавца подключён. Нажмите /start, чтобы открыть меню.",
                )
                return chat["id"]
    raise TimeoutError()


def run():
    base = Path(__file__).resolve().parent
    os.environ.setdefault("SHOP_DB", str(base / "orders.db"))
    token = getpass.getpass(
        "Вставьте токен от BotFather и нажмите Enter. Ввод скрыт. "
    ).strip()
    if not token:
        raise ValueError()
    os.environ["BOT_TOKEN"] = token
    me = bot.api("getMe")
    if bot.api("getWebhookInfo").get("url"):
        raise SystemExit(
            "У бота активен webhook. Используйте отдельного бота без webhook."
        )
    print("Ссылка на бота: https://t.me/" + me["username"] + "?start=shop")
    file = base / (".seller-" + str(me["id"]))
    if file.exists():
        admin = int(file.read_text().strip())
    else:
        code = secrets.token_hex(8)
        print(
            "Со своего аккаунта отправьте боту эту команду в личном чате в течение трёх минут. Никому её не показывайте."
        )
        print("/pair " + code, flush=True)
        admin = pair(bot.api, code)
        file.write_text(str(admin))
    os.environ["ADMIN_ID"] = str(admin)
    print(
        "Пока окно открыто, бот работает на этом компьютере. Для остановки нажмите Ctrl+C."
    )
    bot.main()


if __name__ == "__main__":
    try:
        run()
    except KeyboardInterrupt:
        print("Бот остановлен.")
    except TimeoutError:
        print("Время ожидания истекло. Проверьте соединение и запустите ещё раз.")
    except Exception as exc:
        print(
            "Не удалось запустить бота. Проверьте токен, интернет и другие запущенные копии.",
            type(exc).__name__,
        )
