"""Private Telegram chats only. Python 3.10+."""
import json, os, sqlite3, time
from pathlib import Path
from urllib.request import urlopen, Request

CAT = json.loads(Path(__file__).with_name('catalog.json').read_text(encoding='utf8'))
URL = 'https://marykay.ru/catalog'


def init(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS cart(uid INTEGER, sku TEXT, qty INTEGER, PRIMARY KEY(uid,sku));
    CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, uid INTEGER, receipt TEXT,
      status TEXT DEFAULT 'Новая', created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS processed(id INTEGER PRIMARY KEY);
    """)


def handle(db, uid, msg, admin, event):
    """Return a list of (recipient, text, rows of buttons)."""
    menu = [['Каталог','Корзина'],['Мои заявки','Очистить']]
    out = []
    def reply(body, rows=menu, dest=uid):
        out.append((dest,body,rows))
    def basket():
        items = db.execute('SELECT sku,qty FROM cart WHERE uid=? ORDER BY sku',(uid,)).fetchall()
        total = sum(CAT[k][1]*q for k,q in items)
        return items, '\n'.join(f'{CAT[k][0]} × {q} = {CAT[k][1]*q} ₽' for k,q in items)+f'\nИтого {total} ₽'
    with db:
        if not db.execute('INSERT OR IGNORE INTO processed VALUES (?)',(event,)).rowcount:
            return []
        parts = msg.split()
        if msg == '/start':
            reply('Независимая витрина Mary Kay. Цены ориентировочные, наличие и доставку уточняет продавец. Оплаты здесь нет. '+URL+
                  ('\n/queue • новые заявки' if uid==admin else ''))
        elif msg == 'Каталог':
            reply('\n'.join(f'{k}. {v[0]} · {v[1]} ₽' for k,v in CAT.items())+'\nНажмите + и номер товара на кнопке.', [[f'+ {k}' for k in CAT][:3],[f'+ {k}' for k in CAT][3:]]+menu)
        elif len(parts)==2 and parts[0] in ('+','-') and parts[1] in CAT:
            k=parts[1]
            db.execute('INSERT OR IGNORE INTO cart VALUES (?,?,0)',(uid,k))
            db.execute('UPDATE cart SET qty=min(20,qty+?) WHERE uid=? AND sku=?',(1 if parts[0]=='+' else -1,uid,k))
            db.execute('DELETE FROM cart WHERE uid=? AND qty<=0',(uid,))
            items,body=basket()
            reply(body if items else 'Корзина пуста',[[f'+ {k}',f'- {k}']]+menu)
        elif msg=='Очистить':
            db.execute('DELETE FROM cart WHERE uid=?',(uid,))
            reply('Корзина очищена')
        elif msg in ('Корзина','Отправить заявку'):
            items,body=basket()
            if not items:
                reply('Корзина пуста')
            elif msg=='Корзина':
                reply(body+'\nПри отправке продавец получит состав заявки и ваш Telegram ID для связи через бота. Не присылайте данные карты.',
                      [[f'- {k}',f'+ {k}'] for k,q in items]+[['Отправить заявку']]+menu)
            else:
                oid=db.execute('INSERT INTO orders(uid,receipt) VALUES (?,?)',(uid,body)).lastrowid
                db.execute('DELETE FROM cart WHERE uid=?',(uid,))
                reply(f'Заявка №{oid} сохранена. Ожидайте ответа продавца.\n'+body)
                reply(f'№{oid} · ID {uid}\n{body}\n/reply {oid} сообщение',[[f'/accept {oid}',f'/reject {oid}'],['/queue']],admin)
        elif msg=='Мои заявки' or (uid==admin and msg=='/queue'):
            rows=db.execute("SELECT id,status,receipt FROM orders WHERE status='Новая' ORDER BY id LIMIT 8" if msg=='/queue' else
                            "SELECT id,status,receipt FROM orders WHERE uid=? ORDER BY id DESC LIMIT 8",() if msg=='/queue' else (uid,)).fetchall()
            reply('\n\n'.join(f'№{i} · {s}\n{r}' for i,s,r in rows) or 'Нет заявок')
        elif uid==admin and len(parts)>=2 and parts[0] in ('/accept','/reject','/reply'):
            row=db.execute('SELECT uid,status,id FROM orders WHERE id=?',(parts[1],)).fetchone()
            if not row:
                reply('Заявка не найдена')
            elif parts[0]=='/reply':
                if len(parts)<3:
                    reply('Добавьте текст')
                else:
                    reply(f'№{row[2]} · Продавец: '+msg.split(maxsplit=2)[2],menu,row[0])
                    reply('Ответ подготовлен')
            elif row[1]!='Новая':
                reply('Уже обработана')
            else:
                status='Подтверждена' if parts[0]=='/accept' else 'Отклонена'
                db.execute('UPDATE orders SET status=? WHERE id=?',(status,row[2]))
                reply(f'Заявка №{row[2]} · {status}',menu,row[0])
                reply(status)
        else:
            reply('Выберите действие в меню. Для связи продавец может прислать свой контакт.')
    return out


def api(method, **params):
    req=Request('https://api.telegram.org/bot'+os.environ['BOT_TOKEN']+'/'+method,
                json.dumps(params).encode(),{'Content-Type':'application/json'})
    with urlopen(req, timeout=40) as res:
        data=json.load(res)
    if not data['ok']:
        raise RuntimeError(method)
    return data['result']


def main():
    admin=int(os.environ['ADMIN_ID'])
    db=sqlite3.connect('orders.db')
    init(db)
    offset=0
    while True:
        try:
            for u in api('getUpdates',offset=offset,timeout=25,allowed_updates=['message']):
                m=u.get('message',{})
                if m.get('chat',{}).get('type')=='private' and 'text' in m:
                    for target,body,keys in handle(db,m['chat']['id'],m['text'].strip(),admin,u['update_id']):
                        try:
                            api('sendMessage',chat_id=target,text=body,reply_markup={'keyboard':keys,'resize_keyboard':True})
                        except Exception as exc:
                            print('Delivery failed',type(exc).__name__,flush=True)
                offset=u['update_id']+1
        except Exception as exc:
            print('Polling failed',type(exc).__name__,flush=True)
            time.sleep(5)


if __name__=='__main__':
    main()
