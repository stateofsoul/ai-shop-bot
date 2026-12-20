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


@pytest.mark.parametrize("sku", list(CAT))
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
    assert kw["reply_markup"]["inline_keyboard"][2][1]["url"].startswith("https://marykay.ru/product/")
    handle(db,7,"heart "+sku,99,2,23,True)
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
    assert len(handle(db,7,"Каталог",99,2)[0][2])==7
    assert handle(db,7,"item 6",99,3)[0][2][1][1][1]=="item 1"
    assert handle(db,7,"item 1",99,4)[0][2][1][0][1]=="item 6"
    assert "item 4" in str(handle(db,7,"подарок до 2500",99,5))
    assert "item 2" not in str(handle(db,7,"подарок до 2500",99,6))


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
    for path in ["bot.py","cloud.py","photos.py","dialogue.py","catalog.json","images/","images/*.jpg"]:
        assert "!"+path in rules
        assert list(root.glob(path))
