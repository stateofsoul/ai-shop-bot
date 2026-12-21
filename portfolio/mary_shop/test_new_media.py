"""Walk live callback payloads, with a fake Telegram server and a real SQLite DB."""
import json
from pathlib import Path
import sqlite3

import pytest

from . import bot, photos

NEW=[k for k,d in bot.DATA.items() if d['new'] and not d.get('soon')]
SOON=[k for k,d in bot.DATA.items() if d.get('soon')]
ALL=NEW+SOON


def test_new_sources():
    sources=json.loads(Path(__file__).with_name('new_photos.json').read_text())
    assert set(NEW)<=sources.keys()
    assert len(set(d['url'] for d in sources.values()))==len(sources)
    for k,color in zip(('p120','p121','p122','p123'),('Dusty Rose','Icy Peach','Pink Passion','Shell'),strict=True):
        assert color in bot.DATA[k]['n']
        assert color.replace(' ','%20') in sources[k]['url']


@pytest.mark.parametrize('sku',ALL)
def test_new_navigation(sku):
    db=sqlite3.connect(':memory:')
    bot.init(db)
    events=[]
    def telegram(method,**kw):
        events.append(kw)
        return {'photo':[{'file_id':str(len(events)) if '_jpg' in kw else kw.get('media',{}).get('media','')}]}
    def send(action):
        _,caption,rows=bot.handle(db,7,action,99,len(events)+1,19,True)[0]
        events_before=len(events)
        bot.deliver(db,telegram)
        assert len(events)==events_before+1
        return caption,dict(b for row in rows for b in row)
    def show(action,k):
        caption,buttons=send(action)
        assert bot.DATA[k]['note'] in caption and 'артикул' not in caption.lower()
        event=events[-1]
        assert event['media']['caption']==caption
        jpg=photos.asset(k)[0]
        if '_jpg' in event:
            assert event['_jpg']==jpg
        else:
            assert events[int(event['media']['media'])-1]['_jpg']==jpg
        assert any(v=='+ '+k for v in buttons.values())==(k not in SOON)
        return buttons
    _,menu=send('/new')
    index=ALL.index(sku)
    for _ in range(index//bot.PAGE):
        _,menu=send(menu['Дальше ›'])
    action=next(v for v in menu.values() if v.startswith('item '+sku+' '))
    card=show(action,sku)
    saved=show(card['❤️ В избранное'],sku)
    nxt=show(saved['Следующий ›'],ALL[(index+1)%len(ALL)])
    back=show(nxt['‹ Предыдущий'],sku)
    removed=show(back['Убрать из избранного'],sku)
    assert '❤️ В избранное' in removed
    _,again=send(removed['‹ К подборке'])
    assert action in again.values()
    assert not db.execute("SELECT * FROM favorites").fetchall()
    db.close()


@pytest.mark.parametrize("sku",bot.DATA)
def test_product_photo_and_frame(sku):
    import io
    from PIL import Image,ImageChops
    data,_=photos.asset(sku)
    im=Image.open(io.BytesIO(data))
    im.load()
    assert im.format=="JPEG" and im.mode=="RGB" and len(data)<10_000_000
    assert min(im.size)>=240 and max(im.size)<=3*min(im.size)
    if sku=="p124":
        # Full editorial shot with five named shades, not an isolated product.
        assert im.width>=1100 and im.height>=1600
        return
    contrast=ImageChops.difference(im,Image.new("RGB",im.size,"white")).convert("L")
    bounds=contrast.point(lambda x:255 if x>40 else 0).getbbox()
    assert bounds
    x,y,r,b=bounds
    assert min(x,y,im.width-r,im.height-b)>=3
    assert max((r-x)/im.width,(b-y)/im.height)>.30
    if sku in ALL and (photos.IMAGES/"hi"/(sku+".jpg")).exists():
        from .prepare_new import quality
        quality(im)


@pytest.mark.parametrize("sku",bot.DATA)
def test_card_back_and_related(sku):
    db=sqlite3.connect(":memory:")
    bot.init(db)
    events=iter(range(1,100))
    def click(payload):
        dest,body,rows=bot.handle(db,7,payload,99,next(events))[0]
        assert dest==7 and body.strip() and rows and all(rows)
        assert all(t.strip() and (v.startswith("https://") or len(v.encode())<=64)
                   for row in rows for t,v in row)
        return body,dict(pair for row in rows for pair in row)
    body,menu=click("group "+bot.DATA[sku]["g"])
    for page in range(50):
        cmd=next((v for v in menu.values() if v.startswith("item "+sku+" ")),None)
        if cmd:break
        body,menu=click(menu["Дальше ›"])
    caption,card=click(cmd)
    assert bot.CAT[sku][0] in caption
    if "С чем сочетать" in card:
        _,pairs=click(card["С чем сочетать"])
        assert click(pairs["‹ К товару"])==(caption,card)
    if "‹ К подборке" in card:
        assert click(card["‹ К подборке"])==(body,menu)
    assert "Уход за лицом" in click(card["🛍️ Каталог"])[1]
    assert "❤️ Избранное" in click(card["Главная"])[1]
    db.close()


def test_same_cart_prefix():
    db=sqlite3.connect(":memory:")
    bot.init(db)
    bot.handle(db,7,"+ p75",99,1)
    _,body,rows=bot.handle(db,7,"+ p76",99,2)[0]
    assert rows[0][1][0]!=rows[1][1][0]
    for i,k in enumerate(("p75","p76"),1):
        assert str(i)+". "+bot.CAT[k][0] in body
        assert rows[i-1][1][1]=="item "+k
    db.close()
