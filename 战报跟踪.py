"""读屏战报。回合边界以战报标题为准，窗口标题只用于复核。"""
import re, zlib
from 战况识别 import Reader
from 姿态识别 import ended

MARK = re.compile(r'第\s*([0-9]{1,3})\s*[回田]\s*合')
END = re.compile(r'战斗(?:已)?结束|战斗胜利|战斗失败|本场战斗结束')
def fingerprint(pic):
    w,h=pic.size
    if w/h<1.5:return None
    if (w,h)==(1333,768):
        r,g,b=pic.getpixel((1266,371))
        if not (b>200 and r<50 and g<65):return None
        # 覆盖全部 18 行，排除右缘滚动条和蓝色按钮。
        box=pic.crop((1028,0,1322,360))
    else:
        box=pic.crop((int(w-h*.397),0,w,int(h*.473)))
        r,g,b=box.resize((1,1)).getpixel((0,0))
        if b-r<=28 or b<=75:return None
    return zlib.crc32(box.tobytes())

def page(text,rd,red=False):
    marks=list(MARK.finditer(text))
    boundary=marks[-1] if marks else None
    if boundary:
        if int(boundary[1])!=rd:return '异轮',[]
        text=text[boundary.end():]
    # 红字也可能是回合标题、伤害。不能单靠颜色断言上局已结束。
    if END.search(text[-42:]) or (red and '结束' in text[-22:]):return '旧战报',[]
    lines=Reader.combat_lines(text)
    return ('标题' if boundary else '内容' if lines else '等待'),lines

class JumpGuard:
    def __init__(self):
        self.key=None
        self.count=0
    def allow(self,gen,hw,current,rd,pic,reader):
        if rd<=current+1:
            self.key=None
            return True
        key=gen,hw,current,rd
        self.count=self.count+1 if key==self.key else 1
        self.key=key
        if self.count<3:return False
        # 大跳号需要战报标题佐证，避免 8 → 86。短跳号允许三帧一致后续读。
        if rd<=current+3:return True
        markers=MARK.findall(reader.report_text(pic)) if fingerprint(pic)!=None else []
        return bool(markers and int(markers[-1])==rd)

def content_key(kind,lines):
    # 只给停滞检测使用。保留文字数值和顺序，忽略标点、背景变化。
    return kind,tuple(re.sub(r'[^0-9a-z一-龥ε]','',line.lower()) for line in lines[-8:])

def tail_lines(text,rd,previous):
    """上一轮只补有明确双标题或与上一屏尾部重合的正文。"""
    marks=list(MARK.finditer(text))
    if rd<=1 or not marks or int(marks[-1][1])!=rd:return []
    before=text[:marks[-1].start()]
    if END.search(before):return []
    if len(marks)>1:
        if int(marks[-2][1])!=rd-1:return []
        return Reader.combat_lines(before[marks[-2].end():])
    lines=Reader.combat_lines(before)
    for n in range(min(len(lines),len(previous)),1,-1):
        if previous[-n:]==lines[:n] and len(lines)>n:return lines
    return []

def enqueue(queue,seq,ctx,pic,stamp,sig):
    # 相同战报的心跳不挤掉未读页，保留最早采集时间。
    try:last=queue[-1]
    except IndexError:last=None
    if last and last[1]==ctx and last[4]==sig:
        return seq
    queue.append((seq+1,ctx,pic,stamp,sig))
    return seq+1

