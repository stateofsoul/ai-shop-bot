"""Audit synthetic events from one completed purchase batch."""
import json,sys
from collections import Counter

def audit(events):
    totals=Counter()
    issues=[]
    seen=set()
    paid={}
    granted={}
    for e in events:
        if e['id'] in seen:
            issues.append(('duplicate_event',e['id']))
            continue
        seen.add(e['id'])
        kind=e['kind']
        totals[kind]+=1
        if kind not in ('payment','grant'):
            continue
        dest=paid if kind=='payment' else granted
        key=e['order']
        if key in dest:
            issues.append(('duplicate_'+kind,key))
        else:
            dest[key]=(e['player'],e['coins'])
    for k in sorted(paid.keys()|granted.keys()):
        if k not in paid:
            issues.append(('unpaid',k))
        elif k not in granted:
            issues.append(('missing',k))
        elif paid[k]!=granted[k]:
            issues.append(('mismatch',k))
    return dict(counts=dict(totals),issues=issues)

if __name__=='__main__':
    with open(sys.argv[1],encoding='utf8') as f:
        report=audit(json.loads(line) for line in f if line.strip())
    print(json.dumps(report,indent=2))
    sys.exit(bool(report['issues']))
