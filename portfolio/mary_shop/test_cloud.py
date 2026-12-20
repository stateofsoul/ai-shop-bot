import sqlite3
import pytest
from . import cloud

def test_claim():
    db=sqlite3.connect(':memory:')
    code='testOnly000000'
    sent=[]
    def call(method,**kw):
        if method=='getUpdates':
            return [dict(update_id=i,message={'message_id':i,'chat':{'type':kind,'id':uid},'from':{'id':actor},'text':text}) for i,(kind,uid,actor,text) in enumerate([
             ('group',5,5,'/pair '+code),('private',2,3,'/pair '+code),
             ('private',1,1,'/start'),('private',2,2,'/id'),('private',8,8,'/pair wrong'),('private',7,7,'/pair '+code)])]
        sent.append((method,kw))
    assert cloud.wait_for_owner(db,call,code)==7
    assert [kw['chat_id'] for m,kw in sent]==[1,2,8,7,7]
    assert code not in str(sent)
    assert not cloud.bind(db,2,code,'/pair '+code)
    assert cloud.wait_for_owner(db,None,'')==7

@pytest.mark.parametrize('bad',['','1234','x'*65,'а'*16,'!@#$%^1234567'])
def test_bad_keys(bad):
    assert not cloud.bind(None,1,bad,'/pair '+bad)

def test_wrong_bot(monkeypatch):
    monkeypatch.setenv('BOT_TOKEN','123:dummy')
    monkeypatch.setattr(cloud.bot,'api',lambda method:{'username':'wrong_bot'})
    with pytest.raises(SystemExit,match='другому'):cloud.run()

def test_webhook(monkeypatch):
    monkeypatch.setenv('BOT_TOKEN','123:dummy')
    monkeypatch.setattr(cloud.bot,'api',lambda method:{'username':'mary_beauty_vlg_bot','url':'active'})
    with pytest.raises(SystemExit,match='webhook'):cloud.run()

def test_ready(monkeypatch):
    monkeypatch.setenv('BOT_TOKEN','123:dummy')
    monkeypatch.setenv('ADMIN_ID','7')
    monkeypatch.setattr(cloud.bot,'api',lambda method:{'username':'mary_beauty_vlg_bot'})
    started=[]
    monkeypatch.setattr(cloud.bot,'main',lambda:started.append(True))
    cloud.run()
    assert started==[True]


def test_bad_token(monkeypatch):
    monkeypatch.setenv('BOT_TOKEN', 'private-value')
    monkeypatch.setattr(cloud.bot, 'api', lambda *_: pytest.fail('invalid request'))
    with pytest.raises(SystemExit, match='формата') as result:
        cloud.run()
    assert 'private-value' not in str(result.value)


@pytest.mark.parametrize('stage', ['getMe', 'getWebhookInfo'])
def test_private_error(monkeypatch, stage):
    monkeypatch.setenv('BOT_TOKEN', ' BOT_TOKEN="bot123:dummy_test-a" ')
    def api(method):
        assert cloud.os.environ['BOT_TOKEN'] == '123:dummy_test-a'
        if method == stage:
            raise cloud.HTTPError('dummy', 401, 'dummy', {}, None)
        return {'username': 'mary_beauty_vlg_bot'}
    monkeypatch.setattr(cloud.bot, 'api', api)
    with pytest.raises(SystemExit, match=stage + ' HTTP 401') as result:
        cloud.run()
    assert 'dummy' not in str(result.value)
