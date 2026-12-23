from 双场复核 import original
from 分位指挥 import assignments
from 战术账本 import ledger

def check():
    count=0
    for num in (1,2):
        s=original(num)
        for r in range(1,s['rd']+1):
            s['rd']=r
            rows=ledger(s)[0]
            a=assignments(s,rows)
            assert len(a['actions'])==5
            for job in a['actions']:
                j=job['foe']
                assert j is None or not (rows[j]['down'] or rows[j].get('pendingRaise'))
                if s.get('partial') and j is not None:assert job['act'].startswith('核实后')
            count+=1
    s['rd']=19
    def jobs(bars=None):return assignments(s,ledger(s)[0],bars)['actions']
    team=jobs()
    assert '力五庄' in team[4]['title'] and '封五庄' in team[1]['title']
    assert all(team[i]['tag']=='已动' and team[i]['foe'] is None for i in (4,1,3))
    assert '穿云斩' in team[4]['act'] and '袖里乾坤' in team[1]['act'] and '莲心琉璃' in team[3]['act']
    assert '补血' not in jobs([100,18,100,100,100])[3]['act']
    # 同阵容未行动，保留原有的选人和救援检查。
    from 分位指挥 import roles
    s['ours']['schools']=roles(s['ours'],19)
    s['ours']['events']=[e for e in s['ours']['events'] if e['r']<19]
    team=jobs()
    assert team[4]['foe']==3 and team[1]['foe']==0
    assert '补血我2' in jobs([100,18,100,100,100])[3]['act']
    assert '补血' not in jobs([100]*5)[3]['act'] and '补血' not in jobs()[3]['act']
    s['ours']['events'].append(dict(r=19,k='倒地',i=1))
    assert jobs()[1]['tag']=='待起' and '救我2' in jobs()[3]['act']
    s['ours']['events'].append(dict(r=19,k='复活',i=1))
    assert jobs()[1]['tag']=='限制'
    print(count,'回合分位回归通过，含漏报、低血、满血、倒地和拉起分支')
if __name__=='__main__':check()
