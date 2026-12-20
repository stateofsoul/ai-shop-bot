"""Private Telegram storefront. Run python bot.py or python bot.py --demo."""

import json, os, sqlite3, sys, time, re

if __package__:
    from . import shopflow as flow
    from .photos import encode, present, PRODUCTS
    from .dialogue import command, answer, normalize
else:
    import shopflow as flow
    from photos import encode, present, PRODUCTS
    from dialogue import command, answer, normalize
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen, Request
from urllib.error import HTTPError

CAT = json.loads(Path(__file__).with_name("catalog.json").read_text(encoding="utf8"))
URL = "https://marykay.ru/catalog"
CONSULTANT = "https://t.me/Ulia_Kravets"
CARE_DRAFT = "Здравствуйте, хочу подобрать уход для кожи."
CARE_CHAT = CONSULTANT + "?text=" + quote(CARE_DRAFT, safe="")
PICK = ("Подобрать уход с Юлией", "guide")
CERTIFICATE = ("Подарочный сертификат", "/certificate")
SHORT = {
    "1": "Крем Satin Hands",
    "2": "Аромат Belara",
    "3": "Маска для сухой кожи",
    "4": "Демакияж глаз",
    "5": "Сыворотка TimeWise",
    "6": "Концентрат Matrix+",
}
INFO = {
    "1": (
        "Руки",
        "Если после мытья рук кожа кажется сухой, попробуйте крем с маслом ши. У него лёгкий аромат белого чая и цитруса.",
        "pitatel-nyi-krem-dlia-ruk-s-maslom-shi-satin-hands_10092699",
    ),
    "2": (
        "Парфюмерия",
        "Для тех, кто любит цветочные ароматы с тёплым шлейфом. Сначала слышны ягоды, затем лилия и акация, а в конце остаются сандал и мускус.",
        "parfiumernaia-voda-belara_10109674",
    ),
    "3": ("Лицо", "Кремовая маска для сухой кожи. Увлажняет и мягко отшелушивает за счёт мелких частиц. Без отдушек.", "maska-dlia-sukhoi-kozhi-customized-skincare_10228072"),
    "4": (
        "Демакияж",
        "Снимает даже водостойкую тушь. Встряхните флакон и нанесите несколько капель на ватный диск.",
        "obezzhirennoe-sredstvo-dlia-sniatiia-makiiazha-s-glaz-mary-kay_10035570",
    ),
    "5": (
        "Лицо",
        "Сыворотка для ухода за контуром лица. Если вас больше интересует уход при мимических морщинах, посмотрите Matrix+.",
        "syvorotka-dlia-lifting-effekta-kontura-litsa-timewise-plus-_10109827",
    ),
    "6": (
        "Лицо",
        "Если вас больше беспокоят мимические морщины, чем контур лица, присмотритесь к Matrix+. Пипеткой удобно отмерять средство.",
        "syvorotka-kontsentrat-d-sokr-morshchin-matriks-intelliderm-sol-_10160789",
    ),
}


from datetime import datetime, timezone, timedelta

BOOK = "https://r1g1z1.p20s3.linx.ru/25_S3_23758514%3Amk-main/PDF/LookBookDecember2026.pdf"
PROMO = "https://marykay.ru/novogodnii-kompliment-ot-mary-kay"
MSK = timezone(timedelta(hours=3))
DATA = json.loads(Path(__file__).with_name("collection.json").read_text(encoding="utf8"))
GROUPS = list(dict.fromkeys(d["g"] for d in DATA.values()))
PAGE = 6
FAV = "❤️ Избранное"
NAMES = {}
for sku, entry in DATA.items():
    CAT[sku] = [CAT[sku][0] if sku in CAT else entry["n"], entry["price"]]
    SHORT.setdefault(sku, entry["short"])
    for name in {CAT[sku][0],entry["n"]}:
        NAMES[normalize(name)] = sku


def offer(now=None):
    local = (now or datetime.now(MSK)).astimezone(MSK)
    if datetime(2026,12,1,10,tzinfo=MSK) <= local < datetime(2026,12,31,tzinfo=MSK):
        return "p85" if local.day < 16 else "p84"


def rub(n):
    return f"{n:,}".replace(",", " ") + " ₽"


def init(db):
    db.executescript("""
 CREATE TABLE IF NOT EXISTS photo_cache(hash TEXT PRIMARY KEY,fid TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS views(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, title TEXT, ids TEXT, UNIQUE(uid,title,ids));
 CREATE TABLE IF NOT EXISTS cart(uid INTEGER, sku TEXT, qty INTEGER, PRIMARY KEY(uid,sku));
 CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, uid INTEGER, receipt TEXT,
 status TEXT DEFAULT 'Новая', created TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS recent(id INTEGER PRIMARY KEY AUTOINCREMENT,uid INTEGER,sku TEXT,UNIQUE(uid,sku));
 CREATE TABLE IF NOT EXISTS order_lines(oid INTEGER,sku TEXT,qty INTEGER,PRIMARY KEY(oid,sku));
 CREATE TEMP TABLE IF NOT EXISTS draft(uid INTEGER PRIMARY KEY,kind TEXT,oid INTEGER,nonce INTEGER,expires REAL,body TEXT);
 CREATE TABLE IF NOT EXISTS processed(id INTEGER PRIMARY KEY);
 CREATE TABLE IF NOT EXISTS favorites(uid,sku,PRIMARY KEY(uid,sku));
 CREATE TABLE IF NOT EXISTS review(uid PRIMARY KEY,receipt,nonce,action TEXT);
 CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY,dest,body,keys,mid,tries DEFAULT 0,due DEFAULT 0);
 """)
    if "action" not in {r[1] for r in db.execute("PRAGMA table_info(review)")}:
        db.execute("ALTER TABLE review ADD COLUMN action TEXT")
    if "picture" not in {r[1] for r in db.execute("PRAGMA table_info(outbox)")}:
        db.execute("ALTER TABLE outbox ADD COLUMN picture TEXT")


