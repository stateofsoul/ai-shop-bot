import sqlite3
import pytest
from . import bot


@pytest.fixture
def send(monkeypatch):
    db = sqlite3.connect(":memory:")
    bot.init(db)
    monkeypatch.setattr(bot,"offer",lambda:"p84")
    def run(cmd,uid=7):
        run.event += 1
        _,text,rows = bot.handle(db,uid,cmd,99,run.event)[0]
        assert len(text.encode("utf-16-le")) <= 8192
        for row in rows:
            for label,action in row:
                assert label and (action.startswith("https://") or 0<len(action.encode())<=64)
        return text,rows
    run.event = 0
    yield run
    db.close()


@pytest.mark.parametrize("sku",bot.DATA)
def test_product_card(send,sku):
    d = bot.DATA[sku]
    text,rows = send("item "+sku)
    assert bot.CAT[sku][0] in text and d["price"]>0
    assert bot.BOOK+"#page="+str(d["p"]) in str(rows)
    assert 40<=d["p"]<=51
    assert "Убрать" in str(send("save "+sku))
    assert bot.CAT[sku][0] in send("fav")[0]
    assert "Здесь появятся" in send("fav",8)[0]


@pytest.mark.parametrize("sku",bot.DATA)
def test_order(send,sku):
    text,rows = send("+ "+sku)
    if sku in ("p124","p145","p84"):
        assert "Отправить заявку" not in str(rows)
        assert "пока нет" in send("/cart")[0]
        return
    assert bot.CAT[sku][0] in text
    assert bot.rub(bot.DATA[sku]["price"]) in text
    receipt = send("buy 1")[0]
    assert "сохранена" in receipt and bot.CAT[sku][0] in receipt
    assert "пуста" in send("buy 1")[0]


@pytest.mark.parametrize("cmd",["group "+g for g in bot.GROUPS]+["/new","/soon","до 2500"])
def test_pages(send,cmd):
    title,rows=send(cmd)
    found=[]
    for page in range(int(title.split(" из ")[1].split()[0])):
        buttons=dict(pair for row in rows for pair in row)
        for action in buttons.values():
            if action.startswith("item "):
                sku=action.split()[1]
                found.append(sku)
                name,links=send(action)
                assert bot.CAT[sku][0] in name
                back=dict(pair for row in links for pair in row)["‹ К подборке"]
                assert send(back)==(title,rows)
                assert "устарела" in send(back,8)[0]
        if "Дальше ›" in buttons:
            title,rows=send(buttons["Дальше ›"])
    assert len(set(found))==len(found)
    if cmd=="/new":
        assert len(found)==14 and all(bot.DATA[k]["new"] for k in found[:-2])
        assert set(found[-2:])=={"p124","p145"}
    elif cmd=="/soon":
        assert set(found)=={"p124","p145"}
    elif cmd=="до 2500":
        assert set(found)=={k for k,v in bot.CAT.items() if v[1]<=2500}
    else:
        assert set(found)=={k for k,d in bot.DATA.items() if d["g"]==cmd[6:]}


@pytest.mark.parametrize("day,hour,minute,result",[(1,9,59,None),(1,10,0,"p85"),(15,23,59,"p85"),(16,0,0,"p84"),(30,23,59,"p84"),(31,0,0,None)])
def test_dates(day,hour,minute,result):
    assert bot.offer(bot.datetime(2026,12,day,hour,minute,tzinfo=bot.MSK))==result


@pytest.mark.parametrize("sku,code",[(k,c) for k,d in bot.DATA.items() for c in d["code"].split("/") if c])
def test_lookup(send,sku,code):
    assert code.isdigit() and (len(code)==8 or (sku,code)==("p106","0203322"))
    assert bot.CAT[sku][0] in send("артикул "+code)[0]


def test_cart_limit(send):
    for i in range(8):
        send("+ p"+str(i))
    assert "до 8" in send("+ p8")[0]
    assert "2 ×" in send("+ p1")[0]
    send("- p0")
    assert bot.CAT["p8"][0] in send("+ p8")[0]


@pytest.mark.parametrize("uid", [7,99])
def test_home_menu(send,uid):
    text,rows = send("/start",uid)
    assert len(rows)==3 and list(map(len,rows))==[2,2,1]
    assert rows[2][0] == ("Подобрать уход с Юлией","guide")
    assert [v for row in rows for _,v in row] == ["Каталог","/new","fav","/cart","guide"]
    assert not any(word in str(rows).lower() for word in ("подарок","скоро","сертификат"))


@pytest.mark.parametrize("active",[None,"p84","p85"])
def test_certificate(send,monkeypatch,active):
    monkeypatch.setattr(bot,"offer",lambda:active)
    _,rows=send("Каталог")
    command=dict(pair for row in rows for pair in row)["Подарочный сертификат"]
    text,links=send(command)
    assert "₽" not in text and "Юлии" in text
    assert links[0][0][1]=="https://t.me/Ulia_Kravets"
    assert links[1][0][1]=="Каталог"
    assert "пока нет" in send("/cart")[0]


@pytest.mark.parametrize("source",["/start","до 2500","абракадабра"])
def test_pick_confirmation(source):
    from urllib.parse import urlsplit, parse_qs
    db=sqlite3.connect(":memory:")
    bot.init(db)
    calls=[]
    def tap(event,command):
        response = bot.handle(db,7,command,99,event)
        bot.deliver(db,lambda name,**kw:calls.append(kw))
        assert len(calls)==event and calls[-1]["chat_id"]==7
        return response[0][1], {b["text"]:b for row in calls[-1]["reply_markup"]["inline_keyboard"] for b in row}
    _,buttons=tap(1,source)
    pick=buttons["Подобрать уход с Юлией"]
    assert "url" not in pick
    text,links=tap(2,pick["callback_data"])
    expected="Здравствуйте, хочу подобрать уход для кожи."
    assert expected in text and "Юлией" in text
    link=links["Перейти в чат ↗"]
    assert "callback_data" not in link
    url=urlsplit(link["url"])
    assert (url.scheme,url.netloc,url.path)==("https","t.me","/Ulia_Kravets")
    assert parse_qs(url.query,keep_blank_values=True)=={"text":[expected]}
    _,home=tap(3,links["Остаться в боте"]["callback_data"])
    assert home["Подобрать уход с Юлией"]==pick
    assert not db.execute("SELECT * FROM orders").fetchall()
    db.close()
