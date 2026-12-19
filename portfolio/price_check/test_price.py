from .app import app
from pathlib import Path
import pytest
def post(name,path='/api/compare'):
    root=Path(__file__).parent
    with open(root/'old.csv','rb') as a, open(root/name,'rb') as b:
        return app.test_client().post(path,data={'old':a,'new':b})

def test_diff():
    r=post('new.csv').json['rows']
    assert [v['sku'] for v in r]==['001','002','004']
    assert r[0]['delta']==10 and r[1]['new'] is None and r[2]['old'] is None

def test_duplicate():
    assert post('duplicate.csv').status_code==400

def test_page():
    assert 'Расхождений — 3' in post('new.csv','/').text

def test_empty():
    assert app.test_client().post('/api/compare').status_code==400
