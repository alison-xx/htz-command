from 自动战术 import gain,pack
import re,math,copy,datetime,json
def initial():
    return dict(rd=1,names=['一号','二号','三号','四号','五号'],events=[],mode='150 常规',created=datetime.datetime.now().isoformat(timespec='seconds'),rate='',same=False)
def span(s):
    if s is None:return None
    s=str(s).strip().replace('～','-').replace('~','-').replace('–','-')
    if s in ['','?','？']:return None
    if not re.fullmatch(r'\d{1,6}(-\d{1,6})?',s):raise ValueError('请输入非负整数或区间，例如 6500-8200')
    a,*b=map(int,s.split('-'));b=b[0] if b else a
    if b<a:raise ValueError('区间应从低到高')
    return (a,b)
def fmt(x):
    if x is None:return '—'
    return str(x[0]) if x[0]==x[1] else f'{x[0]}~{x[1]}'
def plus(x,y,cap=None,sub=False):
    if x is None or y is None:return None
    a,b=x;l,h=y
    a,b=(a-h,b-l) if sub else (a+l,b+h)
    if cap:a,b=min(a,cap[0]),min(b,cap[1])
    return max(0,a),max(0,b)
def elapsed(e,r):
    n=r-e['r'];out=f"R{e['r']} {e['label']} +{n}轮"
    if e.get('dur'):out+=(' 余%d轮'%(e['dur']-n) if n<e['dur'] else ' 已结束')
    if e.get('cd'):out+=(' R%d可再用'%(e['r']+e['cd']) if n<e['cd'] else ' 间隔已到')
    return out
def missed(s):
    """正文不全的回合。旧存档只留最后一个缺轮时，此前各轮一并存疑。"""
    known=set(s.get('missingRounds',[]))|set(s.get('overflowRounds',[]))
    for last in (s.get('logGap',0),s.get('overflowRound',0)):
        if last and last not in known:known|=set(range(s.get('start',1),last+1))
    return known
def last_gap(s):
    # overflowRound 只见于旧存档，无从得知其余漏页回合，不能补读解除。
    return max([0,s.get('overflowRound',0),*s.get('missingRounds',[]),*s.get('overflowRounds',[])])
def recent_gap(s):
    """缺的是本轮或上一轮。派令要看这两轮的反制、法防、倒地和离场，更早的缺轮只影响估值。"""
    return bool(s.get('logGap') and s['logGap']>=s['rd']-1)
def rise_rage(e):
    return span(e.get('riseRage')) or ((40,75) if e.get('label')=='枯木逢春' else (0,0))
