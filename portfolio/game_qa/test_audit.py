from .audit import audit
import pytest
p=dict(id=1,kind='payment',player='p1',order='o1',coins=50)
g=dict(p,id=2,kind='grant')
@pytest.mark.parametrize('events,expected',[
    ([p,g],[]),([g,p],[]),([g],['unpaid']),([p],['missing']),
    ([p,g,g],['duplicate_event']),([p,g,dict(g,id=3)],['duplicate_grant']),
    ([p,dict(g,coins=40)],['mismatch']),([p,dict(g,player='p2')],['mismatch'])])
def test_orders(events,expected):
    assert [code for code,key in audit(events)['issues']]==expected
