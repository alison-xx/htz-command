"""本机录像锚点和合成边界条件分开验证，不从测试中产生训练数据。"""
from 双场复核 import original,reviewed
from 自动战术 import plan,seed
from 战术账本 import ledger,initial
from 血怒校验 import samples,single_gain,allied_max
from 面板估算 import infer,panel_estimate
from 角色样本 import bounds
from copy import deepcopy
def real():
    s=original(1);observed=s['shiftReadings']
    assert [(e['t'],e['rage']) for e in observed if e['i']==4]==[('23:05:09',29),('23:05:24',39)]
    assert [e['v'] for e in s['ours']['events'] if e['r']==20 and e['k']=='伤害' and e['i']==4]==['1240']
    assert [e['rage'] for e in observed if e['i']==2]==[44,56,76]
    assert not samples(s) # 旧档没有原始时间戳、血条等必需项，不能冒充实时自动对照
    assert infer(dict(s,rd=15),2)['cap'][0]==9534
    assert infer(dict(s,rd=18),1)['hp']==(5303,5303)
    blind=dict(s,rd=18,events=[e for e in s['events'] if not e.get('note','').startswith('对手反馈')])
    print('对手反馈留出',infer(blind,2)['rage'])
    assert infer(blind,2)['weak_rage'] and '高怒' not in plan(blind,*ledger(blind))
    b=original(2);assert not samples(b)
    assert [x['rage'] for x in b['portraitHistory'] if x['r']==22]==[86,97]
    assert any(e['r']==22 and e['i']==4 and e.get('v')=='762' for e in b['ours']['events'])
    for role,hit,delta in [('封五庄',1240,10),('普陀',1297,12),('力五庄',762,11),('普陀',2029,24),('普陀',1318,16),('魔王',394,7)]:
        (lo,hi),point=single_gain(role,(hit,hit),bounds(role))
        assert lo<=delta<=hi
        print(role,hit,(lo,hi),point,delta)
