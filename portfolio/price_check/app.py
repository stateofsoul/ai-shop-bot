import csv, io, re, sqlite3
from decimal import Decimal
from flask import Flask, request, jsonify, render_template_string

app=Flask(__name__)
app.config['MAX_CONTENT_LENGTH']=1024*1024

def read_price(file):
    rows=csv.reader(io.StringIO(file.read().decode('utf-8-sig')),delimiter=';',strict=True)
    if next(rows,None)!=['sku','price']:
        raise ValueError('Ожидается заголовок sku;price')
    result={}
    for n,row in enumerate(rows,2):
        if len(row)!=2:
            raise ValueError(f'Строка {n} должна содержать два поля')
        sku,price=[v.strip() for v in row]
        price=price.replace(',','.')
        if not re.fullmatch(r'[\w.-]{1,60}',sku) or not re.fullmatch(r'\d{1,9}(\.\d{1,2})?',price):
            raise ValueError(f'Строка {n} — проверьте артикул и цену')
        if sku in result:
            raise ValueError(f"Строка {n} — повтор артикула {sku}")
        result[sku]=int(Decimal(price)*100)
    if not result:
        raise ValueError('Пустой прайс')
    return result

def compare(left,right):
    with sqlite3.connect(':memory:') as db:
        db.execute('create table prices(source, sku, cents, primary key(source,sku))')
        for label,items in [('old',left),('new',right)]:
            db.executemany('insert into prices values (?,?,?)',((label,k,v) for k,v in items.items()))
        query="""select sku, max(case when source='old' then cents end) a,
            max(case when source='new' then cents end) b from prices group by sku
            having a is not b order by sku"""
        return [dict(sku=k,old=a,new=b,delta=b-a if None not in (a,b) else None,
                     status='Новый' if a is None else 'Пропал' if b is None else 'Изменён') for k,a,b in db.execute(query)]

PAGE="""<!doctype html><meta charset=utf-8><title>Сверка прайсов</title>
<style>body{font:17px system-ui;background:#f2f6fa;color:#183345;max-width:820px;margin:6% auto;padding:24px}form,table{background:white;padding:22px;border-radius:16px;width:100%;box-sizing:border-box}td,th{text-align:left;padding:10px;border-bottom:1px solid #ddd}button{background:#116457;color:white;border:0;padding:12px;border-radius:8px}input{margin:12px}</style>
<h1>Сверка прайсов</h1><p>Загрузите два CSV в UTF-8 с заголовком sku;price. Цены в рублях. Общий лимит 1 МБ.</p>
<form method=post enctype=multipart/form-data>Исходный <input required type=file name=old><br>Новый <input required type=file name=new><br><button>Показать расхождения</button></form>
<p>{{error}}</p>{% if rows is defined %}<h2>Расхождений — {{rows|length}}</h2>
<table><tr><th>SKU<th>Статус<th>Было, ₽<th>Стало, ₽<th>Разница, ₽
{% for r in rows %}<tr><td>{{r.sku}}<td>{{r.status}}{% for v in [r.old,r.new,r.delta] %}<td>{{'%.2f'|format(v/100) if v!=None else '—'}}{% endfor %}{% endfor %}</table>{% endif %}"""

@app.route('/',methods=['GET','POST'])
@app.post('/api/compare')
def index():
    if request.method=='GET':
        return render_template_string(PAGE)
    api=request.path!='/'
    try:
        if not all(k in request.files for k in ('old','new')):
            raise ValueError('Нужны оба файла')
        rows=compare(*(read_price(request.files[k]) for k in ('old','new')))
    except (ValueError,csv.Error) as exc:
        return (jsonify(error=str(exc)) if api else render_template_string(PAGE,error=str(exc))),400
    return jsonify(unit='kopeck',rows=rows) if api else render_template_string(PAGE,rows=rows)

if __name__=='__main__':
    app.run(host='127.0.0.1',port=5050)
