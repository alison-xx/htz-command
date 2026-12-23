"""同人同回合的血条、伤害和怒气对照。只使用已经看见的读数。"""
from collections import defaultdict
from statistics import median
from math import floor,ceil
from 角色样本 import SAMPLES
from 自动战术 import gain

def single_gain(role,hit,cap,observed=()):
    """返回增量范围和参考值。参考值只用于显示本轮增量，不能触发高怒指令。"""
    if not hit or not cap or cap[0]<=0 or hit[1]<=0:return (0,0),0
    low,high=gain(hit,cap)
    center=[x for x in SAMPLES.get(role,[]) if cap[0]<=x<=cap[1]]
    ref=median(center) if center else sum(cap)/2
    harm=sum(hit)/2
    pct=100*harm/ref
    a,b=gain((harm,harm),(ref,ref))
    typical=a+round((b-a)*.25)
    # 我方普陀 1297/+12、五庄 1240/+10。按样本满血约在10%分界附近。
    # 保留相邻档的可能性，避免在临界点把每一击都按高一档相加。
    left=100*hit[0]/cap[1];right=100*hit[1]/cap[0]
    if left<=12 and right>=9:
        low=min(low,10);high=max(high,12)
    if 9<=pct<=12:
        typical=round(11+max(0,pct-10))
    elif 12<pct<15:
        typical=round(12+(pct-12)*4/3)
    # 小额命中横跨 5% 档时，用同门派满血样本的分档比例平滑参考，区间仍保留两侧。
    if len(center)>=5 and left<5<right and 4<=pct<=6:
        typical=round(sum(5 if 100*harm/n<5 else 10 for n in center)/len(center))
    # 至少三次、跨两轮，限定同门派与相近掉血比例。不跨队复制血量或装备。
    near=[e for e in observed if e['role']==role and abs(e['drop']-pct)<=1.6]
    if len(near)>=3 and len({e['r'] for e in near})>=2:
        m=median(e['delta'] for e in near)
        typical=round(.6*typical+.4*m)
        low=min(low,max(0,floor(m)-1));high=max(high,min(150,ceil(m)+1))
    # 同一受击比例跨门派参考。只校正提示值，保留未识别卦象的边界。
    elif observed:
        pool=[e for e in observed if abs(e['drop']-pct)<=1.25 and low<=e['delta']<=high]
        ids={e.get('i') for e in pool}
        if len(pool)>=4 and len(ids)>=2 and len({e['r'] for e in pool})>=3:
            per_actor=[median(e['delta'] for e in pool if e.get('i')==idx) for idx in ids]
            typical=round(.65*typical+.35*median(per_actor))
    return (low,high),max(low,min(high,typical))

def samples(s):
    """只有同一目标一次受击能解释整个变化时才入样。头像数值没有站位，不参加拟合。"""
    ours=s.get('ours',{});roles=ours.get('schools',[])
    from 战术账本 import missed
    holes=missed(s)
    groups=defaultdict(list);events=defaultdict(list)
    for e in ours.get('events',[]):
        if e['k'] in ('伤害','特技','加怒','减怒','用药','倒地','复活','回血','拉起待核','灵印消耗'):
            events[e['r'],e['i']].append(e)
    for e in s.get('shiftReadings',[]):
        if e.get('ts') and e['r']<=s['rd']:groups[e['r'],e['i']].append(e)
    ok=[]
    for (r,i),arr in groups.items():
        if r in holes or (r==s['rd'] and s.get('partial')):continue
        if i>=len(roles) or roles[i]=='待辨':continue
        arr=sorted(arr,key=lambda q:q['ts'])
        nxt=groups.get((r+1,i),[])
        if nxt and r+1 not in holes and not (r+1==s['rd'] and s.get('partial')):
            arr=arr+[min(nxt,key=lambda z:z['ts'])]
        for l,u in zip(arr,arr[1:]):
            cross=u['r']!=r
            if cross and (not l.get('hw') or not s.get('barHistory')):continue
            if not (0<u['ts']-l['ts']<=(110 if cross else 24) and 0<l['rage']<u['rage']<150):continue
            if not l.get('hpPct') or not u.get('hpPct') or l.get('note') or u.get('note'):continue
            if l.get('hw')!=u.get('hw') or l.get('actor')!=u.get('actor'):continue
            if not l.get('actor'):continue
            drop=l['hpPct']-u['hpPct'];delta=u['rage']-l['rage']
            if drop<6 or u['hpPct']<4:continue
            same=events[r,i]+(events[r+1,i] if cross else [])
            if cross:
                # 跨轮只保留连续的同窗血条。漏读、回血或二次大跳均不入样。
                trace=[h for h in s['barHistory'] if h.get('hw')==l['hw'] and l['ts']<=h['ts']<=u['ts']]
                trail=[l['hpPct']]+[h['hpPct'][i] for h in trace]+[u['hpPct']]
                if not trace or any(not v for v in trail):continue
                jumps=[a-b for a,b in zip(trail,trail[1:])]
                if min(jumps)<-2 or sum(x>3 for x in jumps)!=1:continue
                times=[l['ts']]+[h['ts'] for h in trace]+[u['ts']]
                change=next(j for j,v in enumerate(jumps) if v>3)
            if any(not e.get('ts') for e in same):continue
            batch=[e for e in same if l['ts']-.6<=e['ts']<=u['ts']+.6]
            if len(batch)!=1 or batch[0]['k']!='伤害' or batch[0].get('noRage'):continue
            hit=batch[0]
            if hit['r']!=r or hit.get('pairedName'):continue
            if cross and not times[change]-2<=hit['ts']<=times[change+1]+3:continue
            if not (l['ts']<hit['ts']<=u['ts']+.6) or not str(hit.get('v','')).isdigit():continue
            if not hit.get('note','').startswith('战况'):continue
            if any(l['ts']-1<=t<=u['ts']+1 for t in s.get('rageHazards',[])):continue
            dmg=int(hit['v']);role=roles[i]
            if role=='五庄':
                kinds={e['role'] for e in ours.get('events',[]) if e['i']==i and e.get('role') and e['r']<=r}
                if len(kinds)==1:role=next(iter(kinds))
            # 38 像素血条，两端舍入，保留至少一格误差。
            lo=floor(100*dmg/(drop+3));hi=ceil(100*dmg/(drop-3))
            if max(lo,4000)>min(hi,20000):continue
            a,b=gain((dmg,dmg),(max(lo,4000),min(hi,20000)))
            if not max(1,a-4)<=delta<=b+4:continue
            ok.append(dict(r=r,endRound=u['r'],i=i,role=role,ts=hit['ts'],damage=dmg,drop=drop,delta=delta,
                start=l['rage'],end=u['rage'],cap=[max(lo,4000),min(hi,20000)]))
    return sorted(ok,key=lambda e:e['ts'])

def allied_max(pairs,i):
    group=[e for e in pairs if e['i']==i]
    if len(group)<2 or len({e['r'] for e in group})<2:return None
    low=max(e['cap'][0] for e in group);high=min(e['cap'][1] for e in group)
    return (low,high) if low<=high else None
