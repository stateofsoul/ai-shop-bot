"""Use buttons returned by the bot, with real on-disk SQLite and no network."""
import itertools
import sqlite3

import pytest

from . import bot


@pytest.fixture
def shop(tmp_path, monkeypatch):
    monkeypatch.setattr(bot, "offer", lambda: "p84")
    ids = itertools.count(100)
    path = tmp_path / "shop.db"

    def send(action, uid=7):
        # A fresh connection per action also checks persistence across restarts.
        db = sqlite3.connect(path)
        try:
            bot.init(db)
            result = bot.handle(db, uid, action, 99, next(ids))
            _, body, rows = result[0]
            assert db.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0
            send.fav = {k for k, in db.execute("SELECT sku FROM favorites WHERE uid=?", (uid,))}
            send.cart = dict(db.execute("SELECT sku,qty FROM cart WHERE uid=?", (uid,)))
            return body, {label: value for row in rows for label, value in row}
        finally:
            db.close()
    return send


def button(page, part):
    keys = [v for k, v in page[1].items() if part in k]
    assert len(keys) == 1, (page, part)
    return keys[0]


@pytest.mark.parametrize("k", bot.CAT)
def test_favorite_lifecycle(shop, k):
    card = shop("item "+k)
    save = button(card, "В избранное")
    shop(save)
    assert shop.fav == {k}
    shop(save)
    assert shop.fav == {k}
    assert "Здесь появятся" in shop("fav", 8)[0]
    saved = shop("fav")
    assert bot.CAT[k][0] in saved[0]
    remove = button(saved, "Убрать")
    shop(remove)
    assert not shop.fav
    shop(remove)
    assert not shop.fav
    assert "Здесь появятся" in shop("fav")[0]
    shop(button(shop("item "+k), "В избранное"))
    assert shop.fav == {k}


@pytest.mark.parametrize("k", bot.CAT)
def test_remove_from_list(shop, k):
    other = "2" if k=="1" else "1"
    for sku in [other, k]:
        shop(button(shop("item "+sku),"В избранное"))
    listing = shop("fav")
    card = shop(next(v for v in listing[1].values() if v.startswith("item "+k+" ")))
    back = button(card,"К подборке")
    shop(button(card, "Убрать"))
    assert shop.fav == {other}
    assert bot.CAT[other][0] in shop(back)[0]
    assert bot.CAT[other][0] in shop("fav")[0]


@pytest.mark.parametrize("k", bot.CAT)
def test_cart_lifecycle(shop, k):
    card = shop("item "+k)
    if k in {"p124","p145","p84"}:
        assert not any(v.startswith("+ ") for v in card[1].values())
        shop("+ "+k)
        assert not shop.cart
        return
    shop(button(card,"В избранное"))
    one = shop(button(card,"В корзину"))
    assert shop.cart == {k:1}
    two = shop(one[1]["+"])
    assert shop.cart == {k:2} and bot.rub(bot.CAT[k][1]*2) in two[0]
    shop(button(shop("fav"),"Убрать"))
    assert not shop.fav and shop.cart == {k:2}
    shop(two[1]["−"])
    assert shop.cart == {k:1}
    shop(button(shop("item "+k),"В избранное"))
    shop(shop("/cart")[1]["−"])
    assert not shop.cart and shop.fav == {k}
    assert "пока нет" in shop("/cart")[0]
    assert not shop("/cart",8)[1].get("−")
    shop(button(card,"В корзину"))
    confirm = shop(button(shop("/cart"),"Очистить корзину"))
    shop(confirm[1]["Назад"])
    shop(confirm[1]["Да, очистить"])
    assert shop.cart == {k:1}
    shop(button(shop("clear?"), "Да, очистить"))
    assert not shop.cart and shop.fav == {k}


@pytest.mark.parametrize("k", bot.CAT)
def test_pasted_product_name(shop, k):
    for name in {bot.CAT[k][0], bot.DATA[k]["n"]}:
        assert bot.CAT[k][0] in shop(name)[0]


def test_wrong_confirmation(shop):
    shop("+ 1")
    shop("clear 100")
    assert shop.cart == {"1":1}
    shop("clear?")
    shop("buy 102")
    assert shop.cart == {"1":1}


@pytest.mark.parametrize("query,expected",[
    ("кремы для лица", {"p20","p22","p23","p24","p25","p26","p61"}),
    ("крем для кожи вокруг глаз", {"p28","p29","p30"}),
    ("кремы для рук", {"1"}),
    ("дневные кремы", {"p22","p23"}),
    ("крема для сухой кожи", {"p23","p24"}),
    ("ночные кремы", {"p24","p25"}),
    ("крем для бритья", {"p45"}),
])
def test_cream_queries(shop,query,expected):
    text,buttons = shop(query)
    if len(expected)==1:
        assert bot.CAT[next(iter(expected))][0] in text
    else:
        hits = set()
        for _ in range(int(text.split(" из ")[1].split()[0])):
            hits.update(cmd.split()[1] for cmd in buttons.values() if cmd.startswith("item "))
            if "Дальше ›" in buttons:
                _,buttons = shop(buttons["Дальше ›"])
        assert hits == expected


def test_upgrade(tmp_path):
    db = sqlite3.connect(tmp_path/"legacy.db")
    db.executescript("""
      CREATE TABLE review(uid PRIMARY KEY,receipt,nonce);
      INSERT INTO review VALUES(7,'legacy',10);
      CREATE TABLE favorites(uid,sku,PRIMARY KEY(uid,sku));
      INSERT INTO favorites VALUES(7,'1');
      CREATE TABLE cart(uid INTEGER,sku TEXT,qty INTEGER,PRIMARY KEY(uid,sku));
      INSERT INTO cart VALUES(7,'1',2);
    """)
    bot.init(db)
    bot.init(db)
    assert "Убрать" in str(bot.handle(db,7,"heart 1",99,11))
    assert "2 ×" in str(bot.handle(db,7,"clear 10",99,12))
    assert "2 ×" in str(bot.handle(db,7,"/cart",99,13))
    db.close()
