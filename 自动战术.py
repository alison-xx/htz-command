"""端游可见战况 -> 结构化动作。无游戏输入。"""
import re,math,unicodedata
from collections import Counter
# 仅作初始区间，不能替代观测。
def seed(names,rd):
    for i,name in enumerate(names):
        from 角色样本 import bounds
        a,b=bounds(name)
        vals=dict(cap=f'{a}-{b}',hp=f'{a if rd==1 else 0}-{b}',rage='0-50' if rd==1 else '0-150',med='10' if rd==1 else '0-10',pet='7' if rd==1 else '0-7',kid='1' if rd==1 else '0-1')
        yield dict(i=i,r=rd,k='校准',values=vals,note='自动先验' if rd==1 else '中途接入，高低界')
def gain(v,c):
    lo=v[0]*100/c[1];hi=v[1]*100/max(1,c[0])
    # 叶子猪 2025 年端游受击实测。含卦象与震怒的宽估，边界向外放宽。
    buckets=[(0,3,1,3),(3,5,4,7),(5,10,9,13),(10,15,14,19),(15,20,19,26),(20,25,24,32),(25,30,29,38),(30,40,34,44),(40,70,39,65),(70,99999,49,80)]
    h=[(a,b) for l,u,a,b in buckets if hi>=l and lo<=u]
    return (min(a for a,b in h),max(b for a,b in h)) if h and hi else (0,0)
def norm(t):
    return re.sub(r'[^0-9a-zε一-龥]','',unicodedata.normalize('NFKC',t).lower())
def pack(drug):
    if '金创' in drug or '金疮' in drug:return '金创药',5
    if '小蓝' in drug:return '小蓝',20
    if '酒' in drug or drug in ('醉生梦死','蛇胆','珍露','女儿红','醉仙露','醉仙饮'):return drug,2
    return drug,1
def stacks(p):
    return '  '.join(f'{k}×{n}（本格余{(-n)%pack(k)[1]}）' for k,n in p['packs'].items() if pack(k)[1]>1)
SKILLS={'四灵诀':'','崩山裂地':'','天地护法':'100-150','群体清心':'80-150','绵里藏针':'32-40','涅槃重生':'90-150','天降甘霖':'65-150','群体净心':'70-150','四海升平':'','慈航普度':'','止戈':'','莲心琉璃':'','锢神':'0','五雷连诛':'','破血狂攻':'','烽火连城':'','天魔解体':'','法术反制':'','群体疾速':'','清心术':'','回生之术':''}
# 常规服法术反制按官网神乎其技调整后90，171届R3见80→8。战报明示实耗优先。
# 未确认的天魔星穹、套装、特殊免耗不按固定值扣；同名技能须整词匹配。
BASE_COST={40:'清心术 激励 守护 疾速 卸甲 迟滞 绵里藏针',45:'止戈',60:'四灵诀 明镜非台 真元护法',
           70:'群体激励',80:'五雷连诛 五雷连珠 烽火连城 群体疾速 群体迟滞 群体止戈 群体卸甲 群体守护 以战止战 净心术',
           90:'崩山裂地 法术反制',100:'群体清心',110:'群体安神 群体守备 回神之术',140:'天降甘霖',145:'群体净心',150:'天地护法'}
COSTS={name:f'{base*4//5}-{base}' for base,names in BASE_COST.items() for name in names.split()}
SKILLS.update(COSTS)
SKILL_PATTERN='|'.join(map(re.escape,sorted(SKILLS,key=len,reverse=True)))
def observed_cost(e,school):
    name=e.get('label')
    if e.get('side','敌')!='敌' or e.get('actualCost') or name not in COSTS or not e.get('note','').startswith('战况自动'):return e
    price=COSTS[name]
    if '天魔' in school:price='0-'+price.split('-')[1]
    return dict(e,v=price,uncertainCost='天魔' in school)
