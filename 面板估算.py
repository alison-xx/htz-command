from 战术账本 import ordered_events,rise_rage
from statistics import median
from 血怒校验 import single_gain
from 怒装推断 import gear,variants,BASE,cost,linked_cap
def modeled_gain(role,hit,hp):
    if not hp or not hit:return 0
    return single_gain(role,(hit,hit),(hp,hp))[1]
from 角色样本 import SAMPLES,MIXED,bounds
from 战术账本 import span,fmt,plus
AUTO=('自动先验','中途接入，高低界')

def infer(s,i,_refined=None,*,trace=None):
    role=s['names'][i]
    if role not in SAMPLES:role=s.get('schools',s['names'])[i]
    caps=SAMPLES.get(role,[])
    cap=bounds(role)
    ref=round(median(caps)) if role not in MIXED and len(caps)>=3 else None
    trial_run=bool(_refined and _refined[1]==-1)
    if _refined and not trial_run:
        cap=_refined[0]
        ref=round(median([v for v in caps if cap[0]<=v<=cap[1]] or [sum(cap)/2]))
    gap=s.get('logGap',0)
    missing=bool(gap or s.get('start',1)>1)
    hp=(0,cap[1]) if missing else cap
    rage=(0,150) if missing else (0,50)
    weakhp=weakrage=missing
    source='缺少起点' if missing else ('混合流派' if role in MIXED else '面板样本')
    basis='未见初怒' if missing else '初怒先验'
    extra=0;fall=False;life=0;conflict=False
    loss=0 if not missing else None
    samples=s.get('rageSamples',[])
    events=list(ordered_events(s))
    rate,hint=gear(events,i,role)
    last_options={};evidence=[];spend=None;prior=None;lotus=[];audit=None
    # 明细与主表共用一次推算。存活或血怒联动触发重算时，只保留最终轨迹。
    if trace is not None:trace.clear()
    def record(event,reason):
        if trace is not None:
            trace.append(dict(event=event,hp=hp,rage=rage,reason=reason,down=fall,conflict=conflict))
    for event_idx,e in enumerate(events):
        r=e['r'];k=e['k']
        if r<=gap and not (r==gap and k in ('倒地','复活','校准')):continue
        if k=='特技' and e.get('target')==i and e.get('reduce'):
            rage=plus(rage,span(e['reduce']),(150,150),True)
            if e['i']!=i:record(e,'受到减怒')
        if e['i']!=i:continue
        v=span(e.get('v'))
        before=(hp,rage)
        if e.get('pairedName'):weakhp=weakrage=True
        if k=='加怒' and e.get('label')=='受击明文' and prior and v and rage[1]+v[1]<150 and not fall and not conflict:
            evidence.extend((prior,e))
        prior=e if k=='伤害' and not e.get('pairedName') and not fall and not conflict else None
        if k=='校准' and e.get('note') not in AUTO:evidence.append(e)
        # 能亲自出手或召唤，证明在这个时点仍存活。仅在开场完整、未换命的情况下推下限。
        self_move=k in ('出宠','本人行动','流派线索','召回') or (k=='特技' and e.get('side','敌')=='敌') or (k=='用药' and not e.get('by'))
        # 起身回量未读到，后续亲自行动仍能证明当时至少剩 1 点；不能借此重置满血。
        if self_move and life and not fall and not conflict and not s.get('partial') and hp[1]>0:
            hp=(max(1,hp[0]),hp[1])
        if self_move and not fall and not missing and not conflict and loss is not None and not s.get('partial'):
            if cap[0]<=loss<cap[1]:
                cap=(loss+1,cap[1]);hp=(max(1,hp[0]),hp[1])
                source='存活校验'
                possible=[n for n in caps if cap[0]<=n<=cap[1]]
                if ref:ref=round(median(possible)) if possible else round(sum(cap)/2)
            elif loss>=cap[1]:
                hp=(1,max(1,cap[1]));conflict=True;weakhp=weakrage=True
                rage=(0,150);source='出手与血线冲突';basis='生命段不明';loss=None

        if k=='校准' and e.get('note') not in AUTO:
            vals=e.get('values',{})
            if span(vals.get('cap')):
                cap=span(vals['cap']);ref=round(sum(cap)/2)
                if 'hp' not in vals:hp=plus(hp,(0,0),cap)
            if 'hp' in vals and not span(vals['hp']):
                hp=(0,cap[1]);loss=None;weakhp=True;source='气血已清除';fall=conflict=False
            if span(vals.get('hp')):
                loss=None;hp=span(vals['hp'])
                cap=(max(cap[0],hp[0]),max(cap[1],hp[1]))
                if ref is not None:ref=max(ref,cap[0])
                weakhp=False;conflict=False;source='实测校准'
                fall=hp==(0,0)
            if 'rage' in vals and not span(vals['rage']):
                rage=(0,150);weakrage=True;basis='怒气已清除';extra=0;lotus=[]
            if span(vals.get('rage')):
                if lotus and not _refined and not missing:
                    rr=infer(dict(s,rd=r,events=events[:event_idx]),i,((0,0),-1))
                    audit=dict(r=r,before=rr['rage'],observed=span(vals['rage']),trial=rr.get('trial'))
                lotus=[]
                extra=0;rage=span(vals['rage']);weakrage=False;basis='对手反馈' if e.get('note','').startswith('对手反馈') else '实测校准'
            if fall:
                rage=(0,0);basis=source='倒地';extra=0;lotus=[]
        elif k=='倒地':
            lotus=[];last_options={};loss=None;extra=0;hp=rage=(0,0);fall=True;weakhp=weakrage=False
            source=basis='倒地';conflict=False
        elif k=='复活':
            lotus=[];last_options={};loss=None;extra=0;fall=False;life=r;conflict=False
            hp=v or (1,cap[1]);weakhp=not v
            if v:cap=max(cap[0],v[0]),max(cap[1],v[1])
            source='起身实回' if v else '起身回量未见'
            if e.get('riseRage'):
                rage=rise_rage(e);basis='起身实读回怒';weakrage=False
            elif not v and any(p in e.get('label','') for p in ('已站立','确认站立','最迟')):
                # 此处仅知道已站立，实际复活到被发现之间可能再次受击。
                rage=(0,150);basis='起身时间待核';weakrage=True
            elif e.get('label')=='枯木逢春':
                rage=rise_rage(e);basis='枯木回怒范围';weakrage=True
            else:
                rage=(0,0);basis='起身重算';weakrage=not v or '推定' in e.get('label','')
        elif fall:
            if k=='拉起待核':record(e,'等待起身证据')
            continue
        elif k=='伤害' and v:
            if loss is not None:loss+=v[0]
            if v[0]>hp[1]:
                # 账面不足以解释伤害。保留矛盾，绝不把这一击当成满血开局。
                hp=(0,max(0,cap[1]-v[0]));conflict=True;weakhp=True
                source='起身后再受击·核倒地' if life and source=='起身实回' else '伤害超出可解释范围'
                loss=None
                rage=(0,150);weakrage=True;basis='生命段不明'
            else:
                hp=plus(hp,v,sub=True)
            if r==s['rd']:last_options={}
            if not e.get('noRage') and cap[0]>0 and not conflict:
                inc,point=single_gain(role,v,cap,[a for a in samples if a.get('endRound',a['r'])<r])
                options=variants(v,cap,rate)
                if r==s['rd']:last_options=options
                if rate==80 and options and not any(z.get('endRound',z['r'])<r and z.get('role')==role for z in samples):
                    # 只排除震怒高档。保留门派样本和边界修正给出的低档。
                    inc=inc[0],max(inc[0],min(inc[1],max(x[1] for x in options.values())))
                if r==s['rd'] and ref:extra+=min(point,inc[1],150-rage[0])
                rage=plus(rage,inc,(150,150))
        elif k=='回血' and v:
            if loss is not None:loss=max(0,loss-v[1])
            hp=plus(hp,v,cap)
        elif k=='用药':
            from 自动战术 import pack
            if pack(e.get('drug',''))[1]==2 and not e.get('by'):
                rage=(rage[0],150);weakrage=True;basis='酒量未知'
        elif k=='灵印消耗' and '灵月' in role:
            rage=(rage[0],150);weakrage=True;basis='灵印回怒未见'
        elif k=='加怒' and v:
            if e.get('label')=='灵印明文':basis='灵印加怒实读'
            if e.get('label')=='受击明文':
                basis='受击增怒实读'
                if r==s['rd']:extra+=min(v[0],150-rage[0])
            rage=plus(rage,v,(150,150))
        elif k=='减怒' and v:
            rage=plus(rage,v,(150,150),True)
        elif k=='特技' and e.get('side','敌')=='敌':
            # 消耗未知时只知道可能下降，不能继续显示原先的点估值。
            base=BASE.get(e.get('label'))
            if rate and base and not e.get('actualCost') and not e.get('uncertainCost') and v and v[0]!=v[1]:
                v=cost(base,rate)
                basis=hint+'推算';weakrage=True
            spend=dict(r=r,label=e.get('label','特技'),value=v,actual=bool(e.get('actualCost')))
            if v is None and e.get('label')=='莲心琉璃' and role=='普陀':
                lotus.append(event_idx)
            if v is None:
                rage=(0,rage[1]);weakrage=True;basis=e.get('label','技能')+'耗怒未见'
            elif v[0]>rage[1]:
                rage=(0,150-v[0]);weakrage=True;basis='此前有未见增怒或减耗'
            else:
                rage=plus(rage,v,(150,150),True)
                if v[0]!=v[1]:weakrage=True;basis='耗怒按区间'
                if e.get('actualCost'):basis='耗怒实读'
                elif e.get('uncertainCost'):weakrage=True;basis='反制耗怒待核' if e.get('label')=='法术反制' else '天魔减耗待核'
        if trace is not None and (before!=(hp,rage) or k in ('倒地','复活','特技','拉起待核','伤害','回血','加怒','减怒')):
            reason={'伤害':'另计明文加怒' if e.get('noRage') else '受击估怒',
                    '回血':'受满血上限约束','复活':basis,'倒地':'本次生命结束',
                    '加怒':'明文加怒','减怒':'明文减怒','校准':'校准值',
                    '拉起待核':'等待起身证据'}.get(k,basis)
            if k=='特技' and spend:
                reason=('实耗 ' if spend['actual'] else '估耗 ')+fmt(spend['value']) if spend['value'] else '耗怒未知'
            if conflict:reason=source
            if e.get('pairedName'):reason+=' · 姓名交叉'
            if e.get('backfilled'):reason+=' · 补记'
            if '飘字' in e.get('note',''):reason+=' · 飘字'
            record(e,reason)
    # 存活证明抬高满血下界后，用一致的满血区间重算之前各击，避免把先前虚高的增怒一直累加。
    if not _refined and source=='存活校验' and not (missing or conflict or fall or life or s.get('partial') or lotus or audit) and not any(e['k']=='校准' for e in evidence):
        if cap[0]>bounds(role)[0] and not evidence:
            return infer(s,i,(cap,0),trace=trace)
    if not _refined and evidence and not (missing or conflict or fall or s.get('partial')):
        fit=linked_cap(evidence,i,bounds(role),rate,gap)
        if fit[1] and fit[0][1]>=cap[0] and not any(e['k']=='校准' and e.get('values',{}).get('hp') for e in evidence):
            fitted=[] if trace is not None else None
            checked=infer(s,i,fit,trace=fitted)
            if not checked['conflict'] and checked['hp'][1]>=hp[0] and checked['down']==fall and (fall or checked['hp'][1]>0):
                if trace is not None:trace[:]=fitted
                return checked
    if _refined and not trial_run and source in ('混合流派','面板样本'):source='血怒交叉估算' if _refined[1] else '存活校验'
    if s.get('partial'):weakhp=weakrage=True
    if source in ('混合流派','缺少起点','起身回量未见') or (not caps and source=='面板样本'):
        weakhp=True
        if not caps and source=='面板样本':source='门派参考'
    if rage[1]-rage[0]>=70 or (rage==(150,150) and basis!='实测校准'):weakrage=True
    # 比赛净差只做独立试算。保留原估计供决策，禁止把试算当实读。
    trial=None
    if len(lotus)==1 and not missing and not conflict and not fall:
        scenario=events.copy()
        j=lotus[0];scenario[j]=dict(events[j],v='24')
        trial=infer(dict(s,events=scenario),i,((0,0),-1))['rage']
    return dict(trial=trial,audit=audit,linked=_refined[1] if _refined and not trial_run else 0,spend=spend,gear=hint,options=last_options,hp=hp,rage=rage,cap=cap,ref=ref,role=role,source=source,basis=basis,weak_hp=weakhp,weak_rage=weakrage,life=life,conflict=conflict,extra=extra,down=fall)

def display(q):
    lo,hi=q['hp'];a,b=q['rage']
    if q['down']:return '倒地 · 0','0'
    if q['conflict'] and q.get('source')=='起身后再受击·核倒地':blood='复起后待核*'
    elif hi==0 or q['conflict']:blood='血线冲突*'
    elif lo==0:blood='约≤'+str(hi)+'*'
    elif lo==hi:blood='约'+str(hi)+('*' if q['weak_hp'] else '')
    else:blood=fmt((lo,hi))+('*' if q['weak_hp'] else '')
    anger=fmt((a,b))+('*' if q['weak_rage'] else '')
    return blood,anger

def estimate(s,i):
    q=infer(s,i)
    blood,anger=display(q)
    return blood,anger,q['ref']

def panel_estimate(s,i,p):
    if p['pendingRaise']:
        return '待起 · 未核','待核'
    if p['down']:return '倒地 · 0','0'
    return display(infer(s,i))
