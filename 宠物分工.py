"""宠物与人物共用药格，一宠最多一项指令。只凭同一只宠物的动作判断打法。"""
from 战术账本 import ledger,initial

def assign_pets(ours,events,r,jobs,fallen,low,bars,target,ctl,point,burst,check,avoid,down,protected,gap):
    def blank():return dict(seen=False,types=set(),name='',busy=False,off=False,kid=False,proof=[],support=set())
    pets=[blank() for _ in range(5)]
    pending=set()
    for e in events:
        j=e['i'];k=e['k']
        if gap and e['r']<=gap:continue
        if k in ('出宠','召回','孩子'):
            pets[j]=blank()
            pets[j].update(seen=True,name=e.get('petname',''),kid=k=='孩子',busy=e['r']==r,off=k=='召回')
        p=pets[j]
        if k=='宠离场':p['off']=True
        if k=='拉起待核':pending.add(j)
        if k in ('复活','倒地','回血'):pending.discard(j)
        if k=='宠行动':
            if e.get('by') and p['name'] and e['by']!=p['name']:
                pets[j]=p=blank()
            p['seen']=True
            if e.get('by'):p['name']=e['by']
            p['types'].add(e['kind']);p['proof'].append(e['label'])
            if e['r']==r:p['busy']=True
        if k=='用药' and (e.get('by') or '·宠' in e.get('note','')):
            p['seen']=True
            p['support'].add(e['r'])
            if e['r']==r:p['busy']=True
    roster=ledger(dict(initial(),**{**ours,'rd':r}))[0]
    def available(row):
        if row['med'] is not None:return row['med'][1]>0
        # 缺少药格快照时，按同类堆叠数扣格，宠主和宠物共用。
        from 自动战术 import pack
        return sum((n+pack(item)[1]-1)//pack(item)[1] for item,n in row['packs'].items())<10
    tags=[]
    for p in pets:
        t=p['types']
        tags.append('离场' if p['off'] else '孩子' if p['kid'] else '双修?' if {'攻','法'}<=t else
                    '攻' if '攻' in t else '法' if '法' in t else '盾?' if '盾?' in t else
                    '药宠?' if len(p['support'])>=2 else '待辨')
    def can(i):
        return pets[i]['seen'] and not pets[i]['busy'] and tags[i] not in ('离场','孩子') and available(roster[i])
    pool=sorted([j for j in range(5) if can(j)],key=lambda j:(tags[j] not in ('盾?','药宠?'),tags[j]!='待辨',j in fallen,j==point,j))
    def give(who,drug,condition,alt):
        if not pool:return
        j=pool.pop(0)
        jobs[j].update(pet=condition+drug+'给我'+str(who+1),petDrug=drug,petTarget=who,
                       petAlt=alt+'，先核本宠速度和主人余药，无药则防御。')
    if not check or (gap and bars and low):
        for f in ([] if check else fallen):
            if f in pending:continue
            life=[e['k'] for e in events if e['i']==f and r-1<=e['r']<=r and e['k'] in ('复活','倒地')]
            if life[-2:]==['复活','倒地']:
                for x in jobs:
                    if '救我'+str(f+1) in x['act']:
                        x.update(act='核尾速再救我'+str(f+1),alt='起后又倒，先压守尸位，安排接血再拉。')
                continue
            assisted=any('救我'+str(f+1) in x['act'] for x in jobs)
            give(f,'九转', '人拉不了再' if assisted else '可拉则','确认无断魂且有人接血，人物能拉就不丢九转' if assisted else '确认无断魂且能接血')
        for f in low:
            if f in fallen or f in pending:continue
            healed=any('补血我'+str(f+1) in x['act'] for x in jobs)
            if not healed or bars[f]<=20:
                give(f,'血还丹','奶慢才' if healed else '有药则','若治疗能先到或已回满则不丢药')
        if point is not None and point not in low and not fallen and not low and pool:
            if tags[pool[0]] in ('盾?','药宠?') and not any('解我'+str(point+1) in x['act'] for x in jobs):
                give(point,'灵心丸','被封才','只有主攻被封且人物来不及解、宠快于主攻时才给药')
    for j,x in enumerate(jobs):
        p=pets[j];tag=tags[j];x['petType']={'攻':'攻宠','法':'法宠','盾?':'盾宠?'}.get(tag,tag)
        x['petProof']='、'.join(dict.fromkeys(p['proof'])) or ('多轮用药' if tag=='药宠?' else '未见明确技能')
        if 'pet' in x:
            if gap:
                x['petAlt']='战报有缺，余药先核。'+x['petAlt']
                if check:x['pet']='核余药，'+x['pet']
            if x['petDrug']=='灵心丸':x['pet']='被封快宠给我'+str(x['petTarget']+1)+'灵心'
            if x['petDrug']=='九转' and x['pet'].startswith('人拉不了'):x['pet']='人拉不了→九转我'+str(x['petTarget']+1)
            continue
        tgt=ctl if down else target
        clear='清敌'+str(tgt+1)+'宠' if tgt is not None else '先核敌宠'
        if tag=='离场':order='已离场，先救人' if j in fallen else '已离场，核余宠'
        elif not p['seen']:order='在场待核'
        elif p['busy']:order='本轮已动或新出'
        elif check:order='核在场，先防御'
        elif tag=='孩子':order='按技能保人'
        elif tag in ('盾?','药宠?'):order='防御留药'
        elif tag=='法' and avoid:order='避法防，'+clear
        elif burst and not protected and tag in ('攻','法'):order=('单法' if tag=='法' else '单攻')+'跟敌'+str(target+1)
        elif tag=='待辨' or tag=='双修?':
            order='能单攻跟敌'+str(target+1) if burst and not protected and not avoid else '能攻则'+clear
        else:order=('单法' if tag=='法' else '单攻')+clear
        if tag=='攻' and '蛇影狂袭' in p['proof'] and tgt is not None and not (check or p['busy']):order='蛇影清敌'+str(tgt+1)+'宠'
        x.update(pet=order,petAlt='先确认在场，目标已退就防御，盾宠留药。')
