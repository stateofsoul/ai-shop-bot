"""Private Telegram storefront. Run python bot.py or python bot.py --demo."""

import json, os, sqlite3, sys, time, re

if __package__:
    from .photos import encode, present
    from .dialogue import command, answer
else:
    from photos import encode, present
    from dialogue import command, answer
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import HTTPError

CAT = json.loads(Path(__file__).with_name("catalog.json").read_text(encoding="utf8"))
URL = "https://marykay.ru/catalog"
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
        "Если хочется сделать овал лица визуально более чётким, присмотритесь к TimeWise Plus+. Для ухода за мимическими морщинами сравните её с Matrix+.",
        "syvorotka-dlia-lifting-effekta-kontura-litsa-timewise-plus-_10109827",
    ),
    "6": (
        "Лицо",
        "Если вас больше беспокоят мимические морщины, чем контур лица, присмотритесь к Matrix+. Пипеткой удобно отмерять средство.",
        "syvorotka-kontsentrat-d-sokr-morshchin-matriks-intelliderm-sol-_10160789",
    ),
}


def rub(n):
    return f"{n:,}".replace(",", " ") + " ₽"


def init(db):
    db.executescript("""
 CREATE TABLE IF NOT EXISTS photo_cache(hash TEXT PRIMARY KEY,fid TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS cart(uid INTEGER, sku TEXT, qty INTEGER, PRIMARY KEY(uid,sku));
 CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, uid INTEGER, receipt TEXT,
 status TEXT DEFAULT 'Новая', created TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS processed(id INTEGER PRIMARY KEY);
 CREATE TABLE IF NOT EXISTS favorites(uid,sku,PRIMARY KEY(uid,sku));
 CREATE TABLE IF NOT EXISTS review(uid PRIMARY KEY,receipt,nonce);
 CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY,dest,body,keys,mid,tries DEFAULT 0,due DEFAULT 0);
 """)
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
            return ("🛍 Корзина" + (f" · {n}" if n else ""), "/cart")

        home = [("Каталог", "Каталог"), basket()]
        menu = [home, [("♡ Избранное", "fav"), ("Мои заявки", "Мои заявки")], [("Главная", "/start")]]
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
                    mid if dest == uid and len(out) == 1 else None,
                    picture or ("home" if was_photo and dest == uid and len(out)==1 else None),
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
                say("В корзине пока нет товаров. Откройте каталог и выберите средство.")
                return
            db.execute(
                "INSERT OR REPLACE INTO review VALUES(?,?,?)", (uid, body, event)
            )
            rows = [
                [
                    ("−", "- " + k),
                    ({"1":"Крем","2":"Belara","3":"Маска","4":"Демакияж","5":"TimeWise","6":"Matrix+"}[k] + " · " + str(q), "item " + k),
                    ("+", "+ " + k),
                ]
                for k, q in items
            ]
            say(
                note
                + "🛍 Корзина\n\n"
                + body
                + "\n\nПроверьте количество. Продавец уточнит цену и доставку в чате. Оплаты сейчас нет.",
                rows
                + [
                    [("Отправить заявку · " + rub(sum(CAT[k][1]*q for k,q in items)), f"buy {event}")],
                    [("Ещё товары", "Каталог"), ("Очистить корзину", "clear?")],
                ],
            )

        msg = command(msg.strip())
        parts = msg.split()
        op = parts[0] if parts else ""
        key = parts[1] if len(parts) > 1 else ""
        saved = {
            k for k, in db.execute("SELECT sku FROM favorites WHERE uid=?", (uid,))
        }
        if op == "/pair":
            return []
        def product(k, scope=""):
            _, desc, slug = INFO[k]
            ids = list(CAT)
            if scope and len(scope)<=len(CAT) and k in scope and all(i in CAT for i in scope):
                ids = list(dict.fromkeys(scope))
            suffix = " " + "".join(ids) if ids != list(CAT) else ""
            idx = ids.index(k)
            previous, following = ids[idx-1], ids[(idx+1) % len(ids)]
            size = {"1":"85 г", "2":"50 мл", "4":"110 мл", "5":"30 мл"}.get(k)
            marker = (f"  ·  {size}" if size else "")
            rows = [[("В корзину · " + rub(CAT[k][1]), "+ " + k)]]
            if len(ids)>1:
                rows.append([("‹ Предыдущий", "item "+previous+suffix),
                             ("Следующий ›", "item "+following+suffix)])
            rows += [
                [("♥ Убрать" if k in saved else "♡ В избранное", "heart "+k+suffix),
                 ("О товаре ↗", "https://marykay.ru/product/"+slug)],
                [("Каталог","Каталог"),basket()],
                [("Главная","/start")],
            ]
            if suffix and len(ids)>1:
                rows[-1].insert(0,("‹ К подборке","picks "+"".join(ids)))
            count = f"   ·   {idx+1} из {len(ids)}" if len(ids)>1 else ""
            say(f"{CAT[k][0]}{marker}\n\n{desc}\n\nОколо {rub(CAT[k][1])}{count}", rows, picture=k)

        def selection(ids,title):
            ids = list(dict.fromkeys(k for k in ids if k in CAT))
            if len(ids)==1:
                return product(ids[0], ids[0])
            if not ids:
                return say("Эта подборка устарела. Откройте каталог ещё раз.")
            items = [[(SHORT[k]+" · "+rub(CAT[k][1]), "item "+k+" "+"".join(ids))] for k in ids]
            say(title+"\n\nНажмите на товар, чтобы посмотреть фото. Цены для ориентира.",
                items + [home,[("‹ Подобрать ещё","guide"),("Главная","/start")]], picture="home")

        if msg == "/start":
            say(
                "Здравствуйте! Что подбираете?\n\nМожно написать своими словами, например «крем для рук» или «подарок до 2 500 ₽».\n\nmary bot · независимая подборка Mary Kay. Цены и наличие уточнит продавец.",
                [[("Подобрать средство","guide")],
                 [("Каталог · "+str(len(CAT)), "Каталог"), ("🎁 До 2 500 ₽", "до 2500")],
                 [("♡ Избранное", "fav"), basket()],
                 [("Мои заявки","Мои заявки"),("Как заказать?", "/help")]] + menu[3:], picture="home",
            )
        elif msg in ("guide","подобрать средство","помоги выбрать"):
            say("Что вам нужно?\n\nВыберите задачу или напишите свой бюджет.",
                [[("Смягчить руки","item 1 1"),("Снять макияж","item 4 4")],
                 [("Уход за сухой кожей лица","item 3 3")],
                 [("Сравнить сыворотки","compare"),("Выбрать аромат","item 2 2")],
                 [("Подарок до 2 500 ₽","до 2500")],
                 [("Главная","/start"),basket()]],picture="home")
        elif msg == "compare":
            selection("65","Какую сыворотку выбрать?\n\nMatrix+ подойдёт, если важнее уход за мимическими морщинами. TimeWise Plus+ ориентирована на контур лица.")
        elif op == "picks":
            selection(key, "Ваша подборка")
        elif msg == "/help":
            say(
                "Как заказать\n\n1. Выберите товар и нажмите «В корзину».\n2. Проверьте количество и сумму.\n3. Нажмите «Отправить заявку».\n\nОтвет продавца придёт сюда. Статус можно посмотреть в разделе «Мои заявки». Бот не принимает оплату."
            )
        elif msg == "/id":
            say(f"Ваш Telegram ID в этом чате — {uid}.")
        elif msg == "/unsupported":
            say(
                "Я понимаю текст и нажатия кнопок. Напишите название товара или откройте каталог."
            )
        elif msg in ("Каталог", "/shop", "fav") or op == "group":
            subset = [k for k in CAT if (msg != "fav" or k in saved)
                      and (op != "group" or INFO[k][0] == key)]
            rows = [[(SHORT[k]+" · "+rub(CAT[k][1]), "item "+k)] for k in subset]
            title = "♡ Избранное" if msg == "fav" else "Каталог Mary Kay"
            note = "В боте только часть ассортимента. Откройте товар, чтобы посмотреть фото и примерную цену." if rows else "Здесь появятся товары, которые вы сохраните кнопкой «♡ В избранное»."
            if msg == "fav" or op == "group":
                rows.append([("Все товары", "Каталог")])
            if msg == "fav" and subset:
                for row in rows[:len(subset)]:
                    t,v = row[0]
                    row[0] = (t,v+" "+"".join(subset))
            rows += [[("Весь каталог Mary Kay ↗",URL)],[("Главная", "/start"),basket()]]
            say(title+"\n\n"+note, rows, picture="home")
        elif op in ("item", "heart") and key in CAT:
            k = key
            if op == "heart":
                if k in saved:
                    db.execute("DELETE FROM favorites WHERE uid=? AND sku=?", (uid, k))
                    saved.remove(k)
                else:
                    db.execute("INSERT INTO favorites VALUES(?,?)", (uid, k))
                    saved.add(k)
            product(k, parts[2] if len(parts)>2 else "")
        elif op in ("+", "-") and key in CAT:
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
                    "INSERT OR REPLACE INTO review VALUES(?,?,?)", (uid, body, event)
                )
                say(
                    "Удалить все товары из корзины?\n\n" + body,
                    [[("Да, очистить", f"clear {event}"), ("Назад", "Корзина")]],
                )
        elif op == "clear":
            _, body = cart()
            prev = db.execute(
                "SELECT receipt,nonce FROM review WHERE uid=?", (uid,)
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
                "SELECT receipt,nonce FROM review WHERE uid=?", (uid,)
            ).fetchone()
            if not items:
                say("Корзина пуста")
            elif not prev or prev[0] != body or str(prev[1]) != key:
                show_cart("Сверьте состав и сумму ещё раз.\n\n")
            else:
                oid = db.execute(
                    "INSERT INTO orders(uid,receipt) VALUES (?,?)", (uid, body)
                ).lastrowid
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
                    say(f"№{oid}   ·   {status}\n\n{receipt}", keys)
                elif op in ("ask", "/ask", "reply", "/reply"):
                    customer = op in ("ask", "/ask")
                    if len(parts) < 3 or not op.startswith("/"):
                        say(
                            "Напишите одним сообщением, например\n"
                            + (
                                f"/ask {oid} Когда можно забрать заказ?"
                                if customer
                                else f"/reply {oid} Уточните удобное время."
                            )
                        )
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
                say(body, [[("Весь каталог Mary Kay ↗",URL)],home,[("Подобрать средство","guide")]])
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
                elif action == "guide" or (action.startswith("+ ") and btn["text"] != "+"):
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
            {"command":"shop","description":"Посмотреть косметику"},
            {"command":"cart","description":"Проверить корзину"},
            {"command":"orders","description":"Мои заявки"},
            {"command":"help","description":"Как оформить заявку"},
            {"command":"id","description":"Мой Telegram ID"},
        ])
        api("setMyShortDescription",short_description="Независимая витрина косметики Mary Kay. Поиск по названию и цене, избранное и заявки продавцу.")
        api("setMyDescription",description="Здесь можно выбрать косметику Mary Kay и оставить заявку. Напишите «крем для рук» или «до 2 000 рублей». Цены ориентировочные, наличие уточнит продавец. Бот не принимает оплату.")
    except Exception as exc:
        print("Не удалось обновить меню или описание",type(exc).__name__,flush=True)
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