MEDS='归魂露|驱魔丹|逍遥散|玉蟾丸|济生丸|长寿果|金创药|金疮药|小蓝|乾坤丹|灵心丸|聚元丹|九转还魂丹|还魂丹|血环|血还丹|九转回魂丹|佛光舍利子|佛光舍利|金香玉|五龙丹|还灵散|蛇胆酒|珍露酒|醉生梦死|女儿红|玉露酒|醉仙饮|醉仙露|[一-龥]{1,5}酒'
FORMS='天覆阵|地载阵|风扬阵|云垂阵|龙飞阵|虎翼阵|鸟翔阵|蛇蟠阵|雷绝阵|天翻地覆'
# 只在上一条效果结束且下一动作有明确起点时切分。保留“因此加怒”和复活附带回量。
_NEXT_ACTION=re.compile(
    r'(?:(?<=点气血)|(?<=点愤怒)|(?<=点伤害)|(?<=倒地了)|(?<=倒地)|(?<=死亡了)|(?<=被击倒)|(?<=复活了)|(?<=被救起)|(?<=被拉起)|(?<=站起来))'
    r'(?=[,。]?(?:[^,。\[\]]{1,24}?(?:受到了?|遭受了?|倒地|被击倒|死亡了|被救起|被拉起|复活了|使用了|服用了|喝了一口|召唤了|召回了|施放了|发动了)))')

