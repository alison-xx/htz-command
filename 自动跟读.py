import collections,time,re
from 自动战术 import parse,norm,MEDS
import unicodedata

def pet_key(name):
    name=norm(name)
    name=re.sub(r'^(.{2,10}?)[业2]*\1$',r'\1',name)
    # 召唤提示与下一句黏在一起，分隔字符常被读成业或2。
    return re.split(r'(?<=[一-龥])(?:业|2(?!\d))',name,1)[0] if len(name)>=3 else name

def unresolved_meds(state,lines,rd,actors):
    # 即便同一行中已识别了受治疗者，也要单独检查施药者。
    added=[]
    for line in lines:
        s=unicodedata.normalize('NFKC',line).replace(' ','')
        for d in re.finditer(r'(?:使用了?|服用了?|吃下了?|喝了(?:一口)?)\[?('+MEDS+r')',s):
            prefix=s[:d.start()].rstrip(',:·.√vV%“”')
            if re.search('无法$|不能$|未能$|禁止$|没有$',prefix) or re.match('(?:·擂)?(?:失败|未成功)',s[d.end():]):continue
            pair=re.search(r'(.+)(?:对|给|为)([^,。]{1,24})$',prefix)
            pref=pair[1] if pair else prefix
            name=norm(re.split(r'[，,。:#“”]|召唤了?|回合|业|擂|状态',pref)[-1])
            if not name or any(norm(pref).endswith(a) for a in actors):continue
            name=name[-9:]
            name=re.sub('(?<=[一-龥])一(?=[一-龥])','',name)
            key=(rd,name,d[1])
            pending=state.setdefault('unassignedMeds',[])
            if any((q['r'],q['by'],q['drug'])==key for q in pending):continue
            entry=dict(r=rd,by=name,drug=d[1],line=line)
            pending.append(entry);added.append(entry)
    return added

def paired_lines(enemy,ally,lines,rd,state):
    # 两边先按本页召唤记录查重。遇到同名，暂缓归属，保留治疗和拉起线索。
    # 识别召唤句末黏连的下一名角色，双方姓名只用于分句，不用于跨队记账。
    nicks={n for m in (enemy,ally) for n,i in m.aliases.items() if 0<=i<5 and len(n)>=2}
    if nicks:
        split=re.compile(r'(召唤了?[^,，。]{2,18}?)(?:[“”业]+)?(?=(?:'+'|'.join(map(re.escape,sorted(nicks,key=len,reverse=True)))+r')[.．，:：√vV业]*[对向])',re.I)
        lines=[split.sub(r'\1。',line) for line in lines]
    groups=[]
    for m in (enemy,ally):
        team=dict(m.summons)
        people={n:i for n,i in m.aliases.items() if 0<=i<5}
        old=set(team.values())|set(m.aliases)
        for line in lines:
            if not re.search('召唤|放出|派出|召回',line):continue
            for e in parse(line,people,rd):
                if e['k'] in ('出宠','孩子') and e.get('petname'):team[e['i']]=pet_key(e['petname'])
        groups.append(old|set(team.values()))
    blocked=groups[0]&groups[1]
    # 同句目标名和受伤名相互印证。仅修受伤人，不扩展永久别名。
    candidates={}
    pets=set(enemy.summons.values())|set(ally.summons.values())
    for side,team in enumerate(groups):
        for n in team:
            if len(n)>=2:candidates.setdefault(n[-2:],[]).append((side,n))
    repaired=set()
    def fix(m):
        a,b=m[1],m[3]
        if sorted((len(a),len(b)))!=[2,3] or a[-2:]!=b[-2:]:return m[0]
        choices=candidates.get(a[-2:],[])
        if len(choices)!=1:return m[0]
        side,n=choices[0]
        idx=(enemy,ally)[side].aliases.get(n,-1)
        long=max((a,b),key=len)
        if n in pets or len(n)!=3 or not 0<=idx<5 or b==n:return m[0]
        if n!=long and {long[0],n[0]}!={'鳐','鳄'}:return m[0]
        repaired.add((side,idx,m[4]))
        return m[0][:m.start(3)-m.start()]+n
    if candidates:
        pair=re.compile(
            r'(?:攻击|对|向)([一-龥]{2,3})([“”."．√vV,，:：]+|[“”."．√vV,，:：]*使用了?\[[一-龥]{2,10}\][,，]*)([一-龥]{2,3})(?=[.．√vV,，:：]*(?:受到|遭受)了?(\d+)点伤害)')
        lines=[pair.sub(fix,line) for line in lines]
    actions,unknown=enemy.lines(lines,rd,blocked)
    mine,left=ally.lines(lines,rd,blocked)
    for side,items in enumerate((actions,mine)):
        for e in items:
            if e['k']=='伤害' and (side,e['i'],e['v']) in repaired:
                e.update(pairedName=True,via='目标与受伤名交叉')
    actors={n for m in (enemy,ally) for n,i in m.aliases.items() if i>=0 and n not in blocked}
    pending=unresolved_meds(state,lines,rd,actors)
    other=[u for u in unknown if u in left]
    for q in pending:
        if q['line'] not in other:other.append(q['line'])
    return actions,[e for e in mine if e.get('side')!='我'],other,pending

