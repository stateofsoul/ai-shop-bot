"""Regression cases for buyer messages and seller permissions."""

import sqlite3
import pytest
from .bot import handle, init, process, deliver


@pytest.fixture
def db():
    conn = sqlite3.connect(":memory:")
    init(conn)
    yield conn
    conn.close()


@pytest.mark.parametrize(
    "question,fragment",
    [
        ("Привет!", "mary bot"),
        ("каталог", "Каталог Mary Kay"),
        ("крем для рук", "Satin Hands"),
        ("что есть до 2000 рублей?", "310 ₽"),
        ("как заказать?", "Отправить заявку"),
        ("сколько доставка?", "стоимость доставки"),
        ("корзина", "пока нет"),
        ("Белара", "Belara"),
        ("скидки", "акци"),
        ("Я случайно заказал", "Отменить заявку"),
        ("до 2 тысяч", "310 ₽"),
        ("Сухая кожа", "Маска"),
        ("  ДОбРый    День! ", "Здравствуйте"),
        ("/start sale", "mary bot"),
        ("можно оплатить?", "только заявки"),
        ("есть духи?", "Belara"),
        ("средство для снятия макияжа с глаз", "без масел"),
        ("нужна маска до 2 500 ₽", "Маска"),
        ("есть помада?", "Сияющая"),
        ("Сколько стоит крем?", "1 300 ₽"),
        ("где мой заказ?", "Нет заявок"),
        ("дешевле 1300", "970 ₽"),
        ("до 1 300", "310 ₽"),
        ("Маска до 1000", "ничего не нашлось"),
        ("Что при аллергии?", "врачом"),
        ("🦉", "ничего не нашлось"),
        ("до " + "9" * 300, "Укажите бюджет"),
        ("как связаться с консультантом", "Написать продавцу"),
        ("спасибо!", "Пожалуйста"),
        ("0000 0000 0000 0000", "номер карты"),
        ("цены", "ориентира"),
        ("/id", "Telegram ID"),
        ("Белара до 5 тыс", "ничего не нашлось"),
    ],
)
def test_message(db, question, fragment):
    response = handle(db, 17, question, 99, 1)
    assert len(response) == 1 and response[0][0] == 17
    assert fragment.casefold() in str(response[0]).casefold()
    assert db.execute("select count(*) from orders").fetchone() == (0,)
    assert db.execute("select count(*) from cart").fetchone() == (0,)


def test_budget_buttons(db):
    keys = handle(db, 7, "до 2500 рублей", 99, 1)[0][2]
    from .bot import CAT
    expected = {k for k,v in CAT.items() if v[1]<=2500}
    assert set(db.execute("select ids from views").fetchone()[0].split()) == expected
    assert len([v for row in keys for t,v in row if v.startswith("item ")])==6


def test_attachments(db):
    process(
        db,
        {
            "update_id": 5,
            "message": {"chat": {"type": "private", "id": 7}, "photo": [{}]},
        },
        99,
    )
    assert "текст" in db.execute("select body from outbox").fetchone()[0]


def test_wrong_actor(db):
    process(
        db,
        {
            "update_id": 6,
            "callback_query": {
                "id": "1",
                "data": "+ 1",
                "from": {"id": 9},
                "message": {"chat": {"type": "private", "id": 7}, "message_id": 8},
            },
        },
        99,
        lambda *a, **kw: True,
    )
    assert not db.execute("select * from cart").fetchall()


def test_customer_rights(db):
    handle(db, 7, "+ 1", 99, 1)
    handle(db, 7, "buy 1", 99, 2)
    assert "не найдена" in handle(db, 99, "cancel 1", 99, 3)[0][1]
    assert "не найдена" in handle(db, 99, "/ask 1 привет", 99, 4)[0][1]
    assert db.execute("select status from orders").fetchone()[0] == "Новая"


def test_no_card_forwarding(db):
    handle(db, 7, "+ 1", 99, 1)
    handle(db, 7, "buy 1", 99, 2)
    out = handle(db, 7, "/ask 1 0000 0000 0000 0000", 99, 3)
    assert len(out) == 1 and "не передано" in out[0][1]
    assert not db.execute("select 1 from outbox where body like '%0000%'").fetchall()


def test_text_and_status(db):
    handle(db, 7, "+ 1", 99, 1)
    handle(db, 7, "buy 1", 99, 2)
    handle(db, 99, "/reject 1", 99, 3)
    body = handle(db, 99, "order 1", 99, 4)[0]
    assert "Отклонена" in body[1] and "/accept" not in str(body[2])
    assert len(handle(db, 7, "/ask 1 " + "я" * 1501, 99, 5)) == 1


def test_double_click(db):
    handle(db, 7, "+ 1", 99, 1)
    handle(db, 7, "buy 1", 99, 2)
    handle(db, 7, "buy 1", 99, 3)
    assert db.execute("select count(*) from orders").fetchone() == (1,)


def test_network_retry_limit(db):
    handle(db, 7, "Привет", 99, 1)

    def timeout(*args, **kwargs):
        raise TimeoutError()

    for _ in range(10):
        db.execute("update outbox set due=0")
        deliver(db, timeout)
    assert db.execute("select tries from outbox").fetchone() == (8,)


def test_limit_message(db):
    for i in range(21):
        text = handle(db, 7, "+ 2", 99, i)[0][1]
    assert "до 20" in text and "103 000 ₽" in text


def test_pair():
    from .launch import pair

    sent = []

    def call(method, **kw):
        if method == "sendMessage":
            sent.append(kw["chat_id"])
            return True
        return [
            dict(
                update_id=i,
                message={
                    "chat": {"type": kind, "id": who},
                    "from": {"id": actor},
                    "text": text,
                },
            )
            for i, (kind, who, actor, text) in enumerate(
                [
                    ("group", 7, 7, "/pair secret"),
                    ("private", 8, 8, "/pair wrong"),
                    ("private", 9, 44, "/pair secret"),
                    ("private", 42, 42, "/pair secret"),
                ]
            )
        ]

    assert pair(call, "secret") == 42 and sent == [42]


def test_pair_expired():
    from .launch import pair

    ticks = iter([0, 181])
    with pytest.raises(TimeoutError):
        pair(
            lambda *a, **kw: pytest.fail("poll when expired"),
            "secret",
            lambda: next(ticks),
        )
