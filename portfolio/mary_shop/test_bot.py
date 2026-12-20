import sqlite3
import pytest
from .bot import init, handle


@pytest.fixture
def send():
    db = sqlite3.connect(":memory:")
    init(db)
    events = iter(range(1000))
    return lambda msg, user=7, event=None: handle(
        db, user, msg, 99, next(events) if event is None else event
    )


def test_checkout(send):
    send("+ 1")
    send("+ 2")
    assert "6 450 ₽" in send("Корзина")[0][1]
    result = send("buy 2")
    assert result[1][0] == 99
    assert "пуста" in send("Отправить заявку")[0][1]
    assert "№1" in str(send("/queue", 99))
    assert send("/reply 1 тест", 99)[1][0] == 7
    assert send("/accept 1", 99)[1][0] == 7
    assert "Подтверждена" in str(send("Мои заявки"))
    assert "Уже" in send("/reject 1", 99)[0][1]


def test_isolation(send):
    send("+ 1")
    assert "пока нет" in send("Корзина", 8)[0][1]
    send("buy 0")
    send("/accept 1", 8)
    assert "Новая" in str(send("Мои заявки"))
    assert "Нет" in send("Мои заявки", 8)[0][1]


def test_repeat(send):
    send("+ 1", event=888)
    assert not send("+ 1", event=888)
    assert "1 300 ₽" in send("Корзина")[0][1]


def test_remove(send):
    send("+ 1")
    assert "пока нет" in send("- 1")[0][1]
    send("+ 2")
    send("Очистить")
    send("clear 3")
    assert "пока нет" in send("Корзина")[0][1]


from .bot import process, deliver, CAT


def test_stale_checkout(send):
    send("+ 1")
    send("+ 2")
    assert "Сверьте" in send("buy 0")[0][1]
    assert "Нет заявок" in send("/queue", 99)[0][1]


def test_fav(send):
    send("save 2")
    assert "Belara" in str(send("fav"))
    assert "Belara" not in str(send("fav", 8))
    send("unsave 2")
    assert "Belara" not in str(send("fav"))


def test_access(send):
    send("+ 1")
    send("buy 0")
    for cmd in ("order 1", "cancel 1", "/ask 1 привет", "/reply 1 привет", "/reject 1"):
        assert "не найдена" in send(cmd, 8)[0][1]
    assert send("/ask 1 тест")[1][0] == 99
    assert "Отменена" in send("cancel 1")[0][1]
    assert "Уже" in send("/accept 1", 99)[0][1]


def test_restart_retry(tmp_path):
    path = tmp_path / "test.db"
    db = sqlite3.connect(path)
    init(db)
    handle(db, 7, "+ 1", 99, 1)
    handle(db, 7, "buy 1", 99, 2)

    def fail(method, **args):
        if args["chat_id"] == 99:
            raise TimeoutError()

    deliver(db, fail)
    db.close()
    db = sqlite3.connect(path)
    init(db)
    assert not handle(db, 7, "buy 1", 99, 2)
    assert db.execute("select count(*) from orders").fetchone() == (1,)
    assert db.execute("select dest,tries from outbox").fetchall() == [(99, 1)]
    db.execute("update outbox set due=0")
    sent = []
    deliver(db, lambda name, **args: sent.append(args))
    assert len(sent) == 1 and sent[0]["chat_id"] == 99
    assert not db.execute("select * from outbox").fetchall()
    db.close()


def test_inline():
    db = sqlite3.connect(":memory:")
    init(db)
    log = []

    def call(name, **args):
        log.append((name, args))

    def tap(n, cmd):
        process(
            db,
            {
                "update_id": n,
                "callback_query": {
                    "from": {"id": 7},
                    "id": str(n),
                    "data": cmd,
                    "message": {"chat": {"type": "private", "id": 7}, "message_id": 8},
                },
            },
            99,
            call,
        )
        deliver(db, call)

    tap(1, "Каталог")
    assert [x[0] for x in log] == ["answerCallbackQuery", "editMessageText"]
    for i, k in enumerate("123456"):
        tap(i + 2, "item " + k)
    tap(9, "+ 1")
    tap(10, "buy 9")
    assert log[-1][1]["chat_id"] == 99
    for name, args in log:
        if "reply_markup" in args:
            for row in args["reply_markup"]["inline_keyboard"]:
                for b in row:
                    assert len(b.get("callback_data", "").encode()) <= 64


