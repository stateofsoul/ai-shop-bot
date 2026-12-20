"""Generate an offline walk-through from the actual shop handlers."""

import html, sqlite3
from pathlib import Path
from bot import init, handle

db = sqlite3.connect(":memory:")
init(db)
steps = [
    (7, "/start", 0, "Знакомство", "Посмотрите, как начинается диалог в личном чате."),
    (
        7,
        "Что есть до 2 000 рублей?",
        0,
        "Поиск по цене",
        "В подборку попадают только товары в пределах бюджета.",
    ),
    (
        7,
        "Каталог",
        0,
        "Каталог",
        "В витрине шесть средств. Выберите товар, чтобы открыть его карточку.",
    ),
    (
        7,
        "item 1",
        0,
        "Крем для рук",
        "В карточке есть цена и ссылка на сайт производителя.",
    ),
    (7, "heart 1", 0, "Избранное", "Сердечко показывает, что товар уже сохранён."),
    (
        7,
        "+ 1",
        0,
        "Корзина",
        "Покупатель проверяет количество и сумму до отправки заявки.",
    ),
    (7, "buy 5", 1, "Новая заявка", "Включён вид продавца. Решение принимает человек."),
    (
        7,
        "/ask 1 Можно забрать завтра?",
        1,
        "Вопрос покупателя",
        "Вопрос приходит продавцу вместе с номером заявки.",
    ),
    (
        99,
        "/reply 1 Да, после 14:00. Вам удобно?",
        1,
        "Ответ продавца",
        "Это пример сообщения продавца. Бот сам не обещает сроки.",
    ),
    (
        99,
        "/accept 1",
        1,
        "Подтверждение",
        "Статус изменился. Деньги с покупателя не списываются.",
    ),
]
buttons = []
screens = []
for n, (actor, cmd, index, label, desc) in enumerate(steps):
    dest, body, keys = handle(db, actor, cmd, 99, n)[index]
    rows = "".join(
        "<div>"
        + "".join("<span>" + html.escape(t) + "</span>" for t, v in row)
        + "</div>"
        for row in keys
    )
    role = "Продавец" if dest == 99 else "Покупатель"
    buttons.append(
        f'<button onclick="show({n})" aria-pressed="{str(n==0).lower()}"><i>{n+1:02}</i> {label}</button>'
    )
    q = "<p class=q>" + html.escape(cmd) + "</p>" if n == 1 else ""
    picture = db.execute("SELECT picture FROM outbox WHERE dest=? ORDER BY id DESC LIMIT 1",(dest,)).fetchone()[0]
    photo = f'<img src="images/{picture}.jpg" style="width:100%;max-height:230px;object-fit:contain;background:white;border-radius:14px" alt="">' if picture else ""
    screens.append(
        f'<section {"" if n==0 else "hidden"}><p class=caption>{desc}</p><div class=phone><header><em>mb</em><b>mary bot<small>{role} · демонстрация</small></b></header><main>{q}{photo}<article>{html.escape(body)}</article>{rows}</main></div></section>'
    )
db.close()
page = (
    """<!doctype html><html lang="ru"><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1"><title>mary bot | Витрина косметики</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f8f3ef;color:#402434;font:16px/1.45 system-ui}aside{max-width:950px;margin:4vh auto;display:grid;grid-template-columns:1fr 1.1fr;gap:7%;padding:28px}h1{font:normal clamp(40px,5vw,62px)/1 Georgia;margin:20px 0}small{display:block;color:#805c68;font-size:13px;font-weight:400}nav{display:grid;gap:4px}button{background:none;color:inherit;text-align:left;border:none;border-bottom:1px solid #e0d1cf;padding:10px 16px;font:inherit;cursor:pointer}button[aria-pressed=true]{background:#72294c;color:white;border-radius:20px}button:hover{outline:1px solid #9f6b7b}i{font-style:normal;font-size:13px;margin-right:8px}.phone{background:linear-gradient(140deg,#e1cdd4,#f4ddce);border:7px solid #342832;border-radius:36px;overflow:hidden;box-shadow:0 25px 48px #56213922;min-height:570px}header{display:flex;align-items:center;gap:12px;padding:15px 20px;background:#fffafa}em{background:#772d50;color:white;border-radius:50%;padding:12px;font:18px Georgia}main{padding:18px 14px}article,.q{background:white;padding:16px;border-radius:17px 17px 17px 3px;white-space:pre-wrap;overflow-wrap:anywhere;font-size:15px}.q{background:#ffe9ed;margin-left:20%}article:first-line{font-weight:bold;color:#772d50}main div{display:flex;gap:4px;margin-top:4px}span{background:#704357;color:white;text-align:center;padding:10px 3px;border-radius:9px;flex:1;font-size:14px}main div:first-of-type span{background:#953f67}.caption{min-height:50px}footer{display:flex;justify-content:space-between;margin-top:10px}footer button{border:1px solid #b397a1;border-radius:24px}@media(max-width:760px){aside{display:block;margin:0 auto;padding:16px;max-width:475px}nav{display:flex;overflow:auto}nav button{white-space:nowrap}h1{margin:10px 0}.phone{min-height:390px}.caption{min-height:0}section{margin-top:5px}}
</style><aside><div><small>ПОРТФОЛИО　 /　 TELEGRAM</small><h1>mary bot</h1><p>Выберите шаг покупки. На экране показаны ответы бота из тестового диалога. Кнопки внутри телефона служат образцом. Заказы не отправляются.</p><nav>"""
    + "".join(buttons)
    + """</nav></div><div>"""
    + "".join(screens)
    + """<footer><button onclick="show(current-1)">‹ Назад</button><button onclick="show(current+1)">Дальше ›</button></footer></div></aside>
<script>let current=0;function show(n){const tabs=document.querySelectorAll('nav button');current=(n+tabs.length)%tabs.length;document.querySelectorAll('section').forEach((el,i)=>el.hidden=i!==current);tabs.forEach((t,i)=>t.setAttribute('aria-pressed',String(i===current)));if(innerWidth<761)tabs[current].parentElement.scrollLeft=tabs[current].offsetLeft-tabs[0].offsetLeft}document.addEventListener('keydown',e=>{if(e.key==='ArrowRight')show(current+1);if(e.key==='ArrowLeft')show(current-1)})</script></html>"""
)
Path(__file__).with_name("demo.html").write_text(page, encoding="utf8")
