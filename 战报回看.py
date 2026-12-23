"""本场姓名确认较晚时，在隔离账本中按原页顺序复读。"""
from 自动跟读 import paired_lines,action_key
from collections import defaultdict,deque
from copy import deepcopy

def people(m):
    return {name:i for name,i in m.aliases.items() if 0<=i<5}

class Catchup:
    def __init__(self):
        self.key=None
        self.pages=[]
        self.previous=None
        self.ignored=set()

    def keep(self,key,teams,rd,stamp,kind,lines):
        if key!=self.key:
            self.__init__()
            self.key=key
        signature=tuple(people(m) for m in teams)
        if all(len(set(names.values()))==5 for names in signature):return
        if not self.pages:
            self.before=deepcopy(teams)
            self.previous=signature
        # 只存战斗文本，不存截图。长时间缺名时先保留开局和首批召唤。
        if len(self.pages)<512:
            self.pages.append((rd,stamp,kind,tuple(lines)))

    def recover(self,key,teams,state,pending):
        if self.key!=key or not self.pages or 'ours' not in state:return 0
        names=tuple(people(m) for m in teams)
        if names==self.previous:return 0
        self.previous=names
        # 双方完整才复读，避免把稍后出现的同名宠或人物划错阵营。
        if not all(len(set(d.values()))==5 for d in names):return 0
        shadow=deepcopy(self.before)
        for m,d in zip(shadow,names):
            m.aliases=d.copy()
            for i,pet in m.summons.copy().items():
                m.bind_summon(dict(i=i,k='出宠',petname=pet))
        gaps={};unresolved=set();processed=set()
        fresh=[[],[]]
        for r,stamp,kind,lines in self.pages:
            if kind=='标题':
                for m in shadow:m.prev.clear()
            usable=[l for l in lines if (r,l) not in self.ignored]
            a,b,other,_=paired_lines(*shadow,usable,r,gaps)
            processed.update((r,l) for l in usable)
            unresolved.update((r,l) for l in other)
            for bucket,events in zip(fresh,(a,b)):
                bucket.extend(dict(e,ts=round(stamp,2),backfilled=True,via='认人回查') for e in events)
        # 晚识别可能揭示双方同名宠。只回退本窗口内、原战报自动派给宠物、复读后无归属的用药。
        still={(q['r'],q['by'],q['drug']) for q in gaps.get('unassignedMeds',[])}
        stamps={(r,round(ts,2)) for r,ts,_,_ in self.pages}
        count=0
        for m,clone,team,new in zip(teams,shadow,(state,state['ours']),fresh):
            events=team['events']
            valid={(e['r'],e.get('by'),e.get('drug')) for e in new if e['k']=='用药'}
            for e in events[:]:
                ident=e['r'],e.get('by'),e.get('drug')
                if (e['k']=='用药' and e.get('by') and e.get('note')=='战况自动·宠'
                    and (e['r'],e.get('ts')) in stamps and ident in still-valid):
                    events.remove(e)
                    state.setdefault('reassignedMeds',[]).append(dict(e,team='敌' if team is state else '我'))
            known=defaultdict(deque)
            for old in events:known[old['r'],action_key(old)].append(old)
            order={}
            manual={(e['r'],e['i'],e['k'],str(e.get('v',''))) for e in events if not e.get('note') and not e.get('ts')}
            for line_number,e in enumerate(new):
                r,i,k=e['r'],e['i'],e['k']
                ident=r,action_key(e)
                if known[ident]:
                    order[id(known[ident].popleft())]=line_number
                    continue
                if (r,i,k,str(e.get('v',''))) in manual:continue
                if k in ('伤害','回血','复活'):
                    token=(r,i,'回血' if k=='复活' else k,str(e.get('v')))
                    if m.lastframes.get(token,0):
                        m.lastframes[token]-=1
                        if k!='复活':continue
                        e=dict(e,v='')
                # 已有操作保留。补回的动作必须排在随后发生的倒地、复活和换宠之前。
                pos=next((n for n,z in enumerate(events) if z['r']>r or
                         (z['r']==r and z.get('ts') and z['ts']>e['ts'])),len(events))
                order[id(e)]=line_number
                events.insert(pos,e)
                count+=1
                if e.get('role') and team is state and state['schools'][i]=='五庄':
                    state['names'][i]=e['role']
            # 同一次读屏的姓名补记与先前已读动作共享时间戳，按原文顺序排列。
            slots=defaultdict(list)
            for pos,e in enumerate(events):
                if id(e) in order and e.get('ts'):slots[e['r'],e['ts']].append(pos)
            for positions in slots.values():
                if len(positions)>1:
                    batch=sorted((events[p] for p in positions),key=lambda e:order[id(e)])
                    for p,e in zip(positions,batch):events[p]=e
            m.processed.update(clone.processed)
            for e in events:
                if e['k'] in ('召回','出宠','孩子'):m.bind_summon(e)
            from 战术账本 import ledger
            m.pending_raise={i:p['pendingRaise'] for i,p in enumerate(ledger(dict(team,rd=state['rd']))[0]) if p['pendingRaise']}
        resolved=processed-unresolved
        pending[:]=[x for x in pending if x not in resolved]
        state['unassignedMeds']=[q for q in state.get('unassignedMeds',[]) if
            (q['r'],q['line']) not in resolved or (q['r'],q['by'],q['drug']) in still]
        seen={(q['r'],q['by'],q['drug']) for q in state['unassignedMeds']}
        for q in gaps.get('unassignedMeds',[]):
            if (q['r'],q['by'],q['drug']) not in seen:
                state['unassignedMeds'].append(q)
                if (q['r'],q['line']) not in pending:pending.insert(0,(q['r'],q['line']))
        del pending[50:]
        state['nameRecovered']=state.get('nameRecovered',0)+count
        self.pages.clear()
        return count