def parse(t,aliases,rd,confirm=()):
    """角色只按唯一后缀匹配，治疗目标与消耗主体单独判断。"""
    t=unicodedata.normalize('NFKC',t).replace(' ','').replace('【','[').replace('】',']')
    if re.search('复活|拉起|救起|倒地|死亡|击倒|站起来|使用了|召唤了|施放了|发动了|喝了一口',t):
        chunks=_NEXT_ACTION.split(t)
        if len(chunks)>1:
            return [e for chunk in chunks if chunk for e in parse(chunk.lstrip(',。'),aliases,rd,confirm)]
    lookup={}
    for name,idx in aliases.items():
        n=norm(name)
        if len(n)<2:continue
        lookup.setdefault(n,set()).add(idx)
        if n.endswith('ε') and len(n)>1:lookup.setdefault(n[:-1],set()).add(idx)
        if '孤' in n:lookup.setdefault(n.replace('孤','狐'),set()).add(idx)
        if '狐' in n:lookup.setdefault(n.replace('狐','孤'),set()).add(idx)
    def who(part):
        part=re.sub(r'[.．·:：,，][1业]$','',part)
        part=re.sub(r'[.．·:：,，]+[为vV√νるのなッ%“”]*$','',part)
        m=norm(part)
        if '喵' in m:m=re.sub(r'[喵瞄]{4,6}$','喵喵喵喵喵',m)
        hits=[(len(name),idx) for name,idx in lookup.items() if m.endswith(name) and (len(name)>1 or re.search(r'(?:^|[,，。\s])'+re.escape(name)+r'[.．·:： ]*$',part))]
        if not hits and m.endswith(('为','v','る')):
            hits=[(len(name),idx) for name,idx in lookup.items() if len(name)>1 and m[:-1].endswith(name)]
        if not hits:return None
        ids=set().union(*(v for size,v in hits if size==max(x[0] for x in hits)))
        return next(iter(ids)) if len(ids)==1 else None
    out=[]
    def emit(idx,k,**kw):
        if idx is None:return
        out.append(dict(r=rd,i=idx%5,k=k,note='战况自动'+('·宠' if idx>=5 else ''),**kw))
    changes=[]
    for pat,k in [(r'(?:受到|遭受)了?(\d{1,5})点伤害','伤害'),(r'(?:恢复|回复|增加)了?(\d{1,5})点气血','回血'),(r'(?:损失|减少|降低)了?(\d{1,3})点愤怒','减怒'),(r'(?:增加|恢复|获得)了?(\d{1,3})点愤怒','加怒')]:
        changes.extend((m.start(),k,m) for m in re.finditer(pat,t))
    # 按原文顺序结算，避免先加到上限的血怒在扣除后被重新补回。
    for _,k,m in sorted(changes,key=lambda x:x[0]):
        victim=who(t[:m.start()])
        if victim is None and k=='回血' and t[:m.start()].endswith('又'):victim=who(t[:m.start()-1])
        if victim is not None and victim<5 and 0<int(m[1])<=45000:emit(victim,k,v=m[1])
    # 只认已绑定、无重名的召唤单位，人物技能不能作为宝宝证据。
    for move in re.finditer(r'(?:使用了?|施放了?|发动了?)\[?(蛇影狂袭|剑气四射|善恶有报|舍身一搏|惊雷|滚石|焚焰|雷动九天|水漫金山|地狱烈火|泰山压顶|高级盾气|盾气|高级坚守|坚守|高级援助|援助|高级保护|保护|高级连击|连击|雷光闪|冰封万里|烈火|水攻|雷击|落岩)(?:\]|$|[,。])',t):
        prefix=re.split(r'[,。]',t[:move.start()])[-1]
        actor=who(re.split('对|向|给',prefix)[0])
        if actor is None or actor<5 or re.search('失败|未能|无法|没有|无效',t):continue
        name=move[1]
        kind='攻' if name in ('蛇影狂袭','剑气四射','善恶有报','舍身一搏','高级连击','连击') else '盾?' if re.search('守|盾|援助|保护',name) else '法'
        emit(actor,'宠行动',label=name,kind=kind,by=next(n for n,j in aliases.items() if j==actor))
    gone=re.search('被击飞|离开战场|被击倒|倒地|死亡',t)
    if gone and not re.search('免疫|未倒地|避免|没有|不会|状态',t):
        idx=who(t[:gone.start()])
        if idx is not None and idx>=5:emit(idx,'宠离场')
    # 仅在明确由本次受伤导致回怒时，以明文取代分段估计。
    linked=re.search(r'点伤害[,，]?(?:因此|因受击|因受伤|由此)(?:增加|恢复|获得)了?(\d{1,3})点愤怒',t)
    hits=[e for e in out if e['k']=='伤害']
    if linked and len(hits)==1 and int(linked[1])<=150:
        hits[0]['noRage']=True
        emit(hits[0]['i'],'加怒',v=linked[1],label='受击明文',hitValue=hits[0]['v'])
    # 未见流派、卦象时不按固定值加怒，显式增量只记一次。
    mark=re.search(r'消耗了?([1-9])(?:个|枚|点)?灵印(?:[,，]?(?:因此|并)?(?:增加|获得|恢复)了?(\d{1,3})点愤怒)?',t)
    if mark:
        actor=who(t[:mark.start()])
        if actor is not None and actor<5 and not any(x['i']==actor and x['k']=='加怒' for x in out):
            if mark[2] and int(mark[2])<=150:emit(actor,'加怒',v=mark[2],label='灵印明文')
            else:emit(actor,'灵印消耗',v=mark[1],label='回怒未见')
    # 明确复活与恢复值可能出现在同一句。
    rev=re.search(r'(?<!无法)(?<!不能)(?<!未)(?<!没有)(?:复活了?|重新站了?起来|被救起|被拉起|重新起身|起死回生了)',t)
    if rev and not re.search(r'复活失败|无法复活|不能复活|复活状态|复活术|解除复活|禁止复活|复活效果|复活类|复活技能|阻止复活|复活限制',t):
        actor=who(re.sub(r'(?:成功|已经|被|原地|重新|已)$','',t[:rev.start()]))
        if actor is None and rev[0].startswith('复活'):actor=who(re.split('[,。]',t[rev.end():])[0])
        if actor is not None and actor<5:
            # 复活后紧跟无主语的实回，或明确点名同一人。不能借走其他人的治疗。
            tail=t[rev.end():]
            bare=re.match(r'[,，]?(?:并|同时)?(?:恢复|回复|增加)了?(\d{1,5})点气血',tail)
            same=next((e for e in out if e['i']==actor and e['k']=='回血'),None)
            if bare and 0<int(bare[1])<=45000:
                out.insert(0,dict(r=rd,i=actor,k='复活',note='战况自动',v=bare[1]))
            elif same:same['k']='复活'
            else:emit(actor,'复活',v='')
    rise=re.search(r'(?:对|给|为)([^,。]{1,20}?)使用了?\[?(枯木逢春|娑罗双|回魂甘露|极乐回天|起死回生|回生之术|九转还魂丹|九转回魂丹)',t)
    if rise and not re.search('失败|无法|无效|未能|禁止|被打断',t):
        target=who(rise[1])
        if target!=None and target<5 and not any(e['i']==target and e['k']=='复活' for e in out):
            if rise[2] in ('枯木逢春','娑罗双','回魂甘露','起死回生','回生之术'):
                value=next((e for e in out if e['i']==target and e['k']=='回血'),None)
                if value:out.remove(value)
                emit(target,'复活',v=value['v'] if value else '',label=rise[2])
            elif rise[2]=='极乐回天':emit(target,'疑似拉起',label=rise[2])
    # 明确回怒和复活同句时只计算一次，数值覆盖技能默认值。
    for e in list(out):
        if e['k']!='复活':continue
        if '枯木逢春' in t:e['label']='枯木逢春'
        add=next((z for z in out if z['i']==e['i'] and z['k']=='加怒'),None)
        if add:
            e['riseRage']=add['v'];out.remove(add)
        elif e.get('v'):
            m=re.search(r'(?<!\d)'+re.escape(e['v'])+r'点气血[，,和并及]*(?:增加|恢复|获得)?了?(\d{1,3})点愤怒',t)
            if m and int(m[1])<=150:e['riseRage']=m[1]
    marker=re.search(r'(?:对|向)([^,。]{1,18}?)使用了?\[?(穿云斩|袖里乾坤|太极剑法)',t)
    if marker:
        owner=who(t[:marker.start()])
        if owner is not None and owner<5:emit(owner,'流派线索',label=marker[2],role='封五庄' if marker[2]=='袖里乾坤' else '力五庄')
    drug=re.search(r'(?:使用了?|服用[了]?|吃下了?|喝了(?:一口)?)\[?('+MEDS+r')',t)
    if drug and (re.search(r'(?:无法|未能|不能|禁止|没有)$',t[:drug.start()]) or re.match(r'(?:·擂)?(?:失败|未成功)',t[drug.end():])):drug=None
    if drug:
        # 战报里昵称尾缀常变成逗号或勾。只把施药方计入药格。
        prefix=re.sub(r'[,.:·√vV%“”]+$','',t[:drug.start()])
        pair=re.search(r'(.+)(?:对|给|为)([^,。]{1,24})$',prefix)
        actor=who(pair[1] if pair else prefix)
        if actor!=None:
            petname=next((name for name,j in aliases.items() if j==actor),'') if actor>=5 else ''
            emit(actor,'用药',drug=drug[1],by=petname)
        if drug[1] in ('归魂露','九转还魂丹','九转回魂丹','还魂丹','佛光舍利子','佛光舍利') and not re.search('失败|无效|无法|不能|未能',t):
            target=re.search(r'(?:对|给|为)([^,。]{1,24})$',prefix)
            victim=who(target[1]) if target else None
            if victim is None:
                target=re.search(r'(?:给|对|为)([^,。]{1,24}?)(?:恢复|回复|复活|起身|被救起)',t[drug.end():])
                if target:victim=who(target[1])
            for e in out:
                if e['k']=='复活' and e['i']==victim:e.setdefault('label',drug[1])
            if victim is not None and victim<5 and not any(e['k']=='复活' and e['i']==victim for e in out):
                value=next((e for e in out if e['i']==victim and e['k']=='回血'),None)
                if value:
                    out.remove(value)
                    emit(victim,'复活',v=value['v'],label=drug[1])
                else:emit(victim,'拉起待核',drug=drug[1])
    m=re.search(r'召回了?([^,。]{1,24})',t)
    if m:
        actor=who(t[:m.start()])
        if actor!=None and actor<5:emit(actor,'召回')
    m=re.search(r'(?:召唤了?|放出了?|派出了?)([^,。]{1,24})',t)
    if m:
        actor=who(t[:m.start()])
        if actor is not None and actor<5:
            name=norm(re.split(r'进入|触发|使用|受到|第[0-9]+回合|召唤|对|恢复|出场|获得|状态',m[1])[0])
            name=re.split(r'业|(?<=[一-龥])2(?!\d)',name,1)[0]
            name=re.sub(r'^(.{2,10}?)[业2]*\1$' ,r'\1',name)
            # 召唤文字后面可能直接跟下一人的行动。
            for suffix in sorted(aliases,key=len,reverse=True):
                if len(suffix)>1 and name.endswith(suffix) and len(name)>=len(suffix)+2:
                    name=name[:-len(suffix)]
                    break
            name=re.sub(r'业+$','',name)
            emit(actor,'孩子' if re.search('孩子|子女|幼儿',m[1]) else '出宠',petname=name if 2<=len(name)<=12 else '')
    m=re.search(r'(?:倒地了?|被击倒|死亡了?|倒下了|被击败|气血耗尽)',t)
    if m and not re.search('免疫倒地|未倒地|避免死亡|倒地状态|死亡状态|没有倒地|无法倒地|不会死亡',t):
        i=who(t[:m.start()])
        if i is None and out and out[-1]['k']=='伤害' and re.search(r'点伤害[,，]?$',t[:m.start()]):i=out[-1]['i']
        if i is not None and i<5:emit(i,'倒地')
    m=re.search(r'(?:使用了?|施放了?|发动了?)\[?('+SKILL_PATTERN+r')(?![\u4e00-\u9fff]{1,4}\])',t)
    if m and not re.match(r'\]?[，,。]?(?:施放失败|使用失败|失败|未成功|未能施放|愤怒不足|怒气不足)',t[m.end():]) and not re.search('无法|未能|禁止|不能|没有|未成功',t[max(0,m.start()-3):m.start()]):
        prefix=t[:m.start()];pair=re.split('对|给|向',prefix)
        i=who(pair[-2] if len(pair)>1 else prefix)
        z=who(pair[-1]) if len(pair)>1 else None
        if i is not None and i<5:
            suffix=re.sub(r'^\]?[，,（(]*','',t[m.end():])
            spent=re.match(r'(?:实际)?(?:消耗了?(\d{1,3})点?(?:愤怒|怒气)|(?:耗怒|消耗了?(?:愤怒|怒气))[:：]?(\d{1,3})(?!\d)点?(?:愤怒|怒气)?)',suffix)
            amount=next((n for n in spent.groups() if n),None) if spent else None
            known=bool(amount and int(amount)<=150)
            emit(i,'特技',side='敌',label=m[1],v=amount if known else SKILLS[m[1]],actualCost=known,target=-1,dur=0,cd=0)
        elif z is not None and z<5 and i is None and m[1]=='绵里藏针' and not any(e['k']=='减怒' for e in out):
            emit(z,'特技',side='我',ours='我方待核',label=m[1],target=z,reduce='',dur=0,cd=0)
            emit(z,'减怒',v='0-150')
    m=re.search(r'(?:发动了?|开启了?|使用了?|激活了?)\[?(?:阵技[·:]?)?('+FORMS+r')',t)
    if m:
        actor=who(t[:m.start()]);side='敌' if actor!=None or '敌方' in t or '对方' in t else '我' if '我方' in t else None
        if side:emit(actor or 0,'阵技',side=side,label=m[1],dur=0,cd=0)
    if confirm:
        # 只有出招人可作为复活旁证。被选为目标、宠物代出手均不算。
        for m in re.finditer(r'(?:对|向)[^,。对向\[\]]{1,18}使用了?\[([一-龥·]{2,12})\]',t):
            actor=who(t[:m.start()])
            if actor in confirm and actor<5 and not any(q['i']==actor and q['k'] in ('流派线索','特技') for q in out):
                emit(actor,'本人行动',label=m[1])
    return out

