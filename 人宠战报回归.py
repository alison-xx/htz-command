from 自动战术 import parse,norm
from 战报跟踪 import tail_lines,backfill,page
from 自动跟读 import Match,paired_lines
from 分位回归 import original,assignments,ledger
from 面板估算 import infer
from pathlib import Path
import json
def test():
    from 自动跟读 import pet_key
    assert pet_key('千速2382隐身')=='千速2382隐身'
    assert parse('普陀甲召唤了千速2382隐身',{'普陀甲':2},1)[0]['petname']=='千速2382隐身'
    line='普陀甲恢复了1023点气血'
    for log_first in (True,False):
        match=Match();match.aliases={'普陀甲':2}
        vals=[(2,'回血','1023')]
        events=match.lines([line],18)[0] if log_first else []
        events+=match.floating(vals,18)+match.floating(vals,18)
        events+=match.lines([line,line],18)[0]
        assert len(events)==2,events
        match.prev.clear()
        assert len(match.lines([line],19)[0])==1
    a,b=Match(),Match()
    a.aliases={'普陀甲':2};b.aliases={'队员甲':1}
    old=['普陀甲受到922点伤害','队员甲受到320点伤害']
    text='。'.join(old+['普陀甲使用了[莲心琉璃]','第18回合','普陀甲受到了482点伤害'])
    st={'events':[],'ours':{'events':[]}}
    first,mine,_,_=paired_lines(a,b,old,17,st)
    assert len(first)==len(mine)==1
    assert not tail_lines(text,18,[]) and not tail_lines(text,19,old)
    tail=tail_lines(text,18,old)
    assert len(tail)==3 and len(tail_lines('第17回合'+text,18,[]))==3
    for n in range(2):
        u,v=backfill(st,a,b,tail,17,100)
        assert len(u)==1-n and not v
    assert st['events'][0]['label']=='莲心琉璃'
    assert len(page(text,18)[1])==1
    s=original(1);s['rd']=18
    assert infer(s,2)['audit']['trial']==(71,150)
    s['events']=[e for e in s['events'] if not e.get('note','').startswith('对手反馈')]
    assert infer(s,2)['trial']==(71,150)
    s=original(2);s['rd']=19
    aa,bb=Match(),Match()
    for team,m in [(s,aa),(s['ours'],bb)]:
        m.aliases={norm(n):int(i) for i,n in team['actors'].items()}
        for e in team['events']:
            if e['r']<=18:m.bind_summon(e)
    identified=[]
    for line in Path('对局/战报-2026-12-22T231822.jsonl').read_text('utf8').splitlines():
        d=json.loads(line)
        if d['source']=='标题':aa.prev.clear();bb.prev.clear()
        _,mine,_,_=paired_lines(aa,bb,d['lines'],d['r'],{})
        identified.extend(e for e in mine if e['k']=='宠行动')
    assert any(e['i']==4 and e['label']=='焚焰' and e['kind']=='法' for e in identified)
    print('原战报宠物动作',[(e['r'],e['i']+1,e['label']) for e in identified])
    s=original(1);s['rd']=19
    team=s['ours'];ev=team['events']=[]
    for j,skill in enumerate(['蛇影狂袭','雷光闪','盾气']):
        ev.extend(parse('鹿力对队员甲使用了['+skill+']',{'鹿力':5+j,'队员甲':1},18))
    def jobs(bars=None):return assignments(s,ledger(s)[0],bars)['actions']
    assert [x['petType'] for x in jobs()[:3]]==['攻宠','法宠','盾宠?']
    assert jobs([100,12,100,100,100])[2]['petDrug']=='血还丹'
    ev.append(dict(i=4,r=19,k='倒地'))
    t=jobs()
    assert t[2]['petTarget']==4 and t[2]['petDrug']=='九转' and sum(x.get('petDrug')=='九转' for x in t)==1
    ev.append(dict(i=4,r=19,k='拉起待核'))
    assert not any(x.get('petDrug')=='九转' or '救我5' in x['act'] for x in jobs())
    assert '核起身' in jobs()[4]['act']
    ev.pop()
    ev.append(dict(i=2,r=19,k='校准',values={'med':'0'}))
    assert not jobs()[2].get('petDrug')
    ev.append(dict(i=1,r=19,k='出宠',petname='鹿力'))
    assert jobs()[1]['petType']=='待辨' and '新出' in jobs()[1]['pet']
    a,b=Match(),Match()
    for m in (a,b):m.bind_summon(dict(i=1,k='出宠',petname='鹿力'))
    assert not any(paired_lines(a,b,['鹿力使用了[雷光闪]'],3,{})[:2])
    a,b=Match(),Match()
    b.aliases={'鳄甲乙':2}
    short='对鳐甲乙使用了[霹雳]，甲乙受到了644点伤害'
    assert not paired_lines(a,b,['甲乙受到了737点伤害'],20,{})[1]
    assert paired_lines(a,b,[short],24,{})[1][0]['pairedName']
    assert not paired_lines(a,b,[short],24,{})[1]
    a.bind_summon(dict(i=1,k='出宠',petname='小甲乙'))
    assert not paired_lines(a,b,[short],26,{})[1]
    assert [x['k'] for x in parse('队员甲恢复了500点气血，队员甲受到了800点伤害，队员甲增加了12点愤怒，队员甲减少了60点愤怒',{'队员甲':1},7)]==['回血','伤害','加怒','减怒']
    print('跨轮补记、去重、人员与宠物分工通过')
if __name__=='__main__':test()
