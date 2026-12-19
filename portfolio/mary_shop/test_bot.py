import sqlite3
import pytest
from .bot import init, handle

@pytest.fixture
def send():
    db=sqlite3.connect(':memory:')
    init(db)
    events=iter(range(1000))
    return lambda msg, user=7, event=None: handle(db,user,msg,99,next(events) if event is None else event)

def test_checkout(send):
    send('+ 1')
    send('+ 2')
    assert '6450 ₽' in send('Корзина')[0][1]
    result=send('Отправить заявку')
    assert result[1][0]==99
    assert 'пуста' in send('Отправить заявку')[0][1]
    assert '№1' in send('/queue',99)[0][1]
    assert send('/reply 1 тест',99)[0][0]==7
    assert send('/accept 1',99)[0][0]==7
    assert 'Подтверждена' in send('Мои заявки')[0][1]
    assert 'Уже' in send('/reject 1',99)[0][1]

def test_isolation(send):
    send('+ 1')
    assert 'пуста' in send('Корзина',8)[0][1]
    send('Отправить заявку')
    send('/accept 1',8)
    assert 'Новая' in send('Мои заявки')[0][1]
    assert 'Нет' in send('Мои заявки',8)[0][1]

def test_repeat(send):
    send('+ 1',event=888)
    assert not send('+ 1',event=888)
    assert '1300 ₽' in send('Корзина')[0][1]

def test_remove(send):
    send('+ 1')
    assert 'пуста' in send('- 1')[0][1]
    send('+ 2')
    send('Очистить')
    assert 'пуста' in send('Корзина')[0][1]