def ordered_events(s):
    # 药品、技能提示与绿色飘字由不同线程读到，按同一角色和回合匹配。
    ordered=sorted([e for e in s['events'] if e['r']<=s['rd']],key=lambda e:e['r'])
    from 自动战术 import observed_cost
    ordered=[observed_cost(e,(s.get('schools') or s['names'])[e['i']]) if e['k']=='特技' else e for e in ordered]
    down=set();watch={};recent={}
    for n,e in enumerate(ordered):
        i=e['i'];k=e['k'];r=e['r']
        if k=='加怒' and e.get('label')=='受击明文' and i in recent:
            old=ordered[recent[i]]
            if old['r']==r and old['k']=='伤害' and old.get('v')==e.get('hitValue'):
                ordered[recent[i]]=dict(old,noRage=True)
        if k in ('拉起待核','复活') and not e.get('v'):
            prior=recent.get(i)
            if prior is not None:
                z=ordered[prior]
                if z['r']==r and z['k']=='回血' and '飘字' in z.get('note','') and e.get('ts') and z.get('ts') and 0<=e['ts']-z['ts']<=2.5:
                    ordered[n]=dict(e,k='复活',v=z['v'],label=e.get('label') or e.get('drug','拉起'),note='起身实回·先读到飘字')
                    ordered[prior]=dict(z,k='已合并')
        if k in ('回血','倒地','复活','伤害','拉起待核','校准','本人行动','出宠','特技'):recent[i]=n
    # 同人同轮，枯木后紧邻的战报回怒替换技能先验。另一笔受击、技能或酒打断关联。
    rises={}
    for n,e in enumerate(ordered):
        i=e['i'];k=e['k']
        if k=='复活' and e.get('label')=='枯木逢春' and not e.get('riseRage'):
            rises[i]=n;continue
        if i not in rises or k=='已合并':continue
        j=rises[i];prev=ordered[j]
        if k=='回血' and not prev.get('v') and e['r']==prev['r']:continue
        rises.pop(i)
        if (k=='加怒' and not e.get('label') and e.get('note','').startswith('战况自动')
            and prev['r']==e['r'] and prev.get('ts') and e.get('ts') and 0<=e['ts']-prev['ts']<=2.5
            and str(e.get('v','')).isdigit() and 40<=int(e['v'])<=75):
            ordered[j]=dict(prev,riseRage=e['v'])
            ordered[n]=dict(e,k='已合并')
    # 九转未显示回血时，后续本人出招或出宠支持已起身。回量继续保留未知。
    pending={}
    for n,e in enumerate(ordered):
        i=e['i'];k=e['k']
        if k=='拉起待核':pending[i]=n
        elif k in ('倒地','复活','回血'):pending.pop(i,None)
        elif i in pending and (k in ('出宠','流派线索','本人行动') or (k=='特技' and e.get('side')=='敌')):
            idx=pending.pop(i);z=ordered[idx]
            ordered[idx]=dict(z,k='复活',v='',label=z.get('drug','拉起')+'·推定',note='后续本人行动·未见实回')
    # 先见无回量复活再读到同一动作的绿字时，在原位置补数。
    # 中间发生受击、用药或加减怒时，后面的治疗必须独立结算。
    waiting={}
    for j,e in enumerate(ordered):
        i=e['i'];k=e['k']
        if k in ('已合并','爪印'):continue
        at=waiting.pop(i,None)
        if at is not None and k=='回血' and span(e.get('v')) and span(e['v'])[0]>0:
            up=ordered[at]
            if up['r']==e['r'] and (not up.get('ts') or not e.get('ts') or 0<=e['ts']-up['ts']<=5):
                ordered[at]=dict(up,v=e['v'],note='起身实回·'+e.get('note',''))
                ordered[j]=dict(e,k='已合并')
        if k=='复活' and not e.get('v'):waiting[i]=j
    holes=missed(s);fell={}
    for e in ordered:
        i=e['i'];k=e['k'];r=e['r']
        if k=='已合并':continue
        # 倒地后隔着漏读的回合又亲自出手，说明在漏掉的正文里已被拉起。
        acting=k in ('出宠','召回','本人行动','流派线索') or (k=='特技' and e.get('side','敌')=='敌') or (k=='用药' and not e.get('by') and '·宠' not in e.get('note',''))
        if holes and acting and i in down and any(fell.get(i,r)<=n<r for n in holes):
            down.discard(i);watch.pop(i,None)
            yield dict(r=r,i=i,k='复活',v='',label=f'漏报期间起身·最迟R{r}',note='后续本人行动·未见实回',**({'ts':e['ts']} if e.get('ts') else {}))
        if k=='疑似拉起' and i in down:e=dict(e,k='复活',v='');k='复活'
        if k=='复活' and i in watch and watch[i]['r']==r:
            prev=watch[i]
            e=dict(e,label=e.get('label') or prev.get('label') or prev.get('drug','拉起'),riseRage=e.get('riseRage') or prev.get('riseRage'))
        if k=='倒地':down.add(i);fell[i]=r;watch.pop(i,None)
        if k=='拉起待核':watch[i]=e
        if k=='回血' and span(e.get('v','')) and span(e['v'])[0]>0:
            x=watch.get(i)
            if i in down or (x and x['r']==r and (not x.get('ts') or not e.get('ts') or e['ts']-x['ts']<=5)):
                e=dict(e,k='复活',riseRage=(x or {}).get('riseRage'),label=(x or {}).get('drug') or (x or {}).get('label','拉起'),note='起身实回·'+e.get('note',''));k='复活'
        if k=='复活':
            down.discard(i)
            watch.pop(i,None)
        if k=='伤害':watch.pop(i,None)
        if k=='校准' and 'hp' in e['values'] and e.get('note') not in ('自动先验','中途接入，高低界'):
            watch.pop(i,None)
            if span(e['values']['hp'])==(0,0):down.add(i);fell[i]=r
            else:down.discard(i)
        yield e
