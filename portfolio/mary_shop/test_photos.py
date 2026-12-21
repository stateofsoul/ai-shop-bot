import sqlite3
from urllib.error import HTTPError
import io
import pytest
from .bot import handle, deliver, init, CAT
from .photos import encode, asset


@pytest.fixture
def db():
    conn = sqlite3.connect(":memory:")
    init(conn)
    yield conn
    conn.close()


@pytest.mark.parametrize("sku", list("123456"))
def test_product(db, sku):
    log = []
    def call(method, **params):
        log.append((method, params))
        return {"photo":[{"file_id":"stored"}]}
    handle(db,7,"item "+sku,99,1)
    deliver(db,call)
    method,kw = log[0]
    assert method=="sendPhoto" and kw["_jpg"].startswith(b"\xff\xd8")
    assert kw["_jpg"] == asset(sku)[0] and CAT[sku][0] in kw["caption"]
    assert any(b.get("url","").startswith("https://marykay.ru/product/") for row in kw["reply_markup"]["inline_keyboard"] for b in row)
    handle(db,7,"save "+sku,99,2,23,True)
    deliver(db,call)
    method,kw = log[1]
    assert method=="editMessageMedia" and kw["message_id"]==23
    assert kw["media"]["media"]=="stored" and "_jpg" not in kw
    assert "Убрать" in str(kw)


def test_failed_photo(db):
    methods=[]
    def call(method, **kw):
        methods.append(method)
        if method=="sendPhoto":
            raise HTTPError("test",400,"bad",{},io.BytesIO(b"bad photo"))
        assert "Satin Hands" in kw["text"] and "В корзину" in str(kw["reply_markup"])
    handle(db,7,"крем для рук",99,1)
    deliver(db,call)
    assert methods==["sendPhoto","sendMessage"]


def test_old_db(db):
    db.execute("ALTER TABLE outbox DROP COLUMN picture")
    db.execute("INSERT INTO outbox(dest,body,keys) VALUES (7,'ok','[]')")
    init(db)
    init(db)
    assert db.execute("select body,picture from outbox").fetchone()==("ok",None)


def test_nav(db):
    start=handle(db,7,"/start",99,1)[0]
    assert "/queue" not in str(start)
    assert "Уход за лицом" in str(handle(db,7,"Каталог",99,2))
    assert handle(db,7,"item 6",99,3)[0][2][1][1][1]=="item 1"
    assert handle(db,7,"item 1",99,4)[0][2][1][0][1]=="item 6"
    assert "item p105" in str(handle(db,7,"подарок до 2500",99,5))
    assert "item 2 " not in str(handle(db,7,"подарок до 2500",99,6))


def test_cache_refresh(db):
    db.execute("INSERT INTO photo_cache VALUES(?,?)",(asset("home")[1],"expired"))
    def call(method,**kw):
        if kw.get("photo")=="expired":
            raise HTTPError("test",400,"bad",{},io.BytesIO(b"bad id"))
        assert kw["_jpg"]
        return {"photo":[{"file_id":"current"}]}
    handle(db,7,"/start",99,1)
    deliver(db,call)
    assert db.execute("select fid from photo_cache").fetchone()==("current",)


def test_container_assets():
    from pathlib import Path
    root = Path(__file__).parent
    rules = (root / ".dockerignore").read_text().splitlines()
    for path in ["bot.py","cloud.py","photos.py","dialogue.py","catalog.json","collection.json","shopflow.py","images/*.zip","images/","images/*.jpg"]:
        assert "!"+path in rules
        assert list(root.glob(path))


def test_budget_navigation(db):
    result=handle(db,7,"picks 143",99,1)[0]
    cmd=result[2][0][0][1]
    for event,k in enumerate("1431",2):
        card=handle(db,7,cmd,99,event)[0]
        assert CAT[k][0] in card[1]
        cmd=card[2][1][1][1]
    assert "item 2 " not in str(handle(db,7,"picks 143",99,9))


def test_guide(db):
    assert "guide" in str(handle(db,7,"/start",99,1))
    assert "Перейти в чат" in str(handle(db,7,"guide",99,2))
    assert "Matrix+" in str(handle(db,7,"compare",99,3))
    assert "Тушь" in str(handle(db,7,"хочу купить тушь",99,4))
    assert "110 мл" in str(handle(db,7,"смыть водостойкую тушь",99,5))
    assert "50 мл" in str(handle(db,7,"Белара",99,6))
    assert "Ваша подборка" in str(handle(db,7,"помада",99,7))


def test_navigation_count(db):
    handle(db,7,"+ 2",99,1)
    assert "Корзина · 1" in str(handle(db,7,"/start",99,2))
    assert "Корзина · 1" not in str(handle(db,8,"/start",99,3))
    assert "Корзина · 1" not in str(handle(db,7,"- 2",99,4))


def test_highlight(db):
    calls=[]
    handle(db,7,"item 1",99,1)
    handle(db,7,"+ 1",99,2)
    deliver(db, lambda method,**kw:calls.append(kw["reply_markup"]["inline_keyboard"]))
    assert calls[0][0][0]["style"]=="primary"
    assert calls[1][1][0]["style"]=="success"
    assert all(len(val.get("callback_data","").encode())<=64 for keys in calls for row in keys for val in row)


from .bot import DATA


@pytest.mark.parametrize("sku", list(DATA))
def test_official_photo(db, sku):
    from .photos import PRODUCTS
    assert PRODUCTS[sku].name == f"catalog{DATA[sku]['p']}.zip"
    jpg, _ = asset(sku)
    assert jpg.startswith(b"\xff\xd8") and jpg.endswith(b"\xff\xd9")
    log = []
    handle(db,7,"item "+sku,99,1)
    deliver(db,lambda method, **kw: log.append((method,kw)))
    assert log[0][0]=="sendPhoto" and log[0][1]["_jpg"]==jpg
    caption=log[0][1]["caption"]
    assert DATA[sku]["note"] in caption and "артикул" not in caption.lower()
    assert not any(c in caption for c in DATA[sku]["code"].split("/"))