def boundaries():
    state=dict(rd=3,shiftReadings=[],ours=dict(events=[],schools=['普陀']*5))
    for r in [1,2,3]:
        for dt,amount,hp in [(0,44,82),(8,56,71)]:
            state['shiftReadings'].append(dict(ts=100*r+dt,r=r,i=0,rage=amount,hpPct=hp,actor='队友甲',hw=5))
        state['ours']['events'].append(dict(k='伤害',ts=r*100+6,r=r,i=0,v='1297',note='战况自动'))
    pairs=samples(state)
    assert len(pairs)==3 and allied_max(pairs,0)==(9264,16213)
    assert allied_max(pairs[:1],0) is None
    for change in [dict(i=2),dict(r=1),dict(rage=150),dict(rage=86),dict(actor='其他'),dict(hw=9),dict(hpPct=None),dict(ts=339)]:
        t=deepcopy(state);t['shiftReadings'][-1].update(change)
        assert len(samples(t))==2,change
    for k in ['回血','伤害','特技','加怒','用药','复活']:
        t=deepcopy(state);t['ours']['events'].append(dict(k=k,r=3,i=0,ts=305))
        assert len(samples(t))==2,k
    assert len(samples(dict(state,rageHazards=[304])))==2
    assert len(samples(dict(state,partial=True)))==2
    assert len(samples(dict(state,logGap=2)))==1
    s=initial();s.update(autoEst=True,rd=1,names=['普陀']*5,schools=['普陀']*5)
    s['events']=list(seed(s['names'],1))+[dict(r=1,i=0,k='伤害',v='14000')]
    assert infer(s,0)['conflict'] and '低血' not in plan(s,*ledger(s))
    s['events']+=[dict(r=1,i=0,k='倒地'),dict(r=1,i=0,k='复活',v='1018'),dict(r=1,i=0,k='回血',v='500')]
    q=infer(s,0);assert q['hp']==(1518,1518) and q['rage']==(0,0) and not q['extra']
    s['events'].append(dict(r=1,i=0,k='伤害',v='1297',noRage=True))
    assert infer(s,0)['rage']==(0,0)
    from 自动战术 import parse
    s.update(names=['灵月']*5,schools=['灵月']*5)
    s['events']=parse('星月消耗了2个灵印，获得了18点愤怒',{'星月':0},1)
    assert len(s['events'])==1 and infer(s,0)['rage']==(18,68) and not infer(s,0)['extra']
    s['events']=parse('星月消耗了2个灵印',{'星月':0},1)
    assert infer(s,0)['weak_rage'] and infer(s,0)['rage'][0]==0
    s['events']=parse('星月受到了1297点伤害，因此获得了12点愤怒',{'星月':0},1)
    assert infer(s,0)['rage']==(12,62)
    s['events'][0].pop('noRage')
    assert infer(s,0)['rage']==(12,62)
    s['events']=parse('星月使用了[法术反制]',{'星月':0},1)
    assert '反制' in plan(s,*ledger(s))
    for name,cost in [('五雷连诛','64-80'),('群体净心','116-145'),('群体清心','80-100'),('天地护法','120-150'),('法术反制','72-90')]:
        e=parse(f'星月使用了[{name}]',{'星月':0},1)[0]
        assert e['v']==cost
    assert not parse('星月使用了[守护之光]',{'星月':0},1)
    base=dict(r=1,i=0,k='校准',values=dict(rage='135'),note='人工')
    s['events']=[base]+parse('星月使用了[五雷连诛]，消耗了72点愤怒',{'星月':0},1)
    assert infer(s,0)['rage']==(63,63)
    s['events']=[base,dict(r=1,i=0,k='特技',v='',label='五雷连诛',note='战况自动')]
    assert infer(s,0)['rage']==(55,71)
    s['events'][-1].update(note='手动',v='70')
    assert infer(s,0)['rage']==(65,65)
    # 155 届 R9 的数值重演，不把结算前的复起当成下一轮可行动。
    s['events']=[dict(i=0,r=1,k='倒地'),dict(i=0,r=1,k='复活',v='1100'),dict(i=0,r=1,k='伤害',v='1142')]
    assert '回合末' in plan(s,*ledger(s)) and infer(s,0)['conflict']
    s['events'].append(dict(i=0,r=1,k='倒地'))
    assert infer(s,0)['down'] and infer(s,0)['rage']==(0,0)
def split_lines():
    from 自动战术 import parse
    from 战况识别 import Reader
    def lines(t):
        return [e for line in Reader.combat_lines(t) for e in parse(line,{'队员甲':0,'队员乙':1},3)]
    a=lines('队员甲复活了，队员乙恢复了1200点气血')
    assert [(e['i'],e['v']) for e in a if e['k']=='复活']==[(0,'')]
    assert sum(int(e.get('v') or 0) for e in a)==1200
    a=lines('队员甲复活了，恢复了1200点气血，队员甲又恢复了800点气血')
    assert [(e['k'],e['v']) for e in a]==[('复活','1200'),('回血','800')]
    s=initial();s.update(rd=3,schools=['五庄']*5,names=['五庄']*5,autoEst=True)
    s['events']=[dict(e,ts=100+j) for j,e in enumerate(lines('队员乙对队员甲使用了[枯木逢春]。队员甲恢复了2200点气血。队员甲获得了40点愤怒'))]
    assert infer(s,0)['rage']==(40,40) and infer(s,0)['hp']==(2200,2200)
    assert ledger(s)[0][0]['rage']==(40,40)
    s['events'][-1]['ts']=108
    assert infer(s,0)['rage']==(80,115)
    s['events'][-1].update(ts=102,label='灵印明文')
    assert infer(s,0)['rage']==(80,115)
    drink=dict(r=3,k='用药',i=0,drug='女儿红')
    fall=dict(r=3,k='倒地',i=0)
    up=dict(r=3,k='复活',i=0,v='6000')
    s['events']=[drink,fall,up]
    assert '喝酒' not in plan(s,*ledger(s)) and infer(s,0)['rage']==(0,0)
    s['events']=[fall,up,drink]
    assert '喝酒' in plan(s,*ledger(s))
if __name__=='__main__':
    real();boundaries();split_lines();print('PASS')
