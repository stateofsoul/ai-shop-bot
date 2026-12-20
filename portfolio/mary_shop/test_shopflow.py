import sqlite3
import itertools
import pytest
from . import bot,shopflow


@pytest.fixture
def tap(monkeypatch):
    db=sqlite3.connect(":memory:")
    bot.init(db)
    events=itertools.count(1)
    monkeypatch.setattr(bot,"offer",lambda:"p84")
    def run(cmd,uid=7):
        dest,body,keys=bot.handle(db,uid,cmd,99,next(events))[0]
        assert dest==uid
        assert all(v.startswith("https://") or len(v.encode())<=64 for row in keys for t,v in row)
        return body,dict(pair for row in keys for pair in row)
    run.db=db
    yield run
    db.close()


@pytest.mark.parametrize("cmd",["/start shop","/start","start","Начать","старт","запустить","/menu","привет","главная"])
def test_welcome(tap,cmd):
    body,menu=tap(cmd)
    assert "Юлии" in body and len(menu)==5
    assert "Акции" not in menu and menu["Подобрать уход с Юлией"]=="guide"
    catalog=tap(menu["Каталог"])[1]
    assert catalog["Подарочный сертификат"]=="/certificate"
    assert catalog["По типу кожи"]=="skin"
    assert "Недавно смотрели" not in catalog


@pytest.mark.parametrize("k",bot.DATA)
def test_product_journey(tap,k):
    d=bot.DATA[k]
    assert k in bot.INFO or shopflow.guidance(k,d)
    _,buttons=tap("item "+k)
    assert bot.CAT[k][0] in tap(tap("Каталог")[1]["Недавно смотрели"])[0]
    assert "Недавно смотрели" not in tap("Каталог",9)[1]
    if "С чем сочетать" in buttons:
        pairs=tap(buttons["С чем сочетать"])[1]
        ids=[cmd.split()[1] for label,cmd in pairs.items() if cmd.startswith("item ") and label!="‹ К товару"]
        assert 1<=len(ids)<=2
        for other in ids:
            assert other not in {k,"p84","p145","p124"}
            assert bot.CAT[other][0] in tap("item "+other)[0]


def test_catalog_paths(tap):
    catalog=tap("Каталог")[1]
    groups=list(catalog.values())+list(tap(catalog["Уход за лицом"])[1].values())+list(tap(catalog["Макияж"])[1].values())
    assert {v[6:] for v in groups if v.startswith("group ")}==set(bot.GROUPS)


@pytest.mark.parametrize("label",shopflow.SKINS)
@pytest.mark.parametrize("limit",shopflow.BUDGET)
def test_filters(tap,label,limit):
    skin=tap("skin")[1][label]
    menu=tap(skin)[1]
    prices=tap(menu["Выбрать цену"])[1]
    body,rows=tap(prices["До "+bot.rub(limit)])
    expected={k for k in shopflow.SKINS[label].split() if bot.CAT[k][1]<=limit}
    if not expected:
        assert "Изменить сумму" in rows
    elif len(expected)==1:
        assert bot.CAT[next(iter(expected))][0] in body
    else:
        hits=set()
        for i in range((len(expected)+bot.PAGE-1)//bot.PAGE):
            if i:
                rows=tap(rows["Дальше ›"])[1]
            hits.update(cmd.split()[1] for cmd in rows.values() if cmd.startswith("item "))
        assert hits==expected


@pytest.mark.parametrize("legacy",[True,False])
def test_repeat(tap,legacy,monkeypatch):
    tap("+ 1")
    tap("+ 1")
    tap("+ p20")
    menu=tap("/cart")[1]
    tap(next(v for v in menu.values() if v.startswith("buy ")))
    if legacy:
        tap.db.execute("DELETE FROM order_lines")
    else:
        assert tap.db.execute("SELECT COUNT(*) FROM order_lines").fetchone()==(2,)
    repeat=tap("order 1")[1]["Повторить заказ"]
    assert "не найдена" in tap(repeat,8)[0]
    monkeypatch.setitem(bot.CAT,"1",[bot.CAT["1"][0],1200])
    body,_=tap(repeat)
    assert "2 × 1 200 ₽" in body
    assert "уже есть" in tap(repeat)[0]
    assert dict(tap.db.execute("SELECT sku,qty FROM cart"))=={"1":2,"p20":1}
    assert tap.db.execute("SELECT COUNT(*) FROM orders").fetchone()==(1,)


def test_promo(tap,monkeypatch):
    assert "1 ₽" in str(tap("Каталог"))
    assert "1 700 ₽" in tap("item p84")[0]
    assert "+ p84" not in tap("item p84")[1].values()
    monkeypatch.setattr(bot,"offer",lambda:None)
    assert "1 ₽" not in str(tap("Каталог"))
    assert "+ p84" in tap("item p84")[1].values()


def test_recent_limit(tap):
    for k in list(bot.CAT)[:15]:
        tap("item "+k)
    assert tap.db.execute("select count(*) from recent").fetchone()==(12,)
    assert tap.db.execute("select sku from recent order by id desc limit 1").fetchone()==(list(bot.CAT)[14],)