def handle(db, uid, msg, admin, event, mid=None, was_photo=False):
    out = []
    with db:
        if not db.execute(
            "INSERT OR IGNORE INTO processed VALUES (?)", (event,)
        ).rowcount:
            return []
        db.executemany(
            "DELETE FROM cart WHERE uid=? AND sku=?",
            [
                (uid, k)
                for k, in db.execute("select sku from cart where uid=?", (uid,))
                if k not in CAT
            ],
        )
        def basket():
            n = db.execute("SELECT coalesce(sum(qty),0) FROM cart WHERE uid=?", (uid,)).fetchone()[0]
            return ("🛒 Корзина" + (f" · {n}" if n else ""), "/cart")

        home = [("🛍️ Каталог", "Каталог"), basket()]
        menu = [home, [(FAV, "fav"), ("Мои заявки", "Мои заявки")], [("Главная", "/start")]]
        if uid == admin:
            menu.append([("Заявки покупателей", "/queue")])

        def say(body, keys=None, dest=uid, picture=None):
            if dest == uid:
                home[1] = basket()
            keys = menu if keys is None else keys
            if mid and dest == uid and not out:
                db.execute("DELETE FROM outbox WHERE dest=? AND mid=?", (dest, mid))
            out.append((dest, body, keys))
            db.execute(
                "INSERT INTO outbox(dest,body,keys,mid,picture) VALUES(?,?,?,?,?)",
                (
                    dest,
                    body,
                    json.dumps(keys),
                    mid if dest == uid and len(out) == 1 and (picture != "" or not was_photo) else None,
                    picture or ("home" if picture is None and was_photo and dest == uid and len(out)==1 else None),
                ),
            )

        def cart():
            items = db.execute(
                "SELECT sku,qty FROM cart WHERE uid=? ORDER BY sku", (uid,)
            ).fetchall()
            total = sum(CAT[k][1] * q for k, q in items)
            body = "\n\n".join(
                f"{CAT[k][0]}\n{q} × {rub(CAT[k][1])}   ·   {rub(q*CAT[k][1])}"
                for k, q in items
            )
            return items, body + "\n\nИтого   " + rub(total)

        def show_cart(note=""):
            items, body = cart()
            if not items:
                db.execute("DELETE FROM review WHERE uid=?", (uid,))
                say(note+"В корзине пока нет товаров. Выберите средство в каталоге или повторите прошлый заказ.",
                    [[("Открыть каталог","Каталог")],[("Мои заявки","/orders"),("Главная","/start")]])
                return
            db.execute(
                "INSERT OR REPLACE INTO review(uid,receipt,nonce,action) VALUES(?,?,?,?)", (uid, body, event, "buy")
            )
            lines, total_line = body.rsplit("\n\n",1)
            numbered = "\n\n".join(f"{i}. {item}" for i,item in enumerate(lines.split("\n\n"),1))
            rows = [
                [
                    ("−", "- " + k),
                    (f"{index}. {SHORT[k][:12].rstrip()}{'…' if len(SHORT[k])>12 else ''} × {q}", "item " + k),
                    ("+", "+ " + k),
                ]
                for index,(k,q) in enumerate(items,1)
            ]
            say(
                note
                + "🛒 Корзина\n\n"
                + numbered + "\n\n" + total_line
                + "\n\nПроверьте количество. Продавец уточнит цену и доставку в чате. Оплаты сейчас нет.",
                rows
                + [
                    [("Отправить заявку · " + rub(sum(CAT[k][1]*q for k,q in items)), f"buy {event}")],
                    [("Ещё товары", "Каталог"), ("Очистить корзину", "clear?")],
                    [("Мои заявки", "/orders"), ("Как заказать?", "/help")],
                ],
            )

        # A question goes to its recipient only after a separate confirmation.
        now = time.time()
        db.execute("DELETE FROM draft WHERE expires<=?",(now,))
        pending = db.execute("SELECT kind,oid,nonce,body FROM draft WHERE uid=?",(uid,)).fetchone()
        msg = msg.strip()
        if msg.startswith("confirm_note "):
            if not mid or not pending or not pending[3] or msg != f"confirm_note {pending[2]}":
                say("Черновик уже закрыт. Откройте заявку и нажмите «Написать» ещё раз.")
                return out
            msg = f"/{pending[0]} {pending[1]} {pending[3]}"
        elif pending and not mid and msg and not msg.startswith("/") and command(msg) == msg:
            kind,oid,nonce,body=pending
            if len(msg)>1500 or re.search(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)",msg):
                say("Напишите до 1 500 символов без номера карты.",[[("Отмена",f"order {oid}")]])
                return out
            db.execute("UPDATE draft SET body=?,nonce=?,expires=? WHERE uid=?", (msg,event,now+600,uid))
            who = "продавцу" if kind=="ask" else "покупателю"
            say(f"Отправить {who} по заявке №{oid}?\n\n{msg}",
                [[("Отправить",f"confirm_note {event}"),("Отмена",f"order {oid}")]])
            return out
        db.execute("DELETE FROM draft WHERE uid=?",(uid,))
        msg = command(msg)
        parts = msg.split()
        op = parts[0] if parts else ""
        key = parts[1] if len(parts) > 1 else ""
        saved = {
            k for k, in db.execute("SELECT sku FROM favorites WHERE uid=?", (uid,))
        }
        if op == "/pair":
            return []
        special = offer()

        def favorites():
            return [k for k in DATA if k in saved]

        def empty_favorites():
            say("Здесь появятся товары, которые вы сохраните кнопкой «❤️ В избранное».",[[("Открыть каталог","Каталог")],[("Главная","/start")]])

        def view(scope):
            if scope.startswith("v") and re.fullmatch(r"v[0-9]{1,18}",scope):
                record = db.execute("SELECT title,ids FROM views WHERE uid=? AND id=?", (uid,scope[1:])).fetchone()
                if record and record[0] in (FAV, "\u2661 Избранное"):
                    return FAV, favorites()
                if record:
                    return record[0], [k for k in record[1].split() if k in CAT]
            elif scope and len(scope)<=6 and all(i in INFO for i in scope):
                return "Ваша подборка",list(dict.fromkeys(scope))
            return "", []

        def budget_source(title):
            original = title.partition(" · до ")[0]
            if original in GROUPS or original.startswith("Тип кожи") or original=="Ваша подборка":
                prior = db.execute("SELECT id FROM views WHERE uid=? AND title=? ORDER BY id DESC LIMIT 1",(uid,original)).fetchone()
                if prior:
                    return "v"+str(prior[0])
            return "all"

        def product(k, scope=""):
            d = DATA[k]
            if op not in ("save","unsave","heart"):
                db.execute("INSERT OR REPLACE INTO recent(uid,sku) VALUES(?,?)",(uid,k))
                db.execute("DELETE FROM recent WHERE uid=? AND id NOT IN (SELECT id FROM recent WHERE uid=? ORDER BY id DESC LIMIT 12)",(uid,uid))
            title, ids = view(scope)
            if k not in ids:
                scope = ""
                ids = list(INFO) if k in INFO else [k]
            suffix = " "+scope if scope else ""
            idx = ids.index(k)
            price = "Около " + rub(CAT[k][1])
            rows = []
            if d.get("soon"):
                price = "Скоро в продаже · "+price.lower()
            elif k == special:
                price = ("Цена по каталогу · "+rub(CAT[k][1])+"\nПо акции на marykay.ru · 1 ₽ при заказе от 5 200 ₽"
                         "\nПосле скидок, без доставки. Одна подводка на заказ, пока есть в наличии.")
                rows.append([("Условия акции", "/deals")])
            else:
                rows.append([("В корзину · "+rub(CAT[k][1]), "+ "+k)])
            if len(ids)>1:
                rows.append([("‹ Предыдущий","item "+ids[idx-1]+suffix),
                             ("Следующий ›","item "+ids[(idx+1)%len(ids)]+suffix)])
            favorite = ("Убрать из избранного", "unsave ") if k in saved else ("❤️ В избранное", "save ")
            links = [(favorite[0], favorite[1]+k+suffix)]
            slug = INFO[k][2] if k in INFO else d.get("slug")
            if slug:
                links.append(("О товаре ↗","https://marykay.ru/product/"+slug))
            rows.append(links)
            if flow.companions(k, DATA, special):
                rows.append([("С чем сочетать", "pairing "+k+suffix)])
            rows += [[(f"Фото в каталоге · стр. {d['p']} ↗",BOOK+"#page="+str(d["p"]))],
                     [("🛍️ Каталог","Каталог"),basket()],[("Главная","/start")]]
            if scope and len(ids)>1:
                rows[-1].insert(0,("‹ К подборке",f"browse {scope} {idx//PAGE}"))
            if len(ids)==1 and " · до " in title:
                rows.insert(-2,[("Изменить сумму","budget "+budget_source(title))])
            name = d["n"]
            if k in INFO:
                name = CAT[k][0]+" · "+d["n"].rsplit(", ",1)[-1]
            desc = INFO[k][1] if k in INFO else flow.guidance(k,d)
            detail = d["g"] + (" · Новинка" if d["new"] else "")
            if d["code"]:
                detail += "\n"+("Артикулы " if "/" in d["code"] else "Артикул ")+d["code"].replace("/",", ")
            if len(ids)>1:
                detail += f"\n{idx+1} из {len(ids)}"
            if k == "p124":
                detail += "\nНа фото «Загар» справа."
            if k in {"p0","p1","p2","p3","p4","p5","p80","p81"}:
                detail += "\nФото общее для нескольких вариантов."
            picture = k
            say("\n\n".join(filter(None,[name,price,desc,detail])),rows,picture=picture)

        def selection(ids,title,page=0,scope=""):
            ids = list(dict.fromkeys(k for k in ids if k in CAT))
            if not ids and title == FAV:
                return empty_favorites()
            if not ids:
                return say("Подборка устарела. Откройте каталог ещё раз.")
            if not scope:
                values = (uid,title," ".join(ids))
                db.execute("INSERT OR IGNORE INTO views(uid,title,ids) VALUES(?,?,?)",values)
                vid = db.execute("SELECT id FROM views WHERE uid=? AND title=? AND ids=?",values).fetchone()[0]
                scope = "v"+str(vid)
                db.execute("DELETE FROM views WHERE uid=? AND id NOT IN (SELECT id FROM views WHERE uid=? ORDER BY id DESC LIMIT 100)",(uid,uid))
            if len(ids)==1:
                return product(ids[0],scope)
            pages = (len(ids)+PAGE-1)//PAGE
            page = min(page,pages-1)
            rows = []
            for k in ids[page*PAGE:(page+1)*PAGE]:
                label = "Скоро" if DATA[k].get("soon") else "Акция" if k == special else rub(CAT[k][1])
                rows.append([(SHORT[k]+" · "+label, "item "+k+" "+scope)])
            if pages>1:
                rows.append([("‹ Назад",f"browse {scope} {(page-1)%pages}"),("Дальше ›",f"browse {scope} {(page+1)%pages}")])
            if " · до " not in title and (title in GROUPS or title.startswith("Тип кожи") or title == "Ваша подборка"):
                rows.append([("Выбрать цену","budget "+scope)])
            elif " · до " in title:
                rows.append([("Изменить сумму","budget "+budget_source(title))])
            say(f"{title} · {len(ids)}\nСтраница {page+1} из {pages}\n\nНажмите на название, чтобы открыть карточку. Цены для ориентира.",
                rows+[home,[PICK,("Главная","/start")]],picture="")

        if op == "browse":
            title, ids = view(key)
            selection(ids,title,int(parts[2]) if len(parts)==3 and re.fullmatch("[0-9]{1,4}",parts[2]) else 0,key)
        elif msg == "/new":
            new = [k for k,d in DATA.items() if d["new"] and not d.get("soon")]
            soon = [k for k,d in DATA.items() if d.get("soon")]
            selection(new + soon, "✨ Новинки и анонсы")
        elif msg == "/soon":
            selection([k for k,d in DATA.items() if d.get("soon")],"Скоро в продаже")
        elif msg == "/certificate":
            say("Подарочный сертификат\n\nНапишите Юлии, чтобы узнать, есть ли сейчас сертификаты, на какую сумму и как ими воспользоваться.",
                [[("Написать Юлии ↗", CONSULTANT)], [("‹ Каталог", "Каталог"), ("Главная", "/start")]], picture="")
        elif msg == "/deals":
            if special:
                shade,end = ("Сапфир",30) if special=="p84" else ("Изумруд",15)
                say(f"Подводка «{shade}» за 1 ₽\n\nДо {end} декабря 2026 года, 23:59 мск. На marykay.ru соберите корзину от 5 200 ₽ после скидок, без доставки. При оформлении добавьте одну подводку за 1 ₽. Количество ограничено.\n\nАкция действует только на сайте. В заявке через бота скидки нет.",
                    [[("Условия на marykay.ru ↗",PROMO)],[("‹ К товару","item "+special)],home],picture="")
            else:
                say("Сейчас в боте нет подтверждённых акций.",[home,[("Главная","/start")]])
        elif msg == "/start":
            say(
                "Здравствуйте! Это mary bot, помощник Юлии.\n\nЗдесь можно выбрать косметику Mary Kay и оставить заявку. Начните с каталога или напишите Юлии, если нужна помощь с уходом.",
                [[("🛍️ Каталог", "Каталог"),("✨ Новинки","/new")],
                 [(FAV, "fav"), basket()], [PICK]], picture="home",
            )
        elif msg == "guide":
            say(
                "Перейти в чат с Юлией?\n\n"
                "В Telegram откроется личный чат с готовым сообщением.\n\n"
                f"«{CARE_DRAFT}»\n\n"
                "Текст можно изменить. Юлия получит его, только когда вы нажмёте «Отправить».",
                [[("Перейти в чат ↗", CARE_CHAT)], [("Остаться в боте", "/start")]],
                picture="",
            )
        elif msg == "compare":
            selection("65","Какую сыворотку выбрать?\n\nMatrix+ подойдёт, если важнее уход за мимическими морщинами. TimeWise Plus+ ориентирована на контур лица.")
        elif op == "picks":
            selection(key, "Ваша подборка")
        elif msg == "/help":
            say(
                "Как заказать\n\n1. Выберите товар и нажмите «В корзину».\n2. Проверьте количество и сумму.\n3. Нажмите «Отправить заявку».\n\nОтвет продавца придёт сюда. Чтобы проверить статус, откройте «Мои заявки» в меню команд. Бот не принимает оплату."
            )
        elif msg == "/id":
            say(f"Ваш Telegram ID в этом чате {uid}.")
        elif msg == "/unsupported":
            say(
                "Я понимаю текст и нажатия кнопок. Напишите название товара или откройте каталог."
            )
        elif msg in ("Каталог","🛍️ Каталог","/shop"):
            rows = [
                [("Уход за лицом","face"),("Макияж","makeup")],
                [("Руки и тело","group Руки и тело"),("Ароматы","group Ароматы")],
                [("Для мужчин","group Для мужчин"),("Наборы","group Наборы")],
                [("Кисти и спонжи","group Кисти и спонжи"),("Приборы","group Приборы")],
                [("По типу кожи","skin"),("По цене","budget all")],
            ]
            if special:
                rows.append([("Подводка за 1 ₽ на сайте · условия","item "+special)])
            rows.append([CERTIFICATE])
            if db.execute("SELECT 1 FROM recent WHERE uid=?",(uid,)).fetchone():
                rows.append([("Недавно смотрели","recent")])
            rows.append([("Главная","/start"),basket()])
            say("Каталог Mary Kay · декабрь 2026\n\nВыберите раздел или напишите, что ищете. Например, «дневной крем» или «тушь до 2 500 ₽».",rows,picture="")
        elif msg in ("face","makeup"):
            buttons = [(g,"group "+g) for g in (flow.FACE if msg=="face" else flow.MAKEUP)]
            if msg == "face":
                buttons.append(("По типу кожи","skin"))
            say("Что хотите посмотреть?",[buttons[i:i+2] for i in range(0,len(buttons),2)]+[home],picture="")
        elif msg == "skin":
            options = [(label,"skin "+str(i)) for i,label in enumerate(flow.SKINS)]
            say("Какой у вас тип кожи?\n\nПокажу средства, для которых в каталоге прямо указан этот тип. Если сомневаетесь, спросите Юлию.",
                [options[:2],options[2:],[PICK],home],picture="")
        elif op=="skin" and key in ("0","1","2","3"):
            label = list(flow.SKINS)[int(key)]
            selection(flow.SKINS[label].split(),"Тип кожи · "+label.lower())
        elif op=="budget":
            if key!="all" and not view(key)[1]:
                say("Подборка устарела. Снова откройте каталог.",[home])
            else:
                options = [("До "+rub(v),f"limit {key} {v}") for v in flow.BUDGET]
                say("Сколько готовы потратить на одно средство?\n\nВыберите сумму или напишите свой запрос, например «помада до 2 000 ₽».",
                    [options[:2],options[2:],home],picture="")
        elif op=="limit" and len(parts)==3 and parts[2] in map(str,flow.BUDGET):
            cap = int(parts[2])
            title, ids = ("🛍️ Каталог",list(DATA)) if key=="all" else view(key)
            hits = [k for k in ids if k!=special and not DATA[k].get("soon") and CAT[k][1]<=cap]
            if hits:
                selection(sorted(hits,key=lambda k:CAT[k][1]),title+" · до "+rub(cap))
            elif ids:
                say("В этой подборке нет товаров до "+rub(cap)+". Измените сумму или выберите другой раздел.",
                    [[("Изменить сумму","budget "+key)],home])
            else:
                say("Подборка устарела. Откройте каталог снова.",[home])
        elif msg=="recent":
            ids = [k for k, in db.execute("SELECT sku FROM recent WHERE uid=? ORDER BY id DESC",(uid,)) if k in CAT]
            if ids:
                selection(ids,"Недавно смотрели")
            else:
                say("Откройте товар в каталоге, и он появится здесь.",[home])
        elif op=="pairing" and key in DATA:
            context = parts[2] if len(parts)==3 else ""
            suffix = " "+context if key in view(context)[1] else ""
            ids = flow.companions(key,DATA,special)
            say("Можно добавить к покупке\n\n"+CAT[key][0]+"\n\nВыберите товар, чтобы узнать о нём подробнее.",
                [[(SHORT[k]+" · "+rub(CAT[k][1]),"item "+k)] for k in ids]+[[("‹ К товару","item "+key+suffix),basket()]],picture="")
        elif op=="repeat":
            previous = db.execute("SELECT id,receipt FROM orders WHERE uid=? AND id=?",(uid,key)).fetchone()
            if not previous:
                say("Заявка не найдена")
            elif cart()[0]:
                show_cart("В корзине уже есть товары. Чтобы повторить заказ, сначала оформите или очистите корзину.\n\n")
            else:
                lines = flow.order_items(db,*previous,CAT)
                if not lines or len(lines)>8 or any(k not in DATA or DATA[k].get("soon") or k==special or not 1<=q<=20 for k,q in lines):
                    say("Не удалось повторить весь заказ. Проверьте ассортимент в каталоге или обратитесь к Юлии.",[[PICK],home])
                else:
                    db.executemany("INSERT INTO cart VALUES(?,?,?)",[(uid,k,q) for k,q in lines])
                    show_cart("Товары добавлены по текущим ценам. Новая заявка ещё не отправлена.\n\n")
        elif msg == "fav":
            selection(favorites(), FAV)
        elif normalize(msg) in NAMES:
            selection([NAMES[normalize(msg)]], "Поиск по названию")
        elif op == "group" or msg.casefold() in [g.casefold() for g in GROUPS]:
            group = msg.partition(" ")[2] if op=="group" else msg
            selection([k for k,d in DATA.items() if d["g"].casefold()==group.casefold()],group.capitalize())
        elif re.fullmatch(r"(?:артикул\s*)?[0-9]{7,8}",msg,re.I):
            code = re.search(r"[0-9]+$", msg).group()
            found = [k for k,d in DATA.items() if code in d["code"].split("/")]
            if found:
                selection(found,"Поиск по артикулу")
            else:
                say("Такого артикула нет в подборке. Попробуйте название.",[home])
        elif op in ("item", "heart", "save", "unsave") and key in CAT:
            # Old toggle buttons only refresh the card. New buttons express intent.
            scope = parts[2] if len(parts)>2 else ""
            title, ids = view(scope)
            if op == "save":
                db.execute("INSERT OR IGNORE INTO favorites VALUES(?,?)", (uid,key))
                saved.add(key)
            elif op == "unsave":
                db.execute("DELETE FROM favorites WHERE uid=? AND sku=?", (uid,key))
                saved.discard(key)
            if title == FAV and key not in saved:
                selection(favorites(), FAV, ids.index(key)//PAGE if key in ids else 0)
            else:
                product(key, scope)
        elif op in ("+", "-") and key in CAT:
            if op == "+" and (DATA[key].get("soon") or key == special):
                product(key)
                return out
            if op == "+" and db.execute("SELECT count(*) FROM cart WHERE uid=? AND sku<>?", (uid,key)).fetchone()[0]>=8:
                show_cart("В одной заявке может быть до 8 разных товаров. Остальные можно оформить отдельно.\n\n")
                return out
            current = db.execute(
                "SELECT qty FROM cart WHERE uid=? AND sku=?", (uid, key)
            ).fetchone()
            if op == "+" and current and current[0] >= 20:
                show_cart("В одной заявке можно выбрать до 20 штук каждого товара.\n\n")
                return out
            db.execute("INSERT OR IGNORE INTO cart VALUES(?,?,0)", (uid, key))
            db.execute(
                "UPDATE cart SET qty=min(20,qty+?) WHERE uid=? AND sku=?",
                (1 if op == "+" else -1, uid, key),
            )
            db.execute("DELETE FROM cart WHERE uid=? AND qty<=0", (uid,))
            show_cart()
        elif msg in ("clear?", "Очистить"):
            items, body = cart()
            if not items:
                show_cart()
            else:
                db.execute(
                    "INSERT OR REPLACE INTO review(uid,receipt,nonce,action) VALUES(?,?,?,?)", (uid, body, event, "clear")
                )
                say(
                    "Удалить все товары из корзины?\n\n" + body,
                    [[("Да, очистить", f"clear {event}"), ("Назад", "Корзина")]],
                )
        elif op == "clear":
            _, body = cart()
            prev = db.execute(
                "SELECT receipt,nonce FROM review WHERE uid=? AND action=?", (uid,"clear")
            ).fetchone()
            if not prev or prev[0] != body or str(prev[1]) != key:
                show_cart("Корзина изменилась. Удаление отменено.\n\n")
            else:
                db.execute("DELETE FROM cart WHERE uid=?", (uid,))
                db.execute("DELETE FROM review WHERE uid=?", (uid,))
                say("Корзина очищена")
        elif msg in ("Корзина", "/cart"):
            show_cart()
        elif op == "buy" or msg == "Отправить заявку":
            items, body = cart()
            prev = db.execute(
                "SELECT receipt,nonce FROM review WHERE uid=? AND action=?", (uid,"buy")
            ).fetchone()
            if not items:
                say("Корзина пуста")
            elif any(DATA[k].get("soon") or k == special for k,q in items):
                show_cart("Уберите из корзины анонсы и товары, доступные только по акции на сайте.\n\n")
            elif not prev or prev[0] != body or str(prev[1]) != key:
                show_cart("Сверьте состав и сумму ещё раз.\n\n")
            else:
                oid = db.execute(
                    "INSERT INTO orders(uid,receipt) VALUES (?,?)", (uid, body)
                ).lastrowid
                db.executemany("INSERT INTO order_lines VALUES(?,?,?)",[(oid,k,q) for k,q in items])
                db.execute("DELETE FROM cart WHERE uid=?", (uid,))
                db.execute("DELETE FROM review WHERE uid=?", (uid,))
                say(
                    f"Заявка №{oid} сохранена. Продавец ответит в этом чате.\n\n"
                    + body,
                    [[("Написать продавцу", f"ask {oid}")]] + menu,
                )
                say(f"Новая заявка №{oid}\n\n{body}", actions(oid), admin)
        elif (
            msg == "Мои заявки" or op == "/orders" or (uid == admin and op == "/queue")
        ):
            page = int(key) if key.isascii() and key.isdigit() and len(key) <= 7 else 0
            admin_view = op == "/queue"
            cmd = "/queue" if admin_view else "/orders"
            rows = db.execute(
                (
                    "SELECT id,status FROM orders WHERE status='Новая' ORDER BY id LIMIT 13 OFFSET ?"
                    if admin_view
                    else "SELECT id,status FROM orders WHERE uid=? ORDER BY id DESC LIMIT 13 OFFSET ?"
                ),
                (page * 12,) if admin_view else (uid, page * 12),
            ).fetchall()
            nav = []
            if page:
                nav.append(("‹ Предыдущий", f"{cmd} {page-1}"))
            if len(rows) > 12:
                nav.append(("Следующий ›", f"{cmd} {page+1}"))
            say(
                f"ЗАЯВКИ   /   стр. {page+1}" if rows else "Нет заявок",
                [[(f"№{i}   ·   {status}", f"order {i}")] for i, status in rows[:12]]
                + ([nav] if nav else [])
                + menu,
            )
        elif op in (
            "order",
            "ask",
            "/ask",
            "/reply",
            "/accept",
            "/reject",
            "reply",
            "cancel",
        ):
            row = db.execute(
                "SELECT uid,status,id,receipt FROM orders WHERE id=?", (key,)
            ).fetchone()
            if (
                not row
                or (op in ("cancel", "ask", "/ask") and row[0] != uid)
                or (
                    uid != admin
                    and (row[0] != uid or op not in ("order", "ask", "/ask", "cancel"))
                )
            ):
                say("Заявка не найдена")
            else:
                owner, status, oid, receipt = row
                if op == "order":
                    keys = (
                        (
                            actions(oid)
                            if status == "Новая"
                            else [
                                [("Ответить", f"reply {oid}"), ("Все новые", "/queue")]
                            ]
                        )
                        if uid == admin
                        else [[("Написать продавцу", f"ask {oid}")]]
                        + (
                            [[("Отменить заявку", f"cancel {oid}")]]
                            if status == "Новая"
                            else []
                        )
                        + menu
                    )
                    if owner == uid:
                        keys = [[("Повторить заказ", f"repeat {oid}")]] + keys
                    say(f"№{oid}   ·   {status}\n\n{receipt}", keys)
                elif op in ("ask", "/ask", "reply", "/reply"):
                    customer = op in ("ask", "/ask")
                    if len(parts) < 3 or not op.startswith("/"):
                        kind = "ask" if customer else "reply"
                        db.execute("INSERT OR REPLACE INTO draft VALUES(?,?,?,?,?,NULL)",(uid,kind,oid,event,now+600))
                        say(f"Заявка №{oid}\n\nНапишите сообщение обычным текстом. Перед отправкой я покажу черновик. На это есть 10 минут.",
                            [[("Отмена", f"order {oid}")]],picture="")
                    else:
                        text = msg.split(maxsplit=2)[2]
                        if re.search(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)", text):
                            say("Не отправляйте номер карты. Сообщение не передано.")
                        elif len(text) > 1500:
                            say("Сократите текст до 1500 символов.")
                        else:
                            say("Отправляю сообщение. Ответ придёт в этот чат.")
                            say(
                                f"Заявка №{oid}\n\n" + text,
                                [
                                    [
                                        (
                                            "Ответить",
                                            (
                                                f"reply {oid}"
                                                if customer
                                                else f"ask {oid}"
                                            ),
                                        )
                                    ],
                                    [("К заявке", f"order {oid}")],
                                ],
                                admin if customer else owner,
                            )
                elif status != "Новая":
                    say(
                        "Уже обработана. Текущий статус заявки можно посмотреть в меню."
                    )
                else:
                    status = {
                        "/accept": "Подтверждена",
                        "/reject": "Отклонена",
                        "cancel": "Отменена покупателем",
                    }[op]
                    db.execute("UPDATE orders SET status=? WHERE id=?", (status, oid))
                    say(f"Заявка №{oid} · {status}")
                    say(
                        f"Заявка №{oid} · {status}",
                        [[("К заявке", f"order {oid}")]],
                        admin if op == "cancel" else owner,
                    )
        else:
            body, rows = answer(msg, CAT, SHORT, rub, menu)
            matches = [v.split()[1] for row in rows for _,v in row if v.startswith("item ")]
            if matches:
                selection(matches,"Ваша подборка")
            elif "ничего не нашлось" in body:
                say(body, [[("Весь каталог Mary Kay ↗",URL)],home,[PICK]])
            else:
                say(body, rows)
    return out


def actions(oid):
    return [
        [("Подтвердить", f"/accept {oid}"), ("Отклонить", f"/reject {oid}")],
        [("Ответить", f"reply {oid}"), ("Все новые", "/queue")],
    ]


def api(method, **params):
    data, content_type = encode(params)
    req = Request(
        "https://api.telegram.org/bot" + os.environ["BOT_TOKEN"] + "/" + method,
        data,
        {"Content-Type": content_type},
    )
    with urlopen(req, timeout=40) as res:
        data = json.load(res)
    if not data["ok"]:
        raise RuntimeError(method)
    return data["result"]


def deliver(db, call=api):
    for i, dest, body, keys, mid, tries, picture in db.execute(
        "SELECT id,dest,body,keys,mid,tries,picture FROM outbox WHERE due<=? AND tries<8 ORDER BY id LIMIT 30",
        (time.time(),),
    ).fetchall():
        keyboard = [
            [
                {"text": t, ("url" if v.startswith("https://") else "callback_data"): v}
                for t, v in row
            ]
            for row in json.loads(keys)
        ]
        for row in keyboard:
            for btn in row:
                action = btn.get("callback_data","")
                if action.startswith("buy "):
                    btn["style"] = "success"
                elif action.startswith("clear "):
                    btn["style"] = "danger"
                elif action == "guide" or btn.get("url") in (CONSULTANT, CARE_CHAT) or (action.startswith("+ ") and btn["text"] != "+"):
                    btn["style"] = "primary"
        args = dict(chat_id=dest, text=body, reply_markup={"inline_keyboard": keyboard})
        delay = min(120, 2**tries)
        try:
            if picture and present(db, call, args, mid, picture):
                pass
            elif mid and not picture:
                try:
                    call("editMessageText", message_id=mid, **args)
                except HTTPError as ex:
                    if ex.code != 400:
                        raise
                    if b"message is not modified" not in ex.read():
                        call("sendMessage", **args)
            else:
                call("sendMessage", **args)
        except Exception as ex:
            if isinstance(ex, HTTPError):
                if ex.code == 429:
                    try:
                        delay = max(
                            delay, int(json.load(ex)["parameters"]["retry_after"])
                        )
                    except (ValueError, KeyError, TypeError):
                        delay = 60
                elif ex.code in (400, 403):
                    tries = 7
            print("Ошибка доставки", i, type(ex).__name__, flush=True)
            with db:
                db.execute(
                    "UPDATE outbox SET tries=?,due=? WHERE id=?",
                    (tries + 1, time.time() + delay, i),
                )
            continue
        with db:
            db.execute("DELETE FROM outbox WHERE id=?", (i,))


def process(db, update, admin, call=api):
    cb = update.get("callback_query")
    m = cb.get("message", {}) if cb else update.get("message", {})
    chat = m.get("chat", {})
    if cb:
        try:
            call("answerCallbackQuery", callback_query_id=cb["id"])
        except Exception:
            pass
    if chat.get("type") != "private" or (cb and cb["from"]["id"] != chat["id"]):
        return
    text = cb.get("data") if cb else m.get("text") or "/unsupported"
    if text:
        handle(
            db,
            chat["id"],
            text.strip(),
            admin,
            update["update_id"],
            m.get("message_id") if cb else None,
            bool(cb and m.get("photo")),
        )


def main():
    if "--demo" in sys.argv:
        db = sqlite3.connect(":memory:")
        init(db)
        for n, (uid, msg) in enumerate(
            [
                (7, "/start"),
                (7, "Каталог"),
                (7, "item 1"),
                (7, "+ 1"),
                (7, "buy 3"),
                (99, "/accept 1"),
                (7, "Мои заявки"),
            ]
        ):
            for dest, body, keys in handle(db, uid, msg, 99, n):
                print(
                    "Продавец" if dest == 99 else "Покупатель",
                    body,
                    sep="\n",
                    end="\n\n",
                )
        return
    if (
        not os.getenv("BOT_TOKEN")
        or not os.getenv("ADMIN_ID", "").isdigit()
        or int(os.environ["ADMIN_ID"]) <= 0
    ):
        sys.exit("Задайте BOT_TOKEN и ADMIN_ID или запустите python bot.py --demo")
    admin = int(os.environ["ADMIN_ID"])
    try:
        me = api("getMe")
        if api("getWebhookInfo").get("url"):
            sys.exit("Активен webhook. Используйте отдельного бота для polling.")
    except Exception as e:
        sys.exit("Проверьте токен и связь с Telegram. " + type(e).__name__)
    try:
        api("setMyCommands",commands=[
            {"command":"start","description":"Открыть витрину"},
            {"command":"new","description":"Новинки"},
            {"command":"shop","description":"Посмотреть косметику"},
            {"command":"cart","description":"Проверить корзину"},
            {"command":"orders","description":"Мои заявки"},
            {"command":"help","description":"Как оформить заявку"},
            {"command":"id","description":"Мой Telegram ID"},
        ])
        api("setMyShortDescription",short_description="Нажмите «Начать», чтобы выбрать косметику Mary Kay или написать Юлии.")
        api("setMyDescription",description="Нажмите «Начать» внизу чата. В меню выберите «Каталог» для поиска по типу кожи и цене или «Подобрать уход с Юлией» для консультации. Оплаты в боте нет.")
    except Exception as exc:
        print("Не удалось обновить меню или описание",type(exc).__name__,flush=True)
    print("Карточек с фото:", len(DATA.keys() & PRODUCTS.keys()), flush=True)
    print("Фото высокого разрешения:",len(list(Path(__file__).with_name("images").glob("hi/*.jpg"))),flush=True)
    print("Запущен @" + me["username"], flush=True)
    db = sqlite3.connect(os.getenv("SHOP_DB", "orders.db"))
    init(db)
    offset = 0
    while True:
        try:
            deliver(db)
            pending = db.execute(
                "SELECT 1 FROM outbox WHERE tries<8 LIMIT 1"
            ).fetchone()
            for u in api(
                "getUpdates",
                offset=offset,
                timeout=2 if pending else 25,
                allowed_updates=["message", "callback_query"],
            ):
                process(db, u, admin)
                offset = u["update_id"] + 1
                deliver(db)
        except Exception as exc:
            print("Ошибка получения обновлений", type(exc).__name__, flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
