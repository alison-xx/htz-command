"""只使用本机的两场归档和隔离账本，不启动游戏。"""
import json
from pathlib import Path
from 双场复核 import original,reviewed,root
from 自动跟读 import Match,paired_lines
from 自动战术 import parse,seed,norm,plan
from 战术账本 import ledger,initial,ordered_events
from 面板估算 import infer
from 战报跟踪 import content_key
from 战报恢复 import Watch
def test_replay():
    for n in (1,2):
        s=reviewed(n)
        pics=json.loads((root/f'录像{n}'/'索引.json').read_text(encoding='utf8'))
        assert set(p['r'] for p in pics)==set(range(1,s['rd']+1))
        assert all((root/f'录像{n}'/p['file']).exists() for p in pics)
        for r in range(1,s['rd']+1):
            part=dict(s,rd=r)
            for i,row in enumerate(ledger(part)[0]):
                q=infer(part,i)
                assert 0<=q['rage'][0]<=q['rage'][1]<=150 and 0<=q['hp'][0]<=q['hp'][1]
                assert row['net']==row['damage']-row['healing']
                assert row['turn']==sum(a-b for j,(a,b) in row['rounds'].items() if j==r)
    a=reviewed(1);a['rd']=18
    assert infer(a,1)['hp']==(5303,5303) and infer(a,1)['rage']==(0,0)
    assert infer(a,2)['rage']==(68,68)
    a['events']=[e for e in a['events'] if not e.get('note','').startswith('对手反馈')]
    q=infer(a,2);assert q['rage']!=(68,68) and q['weak_rage']
    print('R18 PT holdout',q['rage'])
    assert '高怒' not in plan(a,*ledger(a))
    a['rd']=19;assert infer(a,1)['hp']==(5075,6071)
    s=reviewed(2);assert infer(s,1)['rage']==(24,38)
    assert [p['med'][1] for p in ledger(s)[0]]==[9,7,8,10,8]
    assert ledger(s)[0][2]['rounds'][21][1]==1781
def test_logs():
    s=original(2);m,a=Match(),Match()
    for mem,q in ((m,s),(a,s['ours'])):
        mem.aliases={norm(n):int(i) for i,n in q['actors'].items()}
        for e in q['events']:
            if e['r']<=18:mem.bind_summon(e)
    raw=next(Path('对局').glob('战报-2026-12-22T231822.jsonl')).read_text(encoding='utf-8-sig').splitlines()
    hits=[];allies=[];notes={}
    for t in raw:
        d=json.loads(t)
        if d['source']=='标题':m.prev.clear();a.prev.clear()
        acts,mine,_,_=paired_lines(m,a,d['lines'],d['r'],notes)
        hits.extend(acts);allies.extend(mine)
    meds=[(e['r'],e['i']+1,e['drug']) for e in hits if e['k']=='用药']
    print(len(raw),'screens',meds)
    assert len(meds)==6 and [r for r,i,k in meds if i==2]==[20,22]
    assert [q['r'] for q in notes['unassignedMeds'] if q['by']=='鹿力']==[21,23,24]
    assert [x['r'] for x in allies if x['k']=='用药' and x['drug']=='珍露酒']==[20,24]
    assert len([e for e in hits if e['k']=='回血' and e['v']=='1781'])==1
def test_cases():
    b=initial();b.update(autoEst=True,rd=4,names=['力五庄','普陀','灵月','魔王','天宫'])
    base=list(seed(b['names'],1));b['events']=base.copy()
    a={'队员甲':0,'队员乙':2}
    for t in ['队员甲倒地了','队员乙对队员甲使用了[枯木逢春]，队员甲恢复了2300点气血，队员甲获得了40点愤怒']:
        b['events'].extend(parse(t,a,4))
    assert infer(b,0)['rage']==(40,40) and ledger(b)[0][0]['hp']==(2300,2300)
    b['events']=base+parse('队员甲倒地了',a,4)+parse('队员乙对队员甲使用了枯木逢春',a,4)
    assert infer(b,0)['rage']==(40,75)
    b['events']=base+[dict(k='用药',i=1,drug=k,r=3,by='鹿力') for k in ['珍露酒']*2+['蛇胆酒']+['金创药']*6+['小蓝']*20]
    assert ledger(b)[0][1]['med']==(5,5)
    x,y=Match(),Match();x.aliases={'队员甲':1};y.aliases={'队员乙':0}
    x.bind_summon(dict(k='出宠',i=1,petname='鹿力2'));y.bind_summon(dict(k='出宠',i=0,petname='鹿力'))
    state={}
    for j in range(2):
        e,f,_,_=paired_lines(x,y,['鹿力使用血还丹·擂，为队员甲恢复了2431点气血'],4,state)
        assert not any(z['k']=='用药' for z in e+f)
        if not j:assert e[0]['k']=='回血'
    assert len(state['unassignedMeds'])==1
    assert content_key('内容',['莉娜：受到12点伤害'])==content_key('内容',['莉娜，受到12点伤害'])
    assert content_key('内容',['莉娜受到12点伤害'])!=content_key('内容',['莉娜受到13点伤害'])
    w=Watch();ctx=(1,1,9)
    assert not w.update(ctx,None,'未展开',7,0) and w.update(ctx,None,'未展开',7,2)=='未展开'
if __name__=='__main__':
    test_replay();test_logs();test_cases();print('PASS')
