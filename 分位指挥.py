"""按本场角色和可见事件派位。未知装备、速度、存活和技能冷却不作保证。"""
from 战术账本 import ordered_events,recent_gap
from 面板估算 import infer
from 自动战术 import pack
def roles(team,r):
    result=list(team.get('schools') or [])[:5]
    result+=['待辨']*(5-len(result))
    for j,school in enumerate(result):
        if school not in ('五庄','天宫'):continue
        clues=[e for e in team.get('events',[]) if e['r']<=r and e['i']==j and e.get('role','').endswith(school)]
        kinds={e['role'] for e in clues}
        if len(kinds)==1:result[j]=next(iter(kinds))
        elif len(kinds)>1:
            hits=[e for e in clues if e.get('label')=='穿云斩' and e['role']=='力五庄']
            if len({e['r'] for e in hits})>=2:result[j]='力五庄'
    return result
def current_rage(s,i):
    # 角色与读数同位，且之后没有影响人物愤怒的事件，才参与派令。
    r=s['rd'];ours=s.get('ours') or {}
    value=s.get('shift',{}).get(str(r),{}).get(str(i))
    if type(value)!=int or not 0<=value<=150:return None
    last=next((e for e in reversed(s.get('shiftReadings',[])) if e['r']==r and e['i']==i),None)
    if last and (last.get('rage')!=value or not last.get('actor')
                 or last.get('actor')!=ours.get('actors',{}).get(str(i))):return None
    for e in ours.get('events',[]):
        if e['r']!=r or e['i']!=i:continue
        if not last:return None
        if e['k']=='用药' and (e.get('by') or '·宠' in e.get('note','')):continue
        if e['k'] in ('倒地','拉起待核','复活','特技','加怒','减怒','用药','伤害','灵印消耗'):
            if not e.get('ts') or not last.get('ts') or e['ts']>=last['ts']:return None
    return value

