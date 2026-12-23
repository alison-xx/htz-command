"""同一局同一站位的耗怒证据。基准表见叶子猪 2025-01 实测和官网 28149、20583、19629。"""
from 自动战术 import BASE_COST
from 战术账本 import span
BASE={k:v for v,skills in BASE_COST.items() for k in skills.split()}
def cost(base,rate):
    return base*rate//100,(base*rate+99)//100

def gear(events,i,role):
    votes={}
    if '天魔' not in role:
        for e in events:
            if e['i']!=i or e['k']!='特技' or not e.get('actualCost') or e.get('side','敌')!='敌':continue
            v=span(e.get('v'));base=BASE.get(e.get('label'))
            if not base or not v or v[0]!=v[1]:continue
            hits={r for r in (80,85,100) if v[0] in cost(base,r)}
            votes.setdefault(e['r'],set()).update(hits or {0})
    pool=set().union(*votes.values())
    stable=len(votes)>=2 and len(pool)==1 and 0 not in pool
    rate=next(iter(pool)) if stable else None
    hint={80:'耗怒约八折',85:'耗怒约八五折',100:'未见特技减耗'}.get(rate,'减耗待核' if not votes else '减耗证据不足')
    return rate,hint

def variants(hit,cap,rate=None):
    """仅按实测分档估算受击，不给已有卦象的宽区间再乘倍率。"""
    if not hit or hit[0]<=0 or not cap or cap[0]<=0:return {}
    lo=100*hit[0]/cap[1];hi=100*hit[1]/cap[0]
    if hi>=40:return {}
    rows=[(0,3,1,2,1),(3,5,5,6,6),(5,10,10,11,12),(10,15,15,17,18),
          (15,20,20,22,25),(20,25,25,27,31),(25,30,30,33,37),(30,40,35,38,43)]
    return {name:(max(1,min(vals)-1),max(vals)+1) for j,name in enumerate(('常规','坎坎','震怒'),2)
            if not (rate==80 and j==4) for vals in [[x[j] for x in rows if hi>=x[0] and lo<=x[1]]]}


def linked_cap(events,i,cap,rate,gap):
    """同场至少两轮受击明文约束血量。净变化、封顶、缺行及带增益歧义的样本不使用。"""
    if not cap[0] or cap[0]==cap[1]:return cap,0
    pairs=[];last=None
    for e in events:
        if e['i']!=i or e['r']<=gap:continue
        if e['k']=='校准' and e.get('values',{}).get('cap'):return cap,0
        if e['k']=='加怒' and e.get('label')=='受击明文' and last and last.get('noRage') and last['r']==e['r'] and last.get('v')==e.get('hitValue'):
            h=span(e.get('hitValue'));d=span(e.get('v'))
            if h and d and h[0]==h[1] and 0<h[0]<.4*cap[0] and 3<d[0]==d[1]<=44:
                pairs.append((e['r'],h[0],d[0]))
        last=e if e['k']=='伤害' else None
    if len({r for r,_,_ in pairs})<2:return cap,0
    # 使用同一种增怒配置交叉验证，血条只作区间。10%附近保留历史角色观测到的低档。
    blocks=[]
    for lo in range(cap[0],cap[1]+1,100):
        hi=min(cap[1],lo+99)
        options={'常规','坎坎','震怒'}
        for _,hit,delta in pairs:
            trial=variants((hit,hit),(lo,hi),rate)
            if .09*lo<=hit<=.12*hi and 9<=delta<=13:continue
            options.intersection_update(k for k,(a,b) in trial.items() if a-1<=delta<=b+1)
            if not options:break
        if options:blocks.append((lo,hi))
    if not blocks:return cap,0
    refined=(blocks[0][0],blocks[-1][1])
    return (refined,len(pairs)) if refined!=cap else (cap,0)
