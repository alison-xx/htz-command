from 双场复核 import original
from 自动跟读 import Match,paired_lines,action_key
from 自动战术 import norm
from 战报回看 import Catchup
import json
from pathlib import Path
from collections import Counter

data=[json.loads(t) for t in Path('对局/战报-2026-12-22T231822.jsonl').read_text('utf8').splitlines()]
def run(delay,fix,partial=False):
    s=original(2)
    a,b=Match(),Match()
    for m,t in zip((a,b),(s,s['ours'])):
        t['events']=[e for e in t['events'] if e['r']<=18]
        for e in t['events']:m.bind_summon(e)
    def names():
        for m,t in zip((a,b),(s,s['ours'])):
            m.aliases.update({norm(v):int(k) for k,v in t['actors'].items()})
    if partial:
        names()
        a.aliases={k:v for k,v in a.aliases.items() if v not in (0,1,2)}
    q=Catchup();pending=[];s['unassignedMeds']=[]
    for n,d in enumerate(data):
        s['rd']=s['ours']['rd']=d['r']
        if n==delay:
            names()
            if fix:
                q.recover(1,(a,b),s,pending)
                assert not q.recover(1,(a,b),s,pending)
        if d['source']=='标题':a.prev.clear();b.prev.clear()
        if fix:q.keep(1,(a,b),d['r'],n+1,d['source'],d['lines'])
        x,y,other,_=paired_lines(a,b,d['lines'],d['r'],s)
        pending.extend((d['r'],l) for l in other)
        for t,items in zip((s,s['ours']),(x,y)):t['events'].extend(dict(e,ts=n+1) for e in items)
    return [[(e['r'],action_key(e)) for e in t['events'] if e['r']>=19] for t in (s,s['ours'])],s
if __name__=='__main__':
    target,ref=run(0,False)
    for delay,partial in [(5,False),(15,False),(35,False),(35,True),(92,False),(115,False),(180,False),(259,False)]:
        before,_=run(delay,False,partial)
        after,s=run(delay,True,partial)
        print(delay,partial,tuple(map(len,before)),tuple(map(len,after)),s['nameRecovered'],len(s['unassignedMeds']))
        for actual,expected in zip(after,target):
            if actual!=expected:print('diff',Counter(actual)-Counter(expected),Counter(expected)-Counter(actual))
        assert after==target
        if delay==92:assert [(e['r'],e['by'],e['drug']) for e in s['reassignedMeds']]==[(21,'鹿力','还灵散')]
        assert {(e['r'],e['by'],e['drug']) for e in s['unassignedMeds']}=={(e['r'],e['by'],e['drug']) for e in ref['unassignedMeds']}