def assignments(s,rows,bars=None):
    r=s['rd'];ours=s.get('ours') or {};us=roles(ours,r);them=roles(s,r)
    def title(team,role,i):
        a=team.get('actors',{}).get(str(i),'')
        return f'{i+1} {a[:10]} {role[i]}'.replace('  ',' ')
    heal=('普陀','无量','佛门');assist=('灵月','地府');seal=('封五庄','方寸','天魔','盘丝','高速天宫','封天宫')
    magic=('龙宫','魔王','鬼谷','魔天宫','风雷天宫');phys=('力五庄','天策','力天宫','万兽','无名','力天魔')
    ally_events=list(ordered_events(dict(ours,rd=r,names=us,events=ours.get('events',[]),
        **{k:s[k] for k in ('start','logGap','missingRounds','overflowRounds','overflowRound') if k in s})))
    q=[infer(s,i) for i in range(5)]
    events=list(ordered_events(s));recent=[e for e in events if e['r']>=r-1]
    seen=lambda label:any(e['k']=='特技' and e.get('side','敌')=='敌' and e.get('label')==label for e in recent)
    reflect=seen('法术反制');shield=seen('天地护法')
    slower=seen('迟滞') or seen('群体迟滞') or seen('群体疾速')
    halted=seen('止戈') or seen('群体止戈')
    protect_seen=seen('守护') or seen('群体守护') or seen('莲心琉璃')
    boost=seen('激励') or seen('群体激励')
    # 更早的缺轮由 infer 逐人标成弱估计，见到起身实回或校准后自行恢复。
    partial=bool(s.get('partial') or recent_gap(s))
    down=[i for i in range(5) if q[i]['down'] or rows[i]['down'] or rows[i].get('pendingRaise')]
    live=[i for i in range(5) if i not in down and them[i] not in ('待辨','未知','')]
    from 怒装推断 import gear,cost,BASE
    watched={};edge={};used=set()
    for e in recent:
        if e['r']==r and e['k']=='特技' and e.get('side','敌')=='敌':used.add(e['i'])
    for e in events:
        skill=e.get('label')
        if e['k']=='特技' and e.get('side','敌')=='敌' and skill in ('天地护法','群体清心','群体净心','天降甘霖','法术反制'):
            i=e['i']
            if i not in live or i in used:continue
            rate,_=gear(events,i,them[i])
            # 只把已见特技列入预警。未知减耗时，按未减耗的门槛核下界。
            required=cost(BASE[skill],rate or 100)[1]
            if not partial and not q[i]['weak_rage'] and q[i]['rage'][0]>=required:
                watched[i]=skill
            # 只提醒接近门槛，不把未知装备当作八折，不凭上界派减怒。
            elif not partial and not q[i]['weak_rage'] and '天魔' not in them[i]:
                lo,hi=q[i]['rage'];floor=cost(BASE[skill],rate or 80)[0]
                if hi-lo<=24 and lo<required and hi>=floor-12:
                    edge[i]=(skill,floor)
    for i in watched:edge.pop(i,None)
    def strong(i):return i in watched or (i not in used and i not in edge and not partial and not q[i]['weak_rage'] and q[i]['rage'][0]>=90)
    def fragile(i):return not partial and not q[i]['weak_hp'] and not q[i]['conflict'] and 0<q[i]['hp'][0]<=q[i]['hp'][1]<=.32*q[i]['cap'][0]
    def drank(i):
        for e in reversed(recent):
            if e['i']!=i:continue
            if e['k'] in ('倒地','复活','减怒') or (e['k']=='特技' and e.get('side','敌')=='敌'):return False
            if e['k']=='用药' and not e.get('by') and pack(e.get('drug',''))[1]==2:return True
        return False
    # 反制特技的施放者不是必然的保护目标。优先限制施法者，不盲点其本人。
    counter=next((e['i'] for e in reversed(recent) if e['k']=='特技' and e.get('label')=='法术反制' and e.get('side','敌')=='敌' and e['i'] in live),None)
    control=sorted(live,key=lambda i:(i not in watched,not drank(i),not strong(i),i!=counter,i not in edge,them[i] not in heal+assist,them[i] not in seal))
    focus=sorted(live,key=lambda i:(not fragile(i),q[i]['hp'][1] if fragile(i) else 0,them[i] not in magic+phys,them[i] not in ('魔王','龙宫'),i))
    casters=[i for i in live if them[i] in magic]
    bruisers=[i for i in live if them[i] in phys]
    threats=bruisers+casters
    solo=threats[0] if len(threats)==1 and len(live)==5 and sum(them[i] in heal+assist+seal for i in live)==4 else None
    if solo is not None and not partial and not any(fragile(i) for i in live):
        focus=[solo]+[i for i in focus if i!=solo]
    target=focus[0] if focus else None
    ctl=control[0] if control else None
    def enemy(i):return '敌'+str(i+1)+(them[i] if them[i] not in ('待辨','未知') else '号') if i is not None else '待辨目标'
    def friend(i):return '我'+str(i+1)+(ours.get('actors',{}).get(str(i)) or us[i])[:5]
    low=[i for i,v in enumerate(bars or []) if v is not None and 0<v<=35]
    low.sort(key=lambda i:bars[i])
    fallen=set();pending_raise=set()
    for e in ally_events:
        if e['k']=='倒地':fallen.add(e['i']);pending_raise.discard(e['i'])
        if e['k']=='拉起待核':pending_raise.add(e['i']);fallen.add(e['i'])
        if e['k'] in ('复活','回血','本人行动','流派线索','出宠'):fallen.discard(e['i'])
    if bars:fallen.difference_update(j for j,v in enumerate(bars) if v)
    fallen=sorted(fallen)
    # 人宠分别判断是否出手。受击、被选为目标和宠物代喂都不消耗人物行动。
    acted={}
    for e in ally_events:
        if e['r']!=r or e.get('side','敌')!='敌':continue
        k=e['k']
        if k in ('本人行动','流派线索','出宠','召回','孩子','特技') or (k=='用药' and not e.get('by') and '·宠' not in e.get('note','')):
            acted[e['i']]=e.get('label') or e.get('drug') or k
    unavailable=set(fallen)|set(acted)
    output=[i for i in range(5) if us[i] in phys+magic and i not in unavailable]
    # 本场己方战报按己方坐标记为“敌”。不把对手使用的技能分给己方。
    seen_skills=[set() for i in range(5)]
    for e in ally_events:
        if e['k']=='特技' and e.get('side','敌')=='敌' and 0<=e['i']<5:seen_skills[e['i']].add(e['label'])
    def resource(i):
        return current_rage(s,i)
    def ready(i,skill):
        if i in unavailable or skill not in seen_skills[i] or resource(i) is None:return False
        if any(e['r']==r and e['i']==i and e['k'] in ('复活','特技','本人行动','出宠') for e in ally_events):return False
        discount,_=gear(ally_events,i,us[i])
        return resource(i)>=cost(BASE[skill],discount or 100)[1]
    physical=[i for i in output if us[i] in phys]
    spells=[i for i in output if us[i] in magic]
    point=(physical or output or [None])[0]
    protect=(low or ([point] if point is not None else [None]))[0]
    if not low and shield:protect=next((x for x in output if us[x] in phys),protect)
    pending_raise.intersection_update(fallen)
    rescue=next((j for j in fallen if j not in pending_raise),None)
    patient=friend(protect) if protect!=None else '己方输出'
    primary=enemy(target);lock=enemy(ctl)
    danger=ctl is not None and (strong(ctl) or drank(ctl))
    burst=target is not None and fragile(target) and not down and not reflect and not shield
    check=partial or not live
    if threats and not check and not danger and ctl not in edge and counter is None and (solo is not None or (rescue is not None and threats) or (len(bruisers)>=2 and low) or (boost and bruisers)):
        ctl=next((i for i in threats if them[i]=='天策'),threats[0])
        control=[ctl]+[i for i in control if i!=ctl];lock=enemy(ctl)
    # 只知道敌方用过止戈，未必命中本队物理。保留核图标分支并让可用法系接主攻。
    if halted and not (shield or reflect) and not check:
        point=next((j for j in spells if j not in low),point)
        if not low and point is not None:protect=point;patient=friend(protect)
    if point in low:point=next((j for j in physical+spells if j not in low),None)
    if point is None or fallen:burst=False
    if burst and (target in edge or protect_seen or (halted and point in physical)) and len([i for i in output if i not in low])<2:
        burst=False
    if burst and ctl==target and len(control)>1 and not danger:
        control=control[1:]+control[:1];ctl=control[0];lock=enemy(ctl)
    # 爪印表示剩余携带量，不能证明当前宠物在场。重新召唤才解除离场标记。
    absent=set()
    for e in events:
        if e['r']<=s.get('logGap',0):continue
        if e['k'] in ('召回','宠离场'):absent.add(e['i'])
        elif e['k'] in ('出宠','孩子','宠行动'):absent.discard(e['i'])
    pet_focus=[i for i in focus if i not in absent]
    if not burst and target in absent and pet_focus:
        target=pet_focus[0];primary=enemy(target)
    backup=next((enemy(i)+'的宠' for i in pet_focus if i!=target),'在场救援宠')
    reduction=next((j for j in range(5) if j not in fallen and us[j] in seal and ready(j,'绵里藏针')),None)
    prevent=next((j for j in range(5) if j not in fallen and us[j] in assist+seal+heal and ready(j,'天地护法') and not (j==reduction and danger)),None)
    guarded=any(e['k']=='特技' and e.get('side','敌')=='敌' and e.get('label')=='天地护法' and e['r']>=r-1 for e in ally_events)
    if check or rescue is not None or low or len(casters)<2 or guarded or ((danger or ctl in edge) and prevent is not None and us[prevent] in seal):prevent=None
    if reduction is None and danger and not check and rescue is None and not low:
        reduction=next((j for j in range(5) if j not in fallen and j!=prevent and us[j] in assist and ready(j,'绵里藏针')),None)
    # 171届R3是单体反制场景，施放者与受保护者分开。保留治疗和控怒各自出手。
    reflector=None
    if (not check and rescue is None and len(casters)>=2 and protect is not None
        and prevent is None and not guarded and not any(e['r']>=r-1 and e['k']=='特技' and e.get('side','敌')=='敌' and e.get('label')=='法术反制' for e in ally_events)):
        reflector=next((j for j in range(5) if us[j] in assist+seal and j not in fallen and j!=reduction
            and not (us[j] in seal and (danger or ctl in edge)) and ready(j,'法术反制')),None)
    if danger and reduction is not None and not check:
        # 先把控怒位置分给本轮实读足够的队员。
        control=control[1:]
    else:reduction=None
    if check:goal='战报待核，先保己方输出，确认存活再集火'
    elif reflect:goal='刚见反制，法系停点受保护目标'
    elif shield:goal='刚见天地护法，物理压宠，法系核图标'
    elif down:goal='核对'+enemy(down[0])+'起身，压救援宠'
    elif burst:goal='点杀'+primary+'，先查琉璃和保护'
    elif ctl in edge:goal='先限'+lock+'，单清宠防送怒'
    elif danger:goal='先限'+lock+('，防'+watched[ctl] if ctl in watched else '，核对怒气')
    else:goal='压'+primary+'的宠，限制'+lock
    if rescue!=None:goal='先核倒地，救'+friend(rescue)+'，防二次倒地'
    elif low:goal='保'+patient+'，实读'+str(bars[protect])+'% · '+goal
    if not check and reflect and counter is not None and rescue is None and not low:
        goal='刚见反制，先限'+lock+'，法系核图标'
    if not check and solo is not None and ctl not in edge and not (danger or shield or reflect or down or burst or low or rescue is not None):
        goal='限单核'+lock+'，先清同位宠，再核保护'
    if prevent is not None:goal=friend(prevent)+'核法防，'+goal
    if reduction is not None and burst:goal='控怒'+lock+'，'+goal
    if not check and ctl not in edge and point is not None and not burst and not danger and not down and not shield and not reflect and solo is None and rescue is None and not low and prevent is None and len(physical)>1:
        goal=friend(point)+'领清'+primary+'的宠，其余看血跟进'
    if check:case='战报待核';why='只按在场线索分工，不用残缺血怒定点杀'
    elif rescue is not None:case='今年勇 · 168届 R15';why='救人与接血分开，留人防起身再倒'
    elif reflect or prevent is not None:case='任剑 · 171届 R6 / R23';why='双法先核反制和法防，留住关键出手'
    elif low:case='今年勇 · 165届 R18';why='我方低血，优先稳住出手位，再压对方主攻'
    elif down:case='今年勇 · 167届 R30';why='核实谁能拉，起身后再限输出'
    elif burst:case='今年勇 · 167届 R13–14';why=primary+'估血上界'+str(q[target]['hp'][1])+'，先查保护和补刀'
    elif danger:case='双队半决赛 · R6';why=lock+('刚喝酒，先复核' if drank(ctl) else '估怒下界'+str(q[ctl]['rage'][0]))+'，优先压特技'
    elif ctl in edge:
        skill,threshold=edge[ctl]
        case='今年勇对超凡 · R9';why=lock+'估怒'+str(q[ctl]['rage'][0])+'～'+str(q[ctl]['rage'][1])+'，'+skill+'参考最低'+str(threshold)+'怒'
    elif solo is not None:case='双队半决赛 · R10';why='单核阵容，先限制唯一输出'
    elif len(physical)>=2:case='任剑 · 年度决赛';why='双物理分主攻和跟进，避免空追'
    else:case='双队 · 166届开局';why='先清宠，保主攻，等可确认的低血机会'
    response=not check and rescue is None and not low and not down and not (shield or reflect or prevent is not None)
    if response and halted and physical:
        case='今年勇对风驰 · R2';why='刚见止戈，核物理图标，未确认前不靠物理单人收尾'
        if burst:goal=friend(point)+'领打'+primary+'，物理核止戈'
    elif response and slower:
        case='双队半决赛 · R2';why='刚见变速，重新核对控怒、拉人和补刀顺序'
    elif response and protect_seen and not burst:
        case='150排位 · 守护';why='刚见保护类技能，核目标后再决定是否转人'
    elif response and boost and bruisers and not burst and not danger and ctl not in edge:
        case='今年勇对风驰 · R2';why='刚见激励，先限物理出手，再压其宠'
    if reflector is not None:
        case='任剑 · 171届 R3';why=friend(reflector)+'本轮'+str(resource(reflector))+'怒，已见反制，核对双方出手顺序'
        if not (burst or danger or low):goal='双法在场，核反制保'+patient+'，输出先清宠'
    actions=[];sealers=0;healers=0
    saver=next((i for i in range(5) if i not in unavailable and us[i] in heal),None)
    if saver is None:saver=next((i for i in range(5) if i not in unavailable and us[i] in assist),None)
    for j,role in enumerate(us):
        foe=None;tag='协同';alt='核对封印和速度，未确认技能可用就跟队。'
        if j in fallen:
            tag='待起';act='核实倒地，等拉起';alt='起身后先核对实回与怒气，再决定能否出手。'
        elif j in acted:
            tag='已动';act='已动 · '+acted[j];alt='看本轮落点，人物下轮再安排，宠物单独核对。'
        elif j==reflector:
            tag='保护';act='核反制保'+patient
            alt='先确认法系目标和速度，已被保护则改保另一受压位。'
        elif j==prevent:
            tag='保护';act='核图标，能开天地就开';alt='双法在场，已覆盖则保'+patient+'，不重复开。'
        elif j==reduction:
            foe=ctl;tag='限制';act='绵里藏针压'+lock
            alt='先核冷却与速度，不能减怒就'+('封同目标。' if role in seal else '保'+patient+'出手。')
            if foe in watched:alt='防'+watched[foe]+'，'+alt
        elif role in heal+assist:
            tag='保护'
            if rescue!=None and j==saver:
                act='能拉则救'+friend(rescue);alt='先看断魂与回合末毒伤，不能拉就保护救援宠。'
            elif rescue is not None and not low:
                act='起后接血'+friend(rescue) if role in heal or role=='灵月' else '护'+friend(rescue)+'起身'
                alt='等'+friend(saver)+'拉起，确认无断魂、封印再接状态。'
            elif role in heal:
                who=low[min(healers,len(low)-1)] if low else protect;healers+=1
                act=('补血' if low else '预保')+(friend(who) if who!=None else patient)
                if not low and role=='普陀' and who is not None:
                    act='可用琉璃保'+friend(who)
                    alt='若已受保护，先核对解封和法防衔接。'
                if low:alt='确认目标没被抬满，已满则转保另一受压位。'
            else:
                act=('起身后保'+friend(rescue) if rescue!=None else '保'+patient+'出手')
                if role=='地府' and threats and not check and not low and rescue is None:
                    foe=next((x for x in threats if x!=ctl),threats[0])
                    act='干扰'+enemy(foe)+'出手'
                alt='先核封印，能解先解；对面双法留意法防衔接。' if role=='灵月' else '对面有隐身宠先核对鬼眼覆盖。'
        elif role in seal and sealers<len(control):
            foe=control[sealers];sealers+=1;tag='限制'
            act='封'+enemy(foe)
            alt='已被控就改限'+enemy(next((i for i in control if i!=foe),None)) if len(control)>1 else '已被控则保己方出手。'
            if foe in watched:alt='曾用'+watched[foe]+'，怒下界达参考耗怒，先核冷却和封印。'
        elif role in magic+phys and target!=None:
            foe=target;tag='输出'
            if role in magic and (reflect or shield):act='查法防，留爆发';alt='图标未消失时转清无保护的救援宠。';foe=None
            elif rescue is not None and ctl in threats and not check:
                foe=ctl;act='压'+lock+'的宠';alt='先保救援位，若敌方宠已退则转清守尸宠。'
            elif down:
                foe=ctl;act='查'+lock+'的宠';alt='确认是救援宠再清，留一人看'+enemy(down[0])+'是否被拉起。'
                if not check and j==output[-1] and len(output)>1:
                    act='看敌'+str(down[0]+1)+'起身再补';alt='核出手顺序，来不及守就清'+lock+'的救援宠。';foe=None
            elif burst:
                act=('主点' if j==point else '跟点补刀' if j==(spells or [None])[0] or len(output)==2 else '核血再补')+primary
                alt='若被琉璃保护或已抬血，改清同位宠。'
                if j!=point:alt='核对与'+friend(point)+'的出手顺序，目标已倒转清'+backup+'。'
            else:
                act=('跟清' if len(physical)>1 and j!=point else '清')+primary+'的宠'
                alt='确认宠在场，已离场改清'+backup+'。'
        elif role in ('五庄','天宫') and control:
            foe=control[(sum(x in seal for k,x in enumerate(us) if k not in fallen and k not in (prevent,reduction,reflector))+sum(x in ('五庄','天宫') and k not in fallen for k,x in enumerate(us[:j])))%len(control)]
            act=f'封系限敌{foe+1}／'+('输出跟敌' if burst else '输出清敌')+str(target+1)+('' if burst else '宠')
            alt='流派未定，若走输出则'+('跟点'+primary if burst else '清'+primary+'的宠')+'。'
        else:act='核对战况，先保人' if check else '门派待辨，跟队清宠'
        if partial and foe is not None:act='核实后'+act
        if j==point and role in phys and burst and role=='天策':alt='能扫且无保护再扫，血线不足改清宠。'
        if j in spells and not burst and not reflect and not shield and not down and not check and rescue is None and point in physical and ctl not in edge:
            act='看宠血跟清'+primary+'宠'
            alt='若'+friend(point)+'已经清掉，转清'+backup+'。'
        if tag=='限制' and foe in edge:
            alt='防'+edge[foe][0]+'，怒量未确定，先封控，别交双减怒。'
        if tag=='输出' and ctl in edge and not burst and not down and rescue is None and not (reflect or shield):
            if role in magic:act='单清'+primary+'宠'
            alt='避开'+lock+'，防蹭血送怒。宠已走就清'+backup+'。'
        if tag=='限制' and foe in watched and watched[foe] not in alt:alt='防'+watched[foe]+'，'+alt
        if response and j in physical and halted:
            act='查止戈再'+act
            alt='被限则先保人或补宠，未被限按原目标打。'
        elif response and slower and (j in output or tag=='限制'):
            alt='先核变速后能否赶在对手前。'+alt
        elif response and protect_seen and j in physical and burst:
            alt='先看守护或琉璃落点，目标已受保护就清同位宠。'
        if j in output and j in low:act='能出手再'+act;alt='仅剩'+str(bars[j])+'%，先确认能出手，危险则防御。'
        actions.append(dict(title=title(ours,us,j),act=act,alt=alt,foe=foe,tag=tag,rage=resource(j) if j not in fallen else None))
    if burst and rescue is None and not low and output:
        for i,x in enumerate(actions):
            if not slower and x['tag']=='限制' and x['foe']!=target and x['foe'] not in watched and x['foe'] not in edge and i!=reduction:
                x['alt']='先查'+primary+'的保护，主攻被封时改保出手。'
            if us[i]=='灵月' and x['tag']=='保护' and i not in (prevent,reflector):
                x['act']='保'+patient+'主攻' if protect in output else x['act']
    # 同一主攻由普陀管血线，灵月负责解控。不能占用已经派去反制或控怒的人。
    if not check and rescue is None and not low and protect in output and any(
            us[i]=='普陀' and x['tag']=='保护' and i!=prevent for i,x in enumerate(actions)):
        for i,x in enumerate(actions):
            if us[i]=='灵月' and x['tag']=='保护' and i not in (prevent,reflector):
                x['act']='查封，能解先解我'+str(protect+1)
                x['alt']='主攻未封就查己方封系，均能出手则保留解封，核对法防。'
    if pending_raise:
        waiting=min(pending_raise)
        for i in pending_raise:
            actions[i].update(act='已见拉人，核起身',alt='未见实回，先别重复拉。起身后看血条再接药。')
        if rescue is None:
            goal=friend(waiting)+'已见拉人，核起身再接血'
            why='拉人未见实回，留药防重复，核对是否被守尸'
            case='起身待核'
            if saver is not None and saver not in (prevent,reflector,reduction):
                actions[saver].update(act='起后接血'+friend(waiting),alt='确认起身且缺血再补，不重复拉人。',foe=None,tag='保护')
    if acted and not fallen and not low and not output and not check and point is None:
        goal='核已动位置和宠物，等下轮战报' if len(unavailable)==5 else '输出已动或未辨，余位保人、核宠物'
    from 宠物分工 import assign_pets
    assign_pets(ours,ally_events,r,actions,fallen,low,bars,target,ctl,point,burst,check,
                bool(reflect or shield or ctl in edge),down,protect_seen,s.get('logGap',0))
    if rescue is not None and not check:
        life=[e['k'] for e in ally_events if e['i']==rescue and r-1<=e['r']<=r and e['k'] in ('复活','倒地')]
        if life[-2:]==['复活','倒地']:
            case='起身后再次倒地'
            goal=friend(rescue)+'起后又倒，先压守尸位，核尾速再拉'
            why='先确认守尸者的出手顺序，救人与接血分开，不重复交九转'
            if saver is not None and actions[saver]['tag']=='保护' and saver not in (prevent,reflector,reduction):
                actions[saver].update(act='核尾速再救我'+str(rescue+1),alt='确认断魂已消失，能在守尸之后出手且有人接血再拉。')
        elif saver is None:
            helper=next((j for j,x in enumerate(actions) if x.get('petTarget')==rescue and x.get('petDrug')=='九转'),None)
            if helper is not None:
                goal=f'我{helper+1}宠核九转救我{rescue+1}，先查断魂和速度'
                why='人物救援位暂不可用，先核宠主药格，下一手接血'
            else:
                goal=friend(rescue)+'倒地，未确认救援位，先保下一手'
                why='未见可用治疗或可给药的宠物，先核出手和药格'
    if not check and not fallen and not low and not down:
        # 兼顾今年勇的控宠与任剑的反制处理。蛇影优先拔护航宠，法宠看保护再补。
        cleaners=[j for j,x in enumerate(actions) if x['pet'].startswith('蛇影清')]
        if burst and cleaners:
            why='我'+str(cleaners[0]+1)+'蛇影清同位宠，人物点'+primary+'，核保护'
            case='综合 · 控宠与点杀'
        if reflect:
            for j,x in enumerate(actions):
                if x['petType']=='法宠' and x['pet'].startswith('避法防'):
                    x['petAlt']='先看反制落点，不能单点无保护的救援宠就防御。'
    for i in absent:
        # 仅改清宠指令，人物的封印与击杀目标不随之改变。
        for mark in (enemy(i)+'的宠',enemy(i)+'宠','敌'+str(i+1)+'宠'):
            replacement=enemy(pet_focus[0])+'的宠' if pet_focus else '在场救援宠'
            goal=goal.replace(mark,replacement)
            for x in actions:
                if mark in x['act'] and x['tag']=='输出':
                    x['foe']=pet_focus[0] if pet_focus else None
                for key in ('act','alt','pet','petAlt'):
                    x[key]=x[key].replace(mark,replacement)
    if s.get('logGap') and not check:why+='；R'+str(s['logGap'])+'有漏报，带*估值只作参考'
    return dict(goal=goal,case=case,why=why,actions=actions,enemy=[title(s,them,i) for i in range(5)],round=r)
