from 怒装推断 import gear,variants,cost
from 面板估算 import infer
from 血怒校验 import samples
from 分位指挥 import assignments
from 战术账本 import ledger
from 双场复核 import original
from copy import deepcopy
def check():
    def skill(r,v,who=0):
        return dict(r=r,i=who,k='特技',side='敌',label='绵里藏针',actualCost=True,v=str(v))
    for amount,rate in [(32,80),(34,85),(40,100)]:
        a=[skill(1,amount),skill(2,amount)]
        assert gear(a,0,'普陀')[0]==rate and gear(a,0,'天魔')[0] is None
        assert gear(a[:1]*2,0,'普陀')[0] is None
        assert gear(a+[skill(3,33)],0,'普陀')[0] is None
    assert cost(150,85)==(127,128) and cost(150,80)==(120,120)
    assert '震怒' not in variants((800,800),(10000,10000),80)
    assert variants((800,800),(10000,10000))['坎坎']==(10,12)
    s=original(1);s['rd']=3
    s['events']=[skill(1,32),skill(2,32),dict(k='校准',i=0,r=3,values=dict(rage='140',hp='9000')),dict(k='特技',label='天地护法',v='120-150',r=3,i=0)]
    assert infer(s,0)['rage']==(20,20)
    s['events'].append(dict(k='回血',i=0,r=3,v='100'))
    assert infer(s,0)['hp'][0]>=9000
    s['events'].append(dict(k='校准',i=0,r=3,values=dict(rage='130')))
    s['ours']['schools'][1]='封五庄'
    assert '天地护法' not in assignments(s,ledger(s)[0])['actions'][1]['alt']
    s['rd']=4
    assert '天地护法' in assignments(s,ledger(s)[0])['actions'][1]['alt']
    s['rd']=3
    s['events']=[dict(r=2,i=0,k='倒地'),dict(r=3,i=0,k='复活',v='',label='最迟R3已站立')]
    assert infer(s,0)['rage']==(0,150)
    data=dict(rd=2,ours=dict(schools=['普陀'],events=[dict(r=1,i=0,k='伤害',v='1297',note='战况自动',ts=54)]),
        shiftReadings=[dict(ts=t,hw=18,i=0,r=r,actor='甲',rage=v,hpPct=h) for t,r,v,h in [(10,1,44,100),(83,2,56,89)]],
        barHistory=[dict(hw=18,ts=53,hpPct=[100]),dict(hw=18,ts=54,hpPct=[89])])
    assert samples(data)[0]['delta']==12
    for extra in ('用药','复活','伤害','特技'):
        bad=deepcopy(data);bad['ours']['events'].append(dict(r=1,i=0,k=extra,ts=64))
        assert not samples(bad)
    print('怒装 / 跨轮 / 血线 / 特技预警通过')
if __name__=='__main__':check()