def test_private():
    db = sqlite3.connect(":memory:")
    init(db)
    process(
        db,
        {
            "update_id": 5,
            "message": {"chat": {"type": "group", "id": 8}, "text": "+ 1"},
        },
        99,
    )
    assert not db.execute("select * from cart").fetchall()


def test_main_loop(monkeypatch, tmp_path):
    from . import bot
    import io, json

    monkeypatch.setenv("BOT_TOKEN", "fake-test-only")
    monkeypatch.setenv("ADMIN_ID", "99")
    monkeypatch.setenv("SHOP_DB", str(tmp_path / "loop.db"))
    monkeypatch.setattr(bot.sys, "argv", ["bot.py"])
    calls = []

    def transport(req, timeout):
        name = req.full_url.split("/")[-1]
        if name == "sendPhoto":
            assert b"image/jpeg" in req.data and b"attach://upload" in req.data
            assert b'name="chat_id"\r\n\r\n7\r\n' in req.data
            return io.BytesIO(b'{"ok":true,"result":{"photo":[{"file_id":"demo"}]}}')
        params = json.loads(req.data)
        calls.append((name, params))
        result = True
        if name == "getMe":
            result = {"username": "offline"}
        if name == "getWebhookInfo":
            result = {"url": ""}
        if name == "getUpdates":
            if params["offset"]:
                assert params["offset"] == 4
                raise KeyboardInterrupt
            result = [
                {
                    "update_id": i,
                    "message": {"chat": {"id": 7, "type": "private"}, "text": cmd},
                }
                for i, cmd in enumerate(["/start", "+ 2", "buy 2"], 1)
            ]
        return io.BytesIO(json.dumps({"ok": True, "result": result}).encode())

    monkeypatch.setattr(bot, "urlopen", transport)
    monkeypatch.setattr(bot.time, "sleep", lambda delay: pytest.fail("polling error"))
    with pytest.raises(KeyboardInterrupt):
        bot.main()
    methods = dict(calls)
    assert [entry["command"] for entry in methods["setMyCommands"]["commands"]] == ["start","new","deals","shop","cart","orders","help","id"]
    assert len(methods["setMyShortDescription"]["short_description"])<=120
    assert len(methods["setMyDescription"]["description"])<=512
    assert [p["chat_id"] for name, p in calls if name == "sendMessage"] == [7, 7, 99]


def test_changed_price(send, monkeypatch):
    send("+ 1")
    monkeypatch.setitem(CAT, "1", ["Крем", 1200])
    assert "Сверьте" in send("buy 0")[0][1]
    assert "Нет заявок" in send("/queue", 99)[0][1]


def test_old_clear(send):
    send("+ 1")
    button = send("clear?")[0][2][0][0][1]
    send("+ 2")
    send(button)
    assert "6 450 ₽" in send("Корзина")[0][1]


def test_more_orders(send):
    for n in range(13):
        send("+ 1")
        send(f"buy {2*n}")
    assert "№1 " in str(send("/orders 1"))
    assert "№13 " in str(send("/queue 1", 99))
    assert "№13 " not in str(send("/queue 1", 8))


def test_stale_delivery():
    db = sqlite3.connect(":memory:")
    init(db)
    handle(db, 7, "Каталог", 99, 1, 25)
    handle(db, 7, "fav", 99, 2, 25)
    assert db.execute("select count(*) from outbox where mid=25").fetchone()[0] == 1


@pytest.mark.parametrize("code", [400, 403, 429])
def test_delivery_error(code):
    from urllib.error import HTTPError
    import io, time

    db = sqlite3.connect(":memory:")
    init(db)
    handle(db, 7, "Каталог", 99, 1)

    def fail(name, **kwargs):
        raise HTTPError(
            "test", code, "test", {}, io.BytesIO(b'{"parameters":{"retry_after":33}}')
        )

    now = time.time()
    deliver(db, fail)
    tries, due = db.execute("select tries,due from outbox").fetchone()
    if code == 429:
        assert tries == 1 and due >= now + 33
    else:
        assert tries == 8


def test_original_six_receipt(send):
    for k in "123456":
        assert CAT[k][0] in send("item " + k)[0][1]
        send("+ " + k)
    assert "22 250 ₽" in send("/cart")[0][1]


def test_limit(send):
    for n in range(21):
        send("+ 1")
    assert "26 000 ₽" in send("/cart")[0][1]
