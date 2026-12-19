"""Export a scripted tour of actual message payloads. No connection to Telegram."""

from bot import init, handle
import html, sqlite3
from pathlib import Path

db = sqlite3.connect(":memory:")
init(db)
screens = []
for i, (actor, cmd, index, label) in enumerate(
    [
        (7, "/start", 0, "Старт"),
        (7, "Каталог", 0, "Каталог"),
        (7, "item 1", 0, "Карточка"),
        (7, "heart 1", 0, "Избранное"),
        (7, "+ 1", 0, "Корзина"),
        (7, "buy 4", 1, "Продавец"),
        (99, "/accept 1", 1, "Результат"),
    ]
):
    dest, body, keys = handle(db, actor, cmd, 99, i)[index]
    rows = "".join(
        "<div>"
        + "".join("<span>" + html.escape(t) + "</span>" for t, v in row)
        + "</div>"
        for row in keys
    )
    screens.append(
        f'<input type=radio name=slide id=s{i} {"checked" if i==1 else ""}><label for=s{i}>0{i+1}　{label}</label><section><header><em>MK</em><b>Витрина ухода<small>{"Продавец" if dest==99 else "Покупатель"} · демо</small></b></header><main><article>{html.escape(body)}</article>{rows}</main></section>'
    )
Path("demo.html").write_text(
    """<!doctype html><html lang="ru"><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1"><title>Витрина ухода · Демо</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f8f2ef;color:#421f30;font:16px/1.43 system-ui}aside{max-width:860px;margin:5vh auto;position:relative;padding:26px;min-height:780px}h1{font:normal 48px/1.05 Georgia;margin:20px 0}p{max-width:320px;margin-bottom:32px}small{display:block;color:#825c69;font-size:13px;font-weight:400}input{position:absolute;opacity:0}label{display:block;cursor:pointer;width:300px;padding:10px 18px;border-bottom:1px solid #d6c6c9}input:checked+label{background:#64223e;color:white;border-radius:20px}input:focus-visible+label{outline:2px solid}section{display:none;position:absolute;right:10px;top:10px;width:390px;background:linear-gradient(125deg,#dfcbd2,#f4ddce);border:7px solid #332730;border-radius:35px;overflow:hidden;box-shadow:0 25px 48px #56213922;min-height:625px}input:checked+label+section{display:block}header{display:flex;align-items:center;gap:12px;padding:15px 20px;background:#fffafa}em{background:#772d50;color:white;border-radius:50%;padding:12px;font:18px Georgia}main{padding:18px 14px}article{background:white;padding:16px;border-radius:17px 17px 17px 3px;white-space:pre-wrap;overflow-wrap:anywhere;font-size:15px}article:first-line{font-weight:bold;color:#772d50}div{display:flex;gap:4px;margin-top:4px}span{background:#704357;color:white;text-align:center;padding:10px 3px;border-radius:9px;flex:1;font-size:14px}div:first-of-type span{background:#9c4169}@media(max-width:770px){aside{margin:0;padding:14px}h1{font-size:30px;margin:8px 0}p{margin:8px 0;font-size:14px}label{display:inline-block;font-size:13px;width:auto;padding:5px}section{position:absolute;top:325px;left:2%;width:96%;min-height:540px}}
</style><aside><small>ПОРТФОЛИО　 /　 TELEGRAM</small><h1>Витрина ухода</h1><p>Выбери шаг и посмотри, что увидит покупатель или продавец. Это макет из настоящих ответов программы. Заказы не отправляются.</p>"""
    + "".join(screens)
    + "</aside></html>",
    encoding="utf8",
)
