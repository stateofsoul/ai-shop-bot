"""Reproducible, sequential state-machine check. No real network calls."""

import random, sqlite3, json
from collections import Counter

if __package__:
    from .bot import CAT, init, handle, deliver, rub
else:
    from bot import CAT, init, handle, deliver, rub


def check():
    rng = random.Random(20261220)
    db = sqlite3.connect(":memory:")
    init(db)
    counts = Counter()
    carts = {user: Counter() for user in range(1, 51)}
    latest = {}
    receipts = {}
    admin = 99

    def transport(method, **kw):
        content = kw.get("media", kw)
        text = content.get("caption", content.get("text"))
        assert len(text.encode("utf-16-le")) // 2 <= (1024 if "caption" in content else 4096)
        for row in kw["reply_markup"]["inline_keyboard"]:
            assert row
            for b in row:
                if "callback_data" in b:
                    assert 1 <= len(b["callback_data"].encode()) <= 64
        counts["outgoing"] += 1

    for event in range(1, 10001):
        user = rng.randrange(1, 51)
        cart = carts[user]
        k = rng.choice([sku for sku in CAT if sku not in ("p124","p145","p84","p85")])
        action = rng.choice(
            [
                "+",
                "+",
                "-",
                "view",
                "buy",
                "stale",
                "favorite",
                "question",
                "double",
                "stranger",
            ]
        )
        counts[action] += 1
        actor = user
        if action in ("+", "-"):
            if action == "+" and len(cart) == 8 and k not in cart:
                k = next(iter(cart))
            cmd = action + " " + k
            cart[k] = max(0, min(20, cart[k] + (1 if action == "+" else -1)))
            if not cart[k]:
                del cart[k]
        elif action == "buy":
            cmd = "buy " + str(latest.get(user, -1))
            if cart:
                due = sum(CAT[sku][1] * q for sku, q in cart.items())
                receipts[len(receipts) + 1] = (user, due)
                cart.clear()
                counts["orders"] += 1
        elif action == "stale":
            cmd = "buy -1"
        elif action == "favorite":
            cmd = ("save " if event % 2 else "unsave ") + k
        elif action == "question":
            cmd = "крем для рук"
        elif action == "stranger" and receipts:
            oid = rng.randint(1, len(receipts))
            actor = receipts[oid][0] % 50 + 1
            cmd = "order " + str(oid)
        else:
            cmd = "/cart"
        result = handle(db, actor, cmd, admin, event)
        if action == "stranger" and receipts:
            assert "не найдена" in result[0][1]
        if action == "double":
            assert not handle(db, actor, cmd, admin, event)
        for dest, text, rows in result:
            if any(value == f"buy {event}" for row in rows for _, value in row):
                latest[dest] = event
        assert dict(
            db.execute("select sku,qty from cart where uid=?", (user,))
        ) == dict(cart)
        assert db.execute("select count(*) from orders").fetchone()[0] == len(receipts)
        deliver(db, transport)
        assert not db.execute("select id from outbox").fetchall()
    for oid, owner, receipt in db.execute("select id,uid,receipt from orders"):
        expected, total = receipts[oid]
        assert owner == expected and receipt.endswith("Итого   " + rub(total))
    for user, cart in carts.items():
        assert dict(
            db.execute("select sku,qty from cart where uid=?", (user,))
        ) == dict(cart)
    db.close()
    return dict(counts)


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
