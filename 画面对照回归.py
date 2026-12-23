"""真实画面候选和手造事件分开。观战净差不写入正式战斗日志。"""
from 自动战术 import parse
from 战术账本 import initial,ledger
from 面板估算 import infer
from 分位指挥 import assignments
from 血怒校验 import single_gain
from 角色样本 import bounds
from 双场复核 import original
from 怒装推断 import BASE,cost
def check():
    # 只验证画面里的净变化能被范围解释，不假定参赛号满血与装备。
    for role,dmg,delta in [('地府',2481,24),('龙宫',588,10)]:
        interval,ref=single_gain(role,(dmg,dmg),bounds(role))
        assert interval[0]<=delta<=interval[1]
        print(role,dmg,interval,ref,delta)
    for label,before,after in [('止戈',40,4),('激励',51,19),('守护',38,6),('迟滞',40,8),('法术反制',80,8)]:
        assert before-after in cost(BASE[label],80)
    s=initial();s.update(names=['地府']*5,schools=['地府']*5,events=[],rd=1)
    def line(text,r):return parse('小星'+text,{'小星':0,'小月':1},r)
    assert not line('使用了止戈失败',1) and not line('未能使用了激励',1)
    for t in ['使用了止戈(消耗愤怒36点)','使用了止戈，实际耗怒36','使用了[止戈]，消耗了36点愤怒']:
        e=line(t,1)[0];assert e['actualCost'] and e['v']=='36'
    s['events']=line('受到了2200点伤害，因此获得了24点愤怒',1)
    assert not infer(s,0)['linked']
    s['events']+=line('受到了1600点伤害，因此获得了16点愤怒',2)
    assert not infer(s,0)['linked']
    s['rd']=2
    v=infer(s,0)
    assert v['linked']==2 and v['rage']==(40,90)
    assert v['cap'][0]<=11000<=v['cap'][1] and v['hp'][0]<=7200<=v['hp'][1]
    assert not infer(dict(s,partial=True),0)['linked']
    assert not infer(s,1)['linked']
    s['events'].insert(0,dict(r=1,i=0,k='校准',values={'rage':'140'}))
    assert not infer(s,0)['linked'] and infer(s,0)['rage']==(150,150)
    s=original(1);s.update(rd=5,events=[dict(k='特技',i=2,r=1,side='敌',label='天地护法',v='120-150'),
        dict(k='校准',i=2,r=4,values={'rage':'115'})])
    s['ours'].update(schools=['鬼谷','封五庄','普陀','灵月','力五庄'],events=[])
    def team():return assignments(s,ledger(s)[0])
    a=team();assert '送怒' in a['goal'] and '单清' in a['actions'][0]['act']
    s['events']=[dict(k='校准',i=2,r=4,values={'hp':'1000'}),dict(k='特技',i=1,r=4,side='敌',label='止戈',v='36')]
    a=team();assert '主点' in a['actions'][0]['act'] and '查止戈' in a['actions'][4]['act']
    s['rd']=6
    assert '主点' in team()['actions'][4]['act']
    s['events']=[];s['schools']=['龙宫','魔王','无量','灵月','方寸']
    s['ours']['events']=[dict(k='特技',side='敌',label='法术反制',r=2,i=3,v='72',actualCost=True)]
    s.update(shift={'6':{'3':80}},shiftReadings=[])
    assert '反制' not in team()['actions'][3]['act']
    s['ours']['events'].append(dict(k='特技',side='敌',label='激励',r=3,i=3,v='32',actualCost=True))
    assert '反制' in team()['actions'][3]['act']
    s['shift']['6']['3']=71
    assert '反制' not in team()['actions'][3]['act']
    print('受击、净差、耗怒解析、同人交叉、送怒与临场换手检查通过')
if __name__=='__main__':check()