def plan(s,rows,forms):
    names=s['schools'];r=s['rd']
    live=[i for i,p in enumerate(rows) if not p.get('down') and not p.get('pendingRaise')]
    def slot(i):
        n=names[i]
        if n=='待辨':return f'{i+1}号'
        if names.count(n)==1:return n
        return str(i+1)+'号'+s['names'][i]
    from 面板估算 import infer
    state=[infer(s,i) for i in range(5)]
    recent=[e for e in s['events'] if r-1<=e['r']<=r]
    pending=[i for i,p in enumerate(rows) if p.get('pendingRaise') and p['pendingRaise']>=r-1]
    if pending:return slot(pending[0])+'见复活药，盯起身和补血，留尾速守尸。'
    if s.get('partial'):
        latest=[i for i,p in enumerate(rows) if p['down'] and not p.get('pendingRaise') and any(e['i']==i and e['k']=='倒地' for e in recent)]
        if latest:return slot(latest[0])+'刚见倒地，战报追赶中，核对拉起。'
        return '战报正在追赶，先看倒地和拉人，跟队集火。'
    down=[i for i,q in enumerate(state) if q['down'] and not rows[i].get('pendingRaise')]
    if down:
        i=down[0]
        if not any(e['i']==i and e['k']=='倒地' for e in recent):
            return slot(i)+'仍倒地，先看谁能拉，留尾速，其余清救援宠。'
        return slot(i)+'倒地，盯救援宠，尾速留一手守尸。'
    live=[i for i in live if not state[i]['down']]
    if not live:return '复核拉人和治疗，跟队集火。'
    for i in live:
        if state[i]['source']=='起身后再受击·核倒地' and state[i]['life']>=r-1:
            return slot(i)+'起身后又吃伤害，先核对回合末血条和倒地。'
    if any(e['k']=='特技' and e.get('side')=='敌' and e.get('label')=='法术反制' for e in recent):
        return '刚见法术反制，法系先查图标，受保护的目标交物理。'
    low=[i for i in live if not state[i]['weak_hp'] and 0<state[i]['hp'][1]<=.32*state[i]['cap'][0]]
    high=[i for i in live if not state[i]['weak_rage'] and state[i]['rage'][0]>=90]
    heal=[i for i in live if names[i] in ('灵月','普陀','佛门','无量','地府')]
    seals=[i for i in live if names[i] in ('盘丝','五庄','天宫','方寸','天魔')]
    guard={e['i'] for e in s['events'] if e['k']=='特技' and e.get('side')=='敌' and e.get('label')=='天地护法'}
    high.sort(key=lambda i:(i not in guard,i not in heal))
    risky=[i for i in heal if not state[i]['down'] and not state[i]['conflict']
           and state[i]['rage'][1]>=90 and sum(rows[i]['rounds'].get(j,[0])[0] for j in (r-1,r))>=3000]
    many=[i for i in high if i in guard or i in heal]
    if len(many)>=2 and not low:
        return slot(many[0])+'和'+slot(many[1])+'都可能开大特技，分人控怒，别重复。'
    if any(e['k']=='特技' and e.get('side')=='敌' and e.get('label')=='天地护法' for e in recent):
        return '对面刚开法防，先查图标，法系留爆发，物理清卡速宠。'
    if not low and not high:
        for i in live:
            q=state[i]
            if q['life'] and q['life']>=r-1 and q['basis'] in ('枯木回怒范围','起身实读回怒') and q['rage'][0]>=40:
                return slot(i)+'刚起有怒，先核能否出手，留补刀防反打。'
    if risky and not low and not high:
        i=max(risky,key=lambda j:rows[j]['turn'])
        return slot(i)+'刚吃集火，先核补血和控怒，没把握转清救援宠。'
    if low:
        i=min(low,key=lambda i:state[i]['hp'][1])
        if state[i]['life'] and state[i]['life']>=r-1 and state[i]['hp'][0]>0:
            return slot(i)+'刚起低血，卡在治疗前补刀，另一手压救援宠。'
        if not state[i]['hp'][0]:return slot(i)+'血线可能见底，先确认倒地和补血，尾速留守。'
        return slot(i)+'估计低血，物理点他，法系补刀，有保护转清他宠。'
    if high:
        i=high[0]
        if i in guard:return slot(i)+'放过天地护法，核对先手控怒，法系看图标再爆发。'
        return slot(i)+'估计高怒，能减怒先减他，输出清他的宠。'
    if any(e.get('dur') and e['r']+e['dur']==r for e in forms.values()):return '阵技预计结束，核对保护，输出集火前排。'
    from 战术账本 import ordered_events
    latest=[e for e in ordered_events(s) if e['r']>=r-1]
    for idx in range(len(latest)-1,-1,-1):
        e=latest[idx];i=e['i']
        if i not in live:continue
        if e['k']=='用药' and not e.get('by') and pack(e.get('drug',''))[1]==2 and not any(x['i']==i and x['k'] in ('倒地','复活','特技','减怒') for x in latest[idx+1:]):
            return slot(i)+'刚喝酒，盯大特技，封辅确认能否先手控怒。'
    for i in live:
        if state[i]['life'] and state[i]['life']>=r-1:
            return slot(i)+'刚起身，先看补血，留尾速跟伤，别漏救援宠。'
    if sum(n in ('魔王','龙宫') for n in names)>=2 and r==1:
        return '对面双法，辅助留怒接法防，输出先清高速宠。'
    if all(n=='待辨' for n in names):
        return '门派未看清，先保输出，集火威胁宠，留一手解封。'
    target=(seals or heal or live)[0]
    limited=[i for i in live if rows[i]['pet'] and 0<rows[i]['pet'][1]<=2]
    if limited:return slot(limited[0])+'余宠少，先清他的宠，尾速保我方输出。'
    if r==1:return '先看'+slot(target)+'出手，辅助保输出，宝宝集火前排。'
    if not any(p['received'] for p in rows):
        return '血线未确认，盯'+slot(target)+'，优先清前排，不强点人。'
    return '限制'+slot(target)+'，物法合清威胁宠，尾速留救人。'