class Match:
    def __init__(self):
        self.reads={};self.aliases={};self.hits=collections.Counter()
        self.processed=set();self.prev=set();self.recent={};self.stable={};self.lastframes={}
        self.page=None
        self.pending_raise={};self.summons={};self.unknown=0;self.haslog=False;self.lastlog=0
    def preferred(self,i,old,nick):
        n=norm(nick);orig=norm(old)
        if self.aliases.get(n)!=i or n.isdigit():return old
        if not orig or orig==n:return old or nick
        if n in orig:return old
        count=self.reads.get((n,i),0)
        if orig in n and len(n)<=8 and count>=3:return nick
        return nick if count>=max(5,self.reads.get((orig,i),0)+3) else old
    def names(self,labels):
        for nick,i in labels.items():
            n=norm(nick)
            if len(n)<2:continue
            if n in self.aliases and self.aliases[n]!=i:
                self.aliases[n]=-1
                continue
            self.reads[n,i]=self.reads.get((n,i),0)+1
            if self.reads[n,i]>=2 and self.aliases.get(n)!=-1:
                if i>=5:
                    self.aliases={k:v for k,v in self.aliases.items() if v!=i}
                self.aliases[n]=i
    def bind_summon(self,event):
        if event.get('k') not in ('召回','出宠','孩子'):return
        self.summons.pop(event['i'],None)
        name=pet_key(event.get('petname',''))
        if name:self.summons[event['i']]=name
        self.aliases={k:v for k,v in self.aliases.items() if 0<=v<5}
        for i,name in self.summons.items():
            if list(self.summons.values()).count(name)==1 and name not in self.aliases:self.aliases[name]=i+5
    def fresh(self,lines,rd):
        """与本轮已读正文首尾相接后，返回确属新出现的行号。接不上就返回空集，按同屏条数去重。"""
        keys=tuple(re.sub(r'[^0-9a-z一-龥ε]','',l.lower()) for l in lines)
        _,old,broken=self.page if self.page and self.page[0]==rd else (rd,(),False)
        if not keys:return set()
        if not old:
            self.page=rd,keys,False
            return set()
        def inside(part):return any(old[n:n+len(part)]==part for n in range(len(old)-len(part)+1))
        # 首行可能被面板上缘截去前半句。
        if inside(keys) or (len(keys)>2 and inside(keys[1:])):return set()
        best=0
        for skip in (0,1):
            for n in range(min(len(old),len(keys)-skip),1,-1):
                if old[-n:]!=keys[skip:skip+n]:continue
                if skip and not (len(old)>n and keys[0] and old[-n-1].endswith(keys[0])):continue
                best=max(best,skip+n);break
        if not best:
            self.page=rd,old+keys,True
            return set()
        # 手动回翻后再往下滚，前文一致的行仍是旧行。中间断过页时只比前一行，更保守。
        span=2 if broken else 3
        known={old[n:n+span] for n in range(len(old)-span+1)}
        found={n for n in range(best,len(keys)) if n+1<span or keys[n+1-span:n+1] not in known}
        self.page=rd,old+keys[best:],broken
        return found
    def lines(self,lines,rd,blocked=()):
        actions=[];others=[];counts=collections.Counter();shown=collections.Counter()
        fresh=self.fresh(lines,rd)
        active={n:i for n,i in self.aliases.items() if i>=0 and n not in blocked}
        for row,line in enumerate(lines):
            confirm={i for i,r in self.pending_raise.items() if r<=rd}
            parsed=parse(line,active,rd,confirm)
            if not parsed:
                others.append(line);continue
            self.haslog=True;self.lastlog=time.monotonic()
            for e in parsed:
                key=action_key(e)
                if e['k'] in ('用药','宠行动') and (rd,key,1) in self.processed:continue
                shown[key]+=1
                if row in fresh:
                    # 前一处已滚出屏幕，本屏只剩一条也不是重复。
                    n=1
                    while (rd,key,n) in self.processed:n+=1
                    uid=(rd,key,n)
                else:
                    counts[key]+=1
                    uid=(rd,key,counts[key])
                    if uid in self.processed or (rd-1,key,counts[key]) in self.processed and (key,counts[key]) in self.prev:continue
                self.processed.add(uid)
                if e['k']=='拉起待核':self.pending_raise[e['i']]=rd
                elif e['k'] in ('复活','倒地','本人行动','出宠','流派线索'):self.pending_raise.pop(e['i'],None)
                if e['k'] in ('伤害','回血','复活'):
                    token=(rd,e['i'],'回血' if e['k']=='复活' else e['k'],str(e.get('v')))
                    if self.lastframes.get(token,0)>0:
                        self.lastframes[token]-=1
                        if e['k']=='复活':actions.append(dict(e,v=''))
                        continue
                if e['k'] in ('出宠','召回','孩子'):
                    self.bind_summon(e)
                    active={n:i for n,i in self.aliases.items() if i>=0 and n not in blocked}
                actions.append(e)
        self.prev={(k,j+1) for k,n in shown.items() for j in range(n)}
        return actions,others
    def floating(self,vals,rd):
        events=[];found=set(vals);now=time.monotonic()
        for k in found:
            if (self.haslog and now-self.lastlog<4 and k[1]!='回血') or k not in self.stable or now-self.stable[k]>1.25 or now-self.recent.get(k,-100)<3:continue
            i,typ,value=k
            # 事件键还含技能名、宠名等，飘字只核对同轮同位、类型与数值。
            kinds=('回血','复活') if typ=='回血' else (typ,)
            if any(r==rd and key[0]==i and key[1] in kinds and str(key[2])==str(value)
                   for r,key,_ in self.processed):continue
            self.recent[k]=now;token=(rd,i,typ,str(value))
            self.lastframes[token]=self.lastframes.get(token,0)+1
            events.append(dict(i=i,k=typ,v=str(value),r=rd,note='飘字双帧估计'))
        self.stable.update({k:now for k in found})
        self.stable={k:t for k,t in self.stable.items() if now-t<1.25}
        return events
def action_key(e):
    # 同一回合主人与召唤物可分别给药。
    drug=(e.get('drug'),e.get('by') or '本人') if e['k']=='用药' else e.get('drug')
    return e['i'],e['k'],e.get('v'),e.get('label'),drug,e.get('petname'),e.get('by') if e['k']=='宠行动' else None
def tabulate(s,rows):
    out=['回合\t对方编号\t门派\t伤害\t实回\t净扣\t累计净扣\t记录条数']
    totals=[0]*5
    for r in range(s.get('start',1),s['rd']+1):
        for i,p in enumerate(rows):
            a,b=p['rounds'].get(r,[0,0]);totals[i]+=a-b
            count=sum(1 for e in s['events'] if e['r']==r and e['i']==i and e['k'] in ('伤害','回血','复活'))
            out.append('\t'.join(map(str,[r,i+1,s['schools'][i],a if count else '',b if count else '',a-b if count else '',totals[i] if count or totals[i] else '',count])))
    return '\n'.join(out)+'\n'