def follow(context,submit,alive,log_error,settings):
    from 战报恢复 import Watch,reopen
    from 战况识别 import grab
    import time,threading,collections
    watch=Watch();reader=Reader()
    # OCR耗时期间继续留住滚动页。只保存变化帧，积压时保留最近的页并上报缺页。
    queue=collections.deque(maxlen=12)
    def capture():
        prev=None;tick=0;seq=0
        while alive():
            time.sleep(.12)
            try:
                ctx=context()
                if not ctx:prev=None;continue
                pic=grab(ctx[1]);stamp=time.time();sig=fingerprint(pic)
                if context()!=ctx:continue
                if (ctx,sig)==prev and stamp-tick<.65:continue
                prev=(ctx,sig);tick=stamp
                seq=enqueue(queue,seq,ctx,pic,stamp,sig)
            except Exception:
                log_error();time.sleep(1)
    threading.Thread(target=capture,daemon=True).start()
    bound=last=semantic=state=None;last_seen=0;heartbeat=0;seq=0;history={};sent_full=set()
    while alive():
        if not queue:time.sleep(.035);continue
        try:
            old=seq;seq,ctx,pic,captured,sig=queue.popleft()
            gen,hw,rd=ctx
            current=context()
            if current not in (ctx,(gen,hw,rd+1)):continue
            if bound!=(gen,hw):
                history={};sent_full.clear();bound=(gen,hw);watch=Watch();last=None;old=seq-1;last_seen=rd
            # 丢掉的页可能跨回合，从上次处理到的回合起都算不全。
            if old and seq>old+1:submit(('overflow',gen,rd,seq-old-1,hw,min(last_seen,rd)))
            last_seen=rd
            if sig is None:
                state='未展开';semantic=None;last=None
            elif last!=(ctx,sig):
                text=reader.report_text(pic)
                kind,lines=page(text,rd,ended(pic))
                # 标题和窗口回合不同步时保留旧轮尾页。无标题必须复核窗口回合。
                header=reader.fields(pic,True).get('round')
                if header!=rd and (kind!='标题' or header not in (None,rd+1)):
                    # 未识别窗口回合时，不能将无标题正文入账，也不能跳过停滞计时。
                    kind,lines='异轮',[]
                if context() not in (ctx,(gen,hw,rd+1)):continue
                last=None if kind=='异轮' else (ctx,sig)
                state=kind;semantic=content_key(kind,lines)
                if kind=='标题':
                    tail=tail_lines(text,rd,history.get(rd-1,[]))
                    full=len(list(MARK.finditer(text)))>=2
                    if tail and (history.get(rd-1)!=tail or (full and rd-1 not in sent_full)):
                        if full:sent_full.add(rd-1)
                        submit(('log',gen,rd-1,tail,sig,hw,'双标题补尾' if full else '补尾',captured))
                        history[rd-1]=tail
                if lines and kind in ('标题','内容'):
                    submit(('log',gen,rd,lines,sig,hw,kind,captured))
                    history[rd]=lines
            if context()!=ctx or time.time()-captured>1.5:continue
            now=time.monotonic()
            enabled,last_round=settings()
            reason=watch.update(ctx,semantic,state,last_round,now)
            # OCR耗时超过重复采样周期时，后面可能全是同一页，仍应允许自恢复。
            if reason and enabled and context()==ctx and (not queue or (queue[-1][1]==ctx and queue[-1][4]==sig)):
                try:
                    result=reopen(ctx,context,reader,reason,sig)
                    watch.record(ctx,reason,result)
                    submit(('recovery',gen,rd,result,hw))
                    if result in ('已展开','已重开'):
                        state=None;last=None
                        continue
                except Exception:
                    watch.cool=now+12
                    raise
            if now>=heartbeat:
                submit(('logstatus',gen,rd,state,hw))
                heartbeat=now+.7
        except Exception:
            log_error()
            bound=None
            time.sleep(1)


def close_gap(state,rd,kind,hits,mine,lines):
    # 两个连续标题之间的正文有可能已记过，重读无新增并不等于没有战报。
    if kind!='双标题补尾' or not lines or not any(rd in state.get(k,[]) for k in ('missingRounds','overflowRounds')):return False
    if not (hits or mine):
        # 同回合有其他动作不足以说明本页可读，必须能与原记账动作对上。
        from 自动跟读 import Match,paired_lines,action_key
        from 自动战术 import norm
        teams=(state,state.get('ours') or {})
        readers=(Match(),Match())
        for m,team in zip(readers,teams):
            for j,name in team.get('actors',{}).items():
                key=norm(name)
                if len(key)>=2:m.aliases[key]=int(j) if key not in m.aliases else -1
        parsed=paired_lines(*readers,lines,rd,{})
        if not any({action_key(e) for e in batch} &
                   {action_key(e) for e in team.get('events',[]) if e['r']==rd and e.get('note','').startswith('战况自动')}
                   for team,batch in zip(teams,parsed[:2])):return False
    from 战术账本 import last_gap
    for key in ('missingRounds','overflowRounds'):
        if key in state:state[key]=[n for n in state[key] if n!=rd]
    state['logGap']=last_gap(state)
    state['reportRound']=max(state.get('reportRound',0),rd)
    return True

def backfill(state,enemy,ours,lines,rd,stamp,titled=False):
    # 延迟尾页不允许用本轮新宠物倒推旧主。只用人物名，隔离起身和宠物归属状态。
    import copy
    from 自动跟读 import paired_lines
    def isolate(m):
        t=copy.copy(m)
        t.aliases={n:i for n,i in m.aliases.items() if 0<=i<5}
        t.summons={};t.pending_raise={};t.prev=set() if titled else m.prev.copy()
        t.lastframes=m.lastframes.copy();t.processed=m.processed.copy()
        return t
    a,b=isolate(enemy),isolate(ours)
    hits,mine,_,_=paired_lines(a,b,lines,rd,{})
    for m,t,team,items in ((enemy,a,state,hits),(ours,b,state.get('ours'),mine)):
        if team is None:items.clear();continue
        m.processed.update(t.processed)
        m.lastframes.update(t.lastframes)
        # 同一轮的尾页接着往下比对，已换轮时不能盖掉新一轮的正文。
        if m.page and m.page[0]==rd:m.page=t.page
        for e in items:e.update(ts=round(stamp,2),backfilled=True)
        team['events'].extend(items)
    if hits or mine:state['reportRecovered']=state.get('reportRecovered',0)+len(hits)+len(mine)
    return hits,mine