def ledger(s):
    rows=[dict(hp=None,cap=None,rage=None,med=None,pet=None,kid=None,used=[0,0,0],last=None,tag='',paw=None,net=0,turn=0,received=0,rounds={},down=False,packs={},damage=0,healing=0,revive=None,pendingRaise=None,lifeNet=0,riseHp=None,riseBy='') for _ in range(5)]
    forms={};rate=span(s['rate'])
    for e in ordered_events(s):
        k=e['k'];p=rows[e['i']];v=span(e.get('v',''));limit=(150,150)
        if k in ('伤害','回血','复活') and v:
            n=sum(v)//2;sign=1 if k=='伤害' else -1
            p['lifeNet']+=sign*n
            p['received']+=1;p['net']+=sign*n;p['turn']+=sign*n if e['r']==s['rd'] else 0
            col='damage' if k=='伤害' else 'healing'
            p[col]+=n
            obj=p['rounds'].setdefault(e['r'],[0,0]);obj[0 if k=='伤害' else 1]+=n
        if k=='阵技':forms[e['side']]=e;continue
        if k=='校准':
            if e.get('note') in ('自动先验','中途接入，高低界'):
                from 角色样本 import bounds
                a,b=bounds(s['names'][e['i']])
                e=dict(e,values=dict(e['values'],cap=f'{a}-{b}',hp=f'{a if e.get("note")=="自动先验" else 0}-{b}'))
            for key,val in e['values'].items():
                p[key]=span(val)
                if key in ['pet','kid','med']:p['used'][['med','pet','kid'].index(key)]=0
            if 'hp' in e['values'] and e.get('note') not in ('自动先验','中途接入，高低界'):
                p.update(down=p['hp']==(0,0),pendingRaise=None)
                if p['down']:p['rage']=(0,0)
            if 'med' in e['values']:p['packs'].clear()
            if 'pet' in e['values']:p['paw']=None
        elif k=='伤害':
            p['hp']=plus(p['hp'] or ((0,p['cap'][1]) if p['cap'] else None),v,sub=True)
            if e.get('noRage'):continue
            if rate and p['cap'] and p['cap'][0] and v:
                change=(int(v[0]*rate[0]/p['cap'][1]),math.ceil(v[1]*rate[1]/p['cap'][0]))
                p['rage']=plus(p['rage'] or (0,150),change,limit)
            elif v and p['cap'] and p['cap'][0] and s.get('autoEst'):
                p['rage']=plus(p['rage'] or (0,150),gain(v,p['cap']),limit)
            elif v and v[1]>0:p['rage']=(p['rage'][0],150) if p['rage'] else None
        elif k=='回血':
            if v and v[0]>0:p['down']=False
            p['hp']=plus(p['hp'] or ((0,p['cap'][1]) if p['cap'] else None),v,p['cap'])
        elif k=='倒地':p.update(down=True,hp=(0,0),rage=(0,0),pendingRaise=None)
        elif k=='拉起待核':p['pendingRaise']=e['r']
        elif k=='复活':p.update(down=False,hp=v,rage=rise_rage(e),revive=e['r'],pendingRaise=None,lifeNet=0,riseHp=v,riseBy=e.get('label','拉起'))
        elif k in ['加怒','减怒']:p['rage']=plus(p['rage'] or (0,150),v,limit,k=='减怒')
        elif k in ['用药','出宠','孩子','可能免药']:
            key={'用药':'med','出宠':'pet','孩子':'kid','可能免药':'med'}[k]
            n=['med','pet','kid'].index(key)
            p['used'][n]+=1
            if k=='出宠' and not (p['paw']==e['r'] and e.get('note','').startswith('战况')):p['paw']=None
            step=(0,1) if k=='可能免药' else (1,1)
            if k=='用药':
                item,qty=pack(e.get('drug','单格药'))
                used=p['packs'].get(item,0);p['packs'][item]=used+1
                step=(1,1) if used%qty==0 else (0,0)
            if k=='出宠' and p['paw']==e['r'] and e.get('note','').startswith('战况'):step=(0,0)
            p[key]=plus(p[key],step,sub=True)
            if k=='孩子' and s['same']:p['paw']=None;p['pet']=plus(p['pet'],(1,1),sub=True)
        elif k=='爪印':
            p['pet']=v;p['paw']=e['r']
        elif k=='特技':
            if e.get('side','敌')=='敌':
                p['last']=e
                p['rage']=plus(p['rage'] or (0,150),v,limit,True) if v else None
            if e.get('reduce') and e.get('target',-1)>=0:
                t=rows[e['target']];t['rage']=plus(t['rage'] or (0,150),span(e['reduce']),limit,True)
    for p in rows:
        if p['down']:p.update(hp=(0,0),rage=(0,0))
        if p['hp']==(0,0) and not p['down'] and p['cap'] and s.get('autoEst'):
            p['hp']=(0,p['cap'][1])
    return rows,forms
def describe(s,e):
    n=e['i'];k=e['k'];d=e.get('side','敌')
    who=d if k=='阵技' else (e.get('ours','我方') if d=='我' else f'{n+1} {s["names"][n]}')
    v=e.get('v','')
    if k=='校准':
        dic={'hp':'血','cap':'上限','rage':'怒','pet':'宠','med':'药','kid':'孩'}
        v=' '.join(dic[i]+str(x) for i,x in e['values'].items())
    if k=='用药':v=(e.get('by') or '本人')+' · '+e.get('drug','单格药')
    if k in ('出宠','孩子'):v=e.get('petname') or '名字待辨'
    if k=='宠行动':v=e.get('by','')+' · '+e.get('kind','')
    if k=='特技' and v:v='耗怒'+v
    t=e.get('target',-1)
    if t>=0:v+=f' →敌{t+1} '+s['names'][t]
    if e.get('reduce'):v+=' 减怒'+e['reduce']
    if e.get('note'):v+=' '+e['note']
    return f"R{e['r']:02d}  {who}  {k} {e.get('label','')} {v}".strip()
