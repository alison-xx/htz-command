from 分位指挥 import assignments
from 双场复核 import original
from 战术账本 import ledger

def check():
    s=original(2)
    s.update(rd=4,events=[],partial=False,logGap=0,start=1,schools=['魔王','龙宫','无量','方寸','灵月'])
    s['names']=s['schools'].copy()
    team=s['ours']
    team.update(schools=['鬼谷','封五庄','灵月','普陀','力五庄'],events=[])
    def run(bars=None):
        return assignments(s,ledger(s)[0],bars)
    def act(i):return run()['actions'][i]['act']
    def spell(i,key,r=1):
        return dict(r=r,i=i,k='特技',label=key,side='敌',ts=12*r)
    s['shift']={'4':{'1':40,'2':150}}
    s['shiftReadings']=[dict(r=4,i=i,actor=team['actors'][str(i)],rage=v,ts=90) for i,v in [(1,40),(2,150)]]
    assert '天地' not in act(2)
    team['events']=[spell(2,'天地护法')]
    assert '天地' in act(2)
    team['events'].append(dict(r=4,k='伤害',i=2,ts=92))
    assert '天地' not in act(2)
    team['events'].pop()
    assert '天地' not in run([100,100,100,100,23])['actions'][2]['act']
    team['events'].append(spell(1,'绵里藏针'))
    s['events']=[dict(r=3,k='校准',i=2,values=dict(rage='122'))]
    assert '绵里' in act(1) and '敌3' in act(1)
    s['shiftReadings'][0]['actor']='其他人'
    assert '绵里' not in act(1)
    s['shiftReadings'][0]['actor']=team['actors']['1']
    s['events'].append(dict(r=3,k='校准',i=4,values=dict(hp='1100')))
    assert '主点敌5' in act(4) and '补刀敌5' in act(0)
    s['events'].append(spell(3,'法术反制',3))
    assert '补刀' not in act(0)
    team['events'].append(dict(r=4,k='倒地',i=4))
    assert '救我5' in act(3) and '起后接血我5' in act(2) and '倒地' in act(4)
    s['partial']=True
    assert not any('主点' in x['act'] for x in run()['actions'])
    print('双法、实怒、错人、反制、转火、倒地、缺报通过')
if __name__=='__main__':check()
