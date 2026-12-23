# -*- coding:utf-8 -*-
from 战术账本 import *
from 面板估算 import infer,panel_estimate
from 分位指挥 import assignments,current_rage
from 血怒校验 import samples,allied_max
from 姿态识别 import PoseGuard
from 战报跟踪 import follow,JumpGuard
from 战报回看 import Catchup
from 运行保障 import Journal, Supervisor, can_announce, fresh_voice
from 复盘中心 import replay
catchup=Catchup()
from 我方读数 import team_bars,shift_read,allied_layout,LayoutVotes,portrait_rage
from 自动战术 import plan,seed,stacks
from 自动跟读 import Match,tabulate,action_key,paired_lines
from 战况识别 import games,grab,Reader,online
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog
from pathlib import Path
import os,sys,ctypes,time,threading,queue,traceback,win32event,win32api,win32gui
BASE=Path(__file__).resolve().parent
os.chdir(BASE)
LOG=BASE/'对局';LOG.mkdir(exist_ok=True)
FILE=LOG/'当前.json'
lock=win32event.CreateMutex(None,False,'Local\\HTZ.CommandBoard.v2')
if win32api.GetLastError()==183:
    win=win32gui.FindWindow(None,'幻唐志 · 指挥席')
    if win:win32gui.ShowWindow(win,9)
    sys.exit()
def error(*args):
    try:
        with (LOG/'运行.log').open('a',encoding='utf8') as f:traceback.print_exception(*(args or sys.exc_info()),file=f)
    except OSError:pass
sys.excepthook=error
ctypes.windll.user32.SetProcessDPIAware()
root=tk.Tk();root.title('幻唐志 · 指挥席');root.attributes('-topmost',True);root.resizable(True,False)
root.report_callback_exception=error
from 临场视图 import BG as C,CARD as D,TEXT as F,DIM as M,MINT as G,GOLD as Y,SELECTED as H,Strip,cues,team_text
root.configure(bg=C)
# 高缩放的小屏幕保留顶部口令和底部操作区。
if root.winfo_screenheight()<1050:
    root.tk.call('tk','scaling',min(float(root.tk.call('tk','scaling')),1.35))
def frame(parent,bg=C,**kw):
    return tk.Frame(parent,bg=bg,**kw)
def label(parent,text='',fg=F,bg=C,size=10,bold=False,**opts):
    return tk.Label(parent,text=text,font=('Microsoft YaHei UI',size,'bold' if bold else 'normal'),bg=bg,fg=fg,padx=3,pady=2,**opts)
def button(parent,title,cmd,accent=False):
    x=tk.Button(parent,text=title,command=cmd,bg=G if accent else D,fg=C if accent else F,activebackground='#91dfcf',activeforeground=C,font=('Microsoft YaHei UI',9),relief='flat',bd=0,padx=8,pady=4,cursor='hand2')
    x.bind('<Enter>',lambda e:x.config(relief='ridge'))
    x.bind('<Leave>',lambda e:x.config(relief='flat'))
    return x
def bar(parent):
    w=frame(parent);w.pack(fill='x',padx=9,pady=2);return w
def left(widget):widget.pack(side='left',padx=2);return widget
def pop(title):
    w=tk.Toplevel(root);w.title(title);w.configure(bg=C);w.attributes('-topmost',True);w.transient(root)
    w.geometry('+%d+%d'%(max(0,root.winfo_x()-15),min(root.winfo_y()+45,max(0,root.winfo_screenheight()-680))))
    return w
def entry(w,name,val='',choices=None):
    l=bar(w);left(label(l,name,M,width=15,anchor='w'))
    z=ttk.Combobox(l,values=choices,width=21,font=('Microsoft YaHei UI',10)) if choices else tk.Entry(l,width=24,font=('Microsoft YaHei UI',10))
    z.insert(0,str(val));left(z);return z
journal=Journal(FILE)
s=journal.load(initial)
last_frame=0
stale=False
selected=0;history=[];listwin=None;pending=[];seen={};last_rd=0;bound=None;previous=None;active=False;frozen=False
voice=False;following=True;running=True;vqueue=queue.Queue();results=queue.Queue();chosen=0;session=0
def speaker():
    import pythoncom,win32com.client
    pythoncom.CoInitialize()
    try:
        sp=win32com.client.Dispatch('SAPI.SpVoice')
        for v in sp.GetVoices():
            if 'Huihui' in v.GetDescription():sp.Voice=v;break
        sp.Rate=2;sp.Volume=72
        while running:
            item=vqueue.get()
            if not item:break
            if voice and fresh_voice(item,session,s['rd'],time.monotonic()):
                text=item[3]
                sp.Speak(text,1)
                while running and voice and not sp.WaitUntilDone(60):pass
                if not voice or not running:sp.Speak('',3);continue
                with (LOG/'播报.log').open('a',encoding='utf8') as log:
                    log.write(time.strftime('%m-%d %H:%M:%S ')+text+'\n')
    except: error();results.put(('fault',session,'语音引擎重试中'))
    finally:pythoncom.CoUninitialize()
def speak(t):
    if voice:vqueue.put((session,s['rd'],time.monotonic(),t))
reader_state=Match();friendly=Match();voice_turn=None;used_anchor=[];round_gap=False
from 自动战术 import norm
def resume_match(match,state):
    from collections import Counter
    for nick_i,nick in state.get('actors',{}).items():match.aliases[norm(nick)]=int(nick_i)
    if state.get('events'):
        match.pending_raise={i:p['pendingRaise'] for i,p in enumerate(ledger(state)[0]) if p['pendingRaise']}
    count=Counter()
    for e in state.get('events',[]):
        match.bind_summon(e)
        if not e.get('note','').startswith(('战况','画面复核')):continue
        key=action_key(e)
        count[e['r'],key]+=1
        match.processed.add((e['r'],key,count[e['r'],key]))
        if e['r']==state.get('rd'):match.prev.add((key,count[e['r'],key]))
        if e['k'] in ('伤害','回血'):match.haslog=True
resume_match(reader_state,s)
resume_match(friendly,s.get('ours',{}))
def yy_window():
    try:room=(BASE/'YY.local.txt').read_text('utf-8-sig').strip()
    except OSError:return False
    return bool(room and win32gui.FindWindow(None,room))
def yy_ready():
    return yy_window() and voice_process()
def voice_process():
    import psutil
    for pr in psutil.process_iter(['name']):
        if (pr.info.get('name') or '').lower()=='commandvoice.exe':
            try:
                if Path(pr.exe()).resolve()==(BASE/'CommandVoice.exe').resolve():return True
            except (psutil.Error,PermissionError):pass
    return False
def orders():
    global voice_turn,cached_team
    r=s['rd']
    if not active or stale or 'schools' not in s or not following or voice_turn==(session,r):return
    if voice and not can_announce(s,time.monotonic()-last_frame,following,active):return
    voice_turn=session,r
    if s.get('spoken')==r:return
    s['spoken']=r;s.pop('rescue',None)
    rows,forms=ledger(s)
    cached_team=None
    if 'ours' in s:draw_allies()
    text='第%d回合。'%r+(cached_team[1]['goal'] if cached_team else plan(s,rows,forms))
    s['order']=text
    s.setdefault('calls',{})[str(r)]=text
    if voice and can_announce(s,time.monotonic()-last_frame,following,active):
        if 'ours' in s and pin is not None:
            draw_allies()
            if pin is not None and cached_team:
                job=cached_team[1]['actions'][pin]
                text=f'第{r}回合。我方{pin+1}号，'+job['act']+'。宠物，'+job['pet']+'。'
        text=re.sub(r'[^一-龥0-9，。]','',re.sub(r'(\d+)%',r'百分之\1',text).replace(' · ','，').replace('／','，'))
        if yy_ready() and re.fullmatch(r'第[0-9]{1,3}回合。[一-龥0-9，。]{2,110}',text):
            tmp=LOG/'YY口令.tmp';tmp.write_text(text,encoding='utf8');os.replace(tmp,LOG/'YY口令.txt')
        else:speak(text)
    paint()
def store():
    journal.submit(s)

def handoff():
    rows,forms=ledger(s)
    if 'schools' in s:
        try:
            file=LOG/('净扣-'+s['created'].replace(':','')+'.tsv')
            tmp=file.with_suffix('.tmp');tmp.write_text(tabulate(s,rows),encoding='utf-8-sig');os.replace(tmp,file)
        except PermissionError:pass
    out=['# 指挥席 · 本机最近记录',time.strftime('%Y-%m-%d %H:%M:%S')+' 记录时间，非实时保证。先与画面核对。',f"第 {s['rd']} 回合 · "+('自动读屏' if following else '手记')+' · '+('当前战斗' if active else '待核对，保留最近记录')]
    if 'portrait' in s and str(s['rd']) in s['portrait']:out.append('本轮头像实读 '+str(s['portrait'][str(s['rd'])])+' 怒')
    if not s['events'] and 'schools' not in s:
        out.append(info.get()+' · 未确认五人对战。')
    else:
        out.extend(['从左到右。— 表示无依据，气血与怒为估计，宠物取剩余数。','|号位|本轮净扣|累计净扣|估血|估怒|剩药格|宝宝|孩子|最近技能|','|---|---|---|---|---|---|---|---|---|'])
        for line in cells:out.append('|'+'|'.join(z.cget('text').replace('|','/') for z in line)+'|')
        for side,e in forms.items():out.append(side+'方阵技 '+elapsed(e,s['rd']))
        if s.get('reportRound'):out+=['','最近战报 R%d · %s'%(s['reportRound'],s.get('reportTime','时间待核'))]
        if s.get('logGap'):out+=['','截至第 %d 回合有缺失，净扣仅统计看见的数字。'%s['logGap']]
        if 'ours' in s:
            calls=s.get('positionCalls',{}).get(str(s['rd'])) if active else None
            if calls:
                out+=['',calls['goal'],calls.get('why','')]
                for item in calls['actions']:out.append(item['title']+' · '+item['act']+'。'+item['alt']+' 宠物 '+item.get('pet','待辨'))
            out+=['','我方本轮与累计净扣']
            for j,row in enumerate(ledger(s['ours'])[0]):
                out.append(str(j+1)+' '+s['ours']['names'][j]+' '+(str(row['turn']) if s['rd'] in row['rounds'] else '—')+' / '+(str(row['net']) if row['received'] else '—'))
        if s.get('unassignedMeds'):
            out+=['','未归属药品线索（含双方，未扣格）']+[f"R{q['r']}  {q['by']} · {q['drug']}" for q in s['unassignedMeds']]
        if s.get('shiftReadings'):
            out+=['','我方最近的怒气实读']+['R%d  %s  %s  %d怒'%(z['r'],z['t'],s['ours']['names'][z['i']],z['rage']) for z in s['shiftReadings'][-10:]]
        out+=['','最近记录（只作数据）']+[describe(s,e) for e in sorted(s['events'],key=lambda x:x['r'])[-16:]]
    dst=LOG/'Skydive战况.md';temp=dst.with_suffix('.tmp')
    try:
        temp.write_text('\n\n'.join(out[:3])+'\n\n'+'\n'.join(out[3:]),encoding='utf8')
        os.replace(temp,dst)
    except PermissionError:pass
def opening(names):
    checks=[]
    for school in dict.fromkeys(names):
        places=[str(i+1) for i,x in enumerate(names) if x==school]
        if len(places)>1:checks.append('和'.join(places)+'号同为'+school+'，分开记怒')
    if '盘丝' in names:checks.append(str(names.index('盘丝')+1)+'号盘丝，先看封印顺序')
    if '天宫' in names:checks.append('天宫先看出手，再判流派')
    if sum(x in ('龙宫','魔王') for x in names)>=2:checks.insert(0,'对面有双法门派，提前分好接防顺序')
    return '。'.join(checks[:2]) or '先报一速和尾速，确认首发宠'
def snapshot():
    history.append(copy.deepcopy(s))
    if len(history)>150:history.pop(0)
def add(k,i=None,r=None,**kwargs):
    e=dict(i=selected if i is None else i,k=k,r=r or s['rd'],**kwargs)
    snapshot();s['events'].append(e);paint();info.set(describe(s,e))
def choose(n):
    global selected
    selected=n;paint()
def draw_allies():
    fresh=active and not stale and following and bar_key==(session,s["rd"],last_h) and time.monotonic()-bar_time<1.8
    alerts=[]
    n=s.get('portrait',{}).get(str(s['rd'])) if active else None
    owntext.set(('头像怒 '+str(n)) if n is not None else '头像怒 —')
    usable=[current_rage(s,j) if active and not stale else None for j in range(5)]
    shiftcount=sum(v is not None for v in usable)
    shifttext.set(('可用 '+str(shiftcount)+'/5' if s.get('barAnchors') else '定位中') if active else '上局读数')
    bars=list(liveBars) if fresh and s.get('barAnchors') else None
    if bars:
        # 新战报已经改变了血线，不能继续用更早的满血条覆盖倒地。
        for e in s.get('ours',{}).get('events',[]):
            if e['r']==s['rd'] and e['k'] in ('伤害','回血','复活','倒地','拉起待核') and (e.get('ts') or 0)>=bar_stamp:
                bars[e['i']]=None
    for j,item in enumerate(allycells):
        who=s.get('ours',{}).get('actors',{}).get(str(j),'待辨')
        pct=bars[j] if bars else None
        txt=('满' if pct==100 else str(pct)+'%') if pct is not None else '—'
        item.config(text=who[:5]+' '+txt,fg=M if pct==None else '#ff948c' if pct<=35 else Y if pct<60 else G)
        if pct!=None and pct<=35:alerts.append(who[:5])
        values=[(int(k),x[str(j)]) for k,x in s.get('shift',{}).items() if str(j) in x and int(k)<=s['rd']]
        if values:
            rd,v=max(values)
            if usable[j] is None:ragecells[j].config(text=f'旧 R{rd} · {v}',fg=M)
            else:ragecells[j].config(text=f'R{rd}   {v} 怒',fg=Y)
        else:ragecells[j].config(text='—',fg=M)
    draw_team(bars)
def paint():
    global cached_team
    cached_team=None
    if s.get('shiftReadings') and 'ours' in s:
        s['rageSamples']=samples(s)
    rows,forms=ledger(s)
    title.set('第 %d 回合'%s['rd'] if active or not following else ('上局 R%d'%s['rd'] if 'schools' in s else '等待进场'))
    if active and 'schools' in s and following:
        s['order']='第%d回合。'%s['rd']+plan(s,rows,forms)
    if 'ours' in s:
        s['ours']['rd']=s['rd']
        allies,af=ledger(s['ours'])
        if af.get('敌'):forms['我']=af['敌']
    else:allies=[]
    for i,p in enumerate(rows):
        m=p['last']
        blood,anger=panel_estimate(s,i,p) if s.get("autoEst") else ("","")
        def count(key,j):
            if key=='med' and p[key]!=None:return ('≤' if s.get('autoEst') else '')+fmt(p[key])+'/10'
            if key in ('pet','kid') and p[key]!=None:
                return fmt(p[key])+('/7' if key=='pet' else '/1')
            return fmt(p[key]) if p[key]!=None else ('见'+str(p['used'][j])+'次' if p['used'][j] else '—')
        actor=s.get('actors',{}).get(str(i),'')
        identity=(s['names'][i] if 'schools' in s or s['names'][i]!=initial()['names'][i] else '待识别')
        if identity=='待辨':identity='辨认中' if not actor else ''
        if actor:identity+=(' · ' if identity else '')+actor[:8]
        vals=[str(i+1)+'  '+identity,str(p['turn']) if s['rd'] in p['rounds'] else '—',str(p['net']) if p['received'] else '—',(blood if s.get('autoEst') else fmt(p['hp'])),(anger if s.get('autoEst') else fmt(p['rage'])),count('med',0),count('pet',1),count('kid',2),('R%d '%m['r']+m['label'][:7]) if m else '—']
        for j,item in enumerate(cells[i]):
            item.config(text=vals[j],bg=H if i==selected else (D if i%2 else C),fg=[F,('#ff948c' if p['turn']>0 else G if p['turn']<0 else M),('#ffb39b' if p['net']>0 else G if p['net']<0 else M),G,Y,F,F,F,M][j])
    for side in ('敌','我'):
        f=forms.get(side);titleForm=s.get('formations',{}).get(side,'')
        formtxt[side].set(side+'方 '+titleForm+'  阵技 '+(elapsed(f,s['rd']) if f else '未记录'))
    last=[e for e in s['events'] if e['k'] in ('特技','阵技') and e['r']<=s['rd']]
    recent.set((describe(s,last[-1])[:51] if last else '进场自动识别门派、角色与剩余资源。无需录入。'))
    if 'schools' in s:
        recent.set(s.get('order','正在复核双方首发和站位'))
    if not active and following:
        recent.set('等待下一场  ·  新对局将自动切换' if 'schools' in s else '角色已就绪，进场后自动识别双方阵容' if server.get() not in ('未连接','连接中') else '正在寻找已登录的幻唐志窗口')
    if 'schools' in s:
        stats.set('门派 %d/5    角色 %d/5    每人 7 宠 + 1 孩'%(sum(x!='待辨' for x in s['schools']),len(s.get('actors',{}))))
    else:stats.set('150 级  ·  5v5')
    draw_allies()
    if (active or not following) and (s.get('schools') or s['events'] or not following):
        standby.pack_forget()
        if not tablewrap.winfo_manager():tablewrap.pack(fill='x',before=controls)
    else:
        tablewrap.pack_forget()
        if not standby.winfo_manager():standby.pack(fill='x',before=controls,pady=5)
    if 'schools' in s:
        for j,p in enumerate(rows):
            if p['pendingRaise']:cells[j][3].config(text='待起 · 未核',fg=Y);cells[j][4].config(text='待核')
            elif p.get('down'):cells[j][3].config(text='倒地 · 0',fg='#ff978d');cells[j][4].config(text='0')
            elif p['revive']:cells[j][0].config(fg=G)
            if not p['down'] and not p['pendingRaise'] and s.get('autoEst'):
                val=cells[j][4].cget('text')
                if val in ('0~150*','0~150'):cells[j][4].config(text='未知*',fg=M)
            if p['rage'] and p['rage'][0]>=90:cells[j][4].config(fg=Y)
            if p['pet'] and p['pet'][1]<=2:cells[j][6].config(fg=Y)
    p=rows[selected]
    detail.set('本场已见  伤害 %s   实回 %s   余宠读数 %s   %s'%(p['damage'] if p['received'] else '—',p['healing'] if p['received'] else '—',('R'+str(p['paw'])) if p['paw'] else '—',stacks(p) or ''))

    meds=[e for e in s['events'] if e['i']==selected and e['k']=='用药']
    if meds:
        d=meds[-1];detail.set('上次用药  R%d  %s · %s    累计 %d 次    '%(d['r'],d.get('by') or '本人',d.get('drug','普通药'),len(meds))+(stacks(p) or '')+'   实回 '+str(p['healing']))
    if p['revive']:
        rise='回 '+fmt(p['riseHp']) if p['riseHp'] else '回量不明'
        detail.set(f"R{p['revive']} {p['riseBy']} {rise}    起后净扣 {p['lifeNet']}    整场净扣 {p['net']}")
    known=[e for e in s['events'] if e['i']==selected and e['k']=='校准' and e.get('note','').startswith('对手反馈')]
    if known and not p["revive"]:
        ref=known[-1];detail.set(f"R{ref['r']} 对手反馈 {ref['values']['rage']} 怒 · 随后按实战续算    伤害 {p['damage']}   实回 {p['healing']}")
    if p['down']:
        rfall=max(e['r'] for e in s['events'] if e['r']<=s['rd'] and e['i']==selected and (e['k']=='倒地' or (e['k']=='校准' and span(e['values'].get('hp'))==(0,0))))
        detail.set(f"R{rfall} 倒地 · 气血 0 · 怒气 0    等待起身证据    整场净扣 {p['net']}")
    if p['pendingRaise']:
        detail.set(f"R{p['pendingRaise']} 见复活药 · 等待实回或本人行动")
    elif s.get('autoEst') and not p['down']:
        q=infer(s,selected)
        detail.set(detail.get()+'   '+q['source']+' · '+q['basis']+' · '+q['gear'])
        if q['extra']:detail.set(detail.get()+f" · 本轮受击约 +{q['extra']}")
        if q.get('trial'):
            detail.set(detail.get()+' · 若琉璃耗24，估怒 '+fmt(q['trial'])+'（试算）')
        if q.get('linked'):detail.set(detail.get()+f" · {q['linked']}击交叉核血")
    fitnote.set('血怒对照 '+str(len(s['rageSamples'])) if s.get('rageSamples') else '血怒研读')
    mednote.set('药待核 '+str(len(s.get('unassignedMeds',[]))))
    note.set(f"{selected+1} {s['names'][selected]}");counter.set('未归属 '+str(len(pending)));store();handoff()
def undo():
    global s,previous
    if history:
        rd=s['rd'];s=history.pop();s['rd']=rd;previous=None;paint();info.set('已撤销上一笔')
def reset(auto=False):
    global s,history,last_rd,previous,session,frozen,reader_state,voice_turn,used_anchor,friendly
    if not auto and not messagebox.askyesno('新开一局','存档当前记录，开始新对局？',parent=root):return
    if s['events'] or s['names']!=initial()['names']:
        (LOG/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f.json')).write_text(json.dumps(s,ensure_ascii=False,indent=1),encoding='utf8')
    reader_state=Match();friendly=Match();voice_turn=None;used_anchor=[]
    previous_report=s.get('reportSig')
    history.clear();s=initial()
    if previous_report is not None:s['reportSig']=previous_report
    last_rd=0;previous=None;session+=1;frozen=False;pending.clear();seen.clear();paint();info.set('上一局已存档')
def alter(n):
    global following,active
    following=False;active=False;followtext.set('手记回合');s['rd']=max(1,min(999,s['rd']+n));paint()
def setmode():
    global following,last_rd,active,previous,last_frame
    following=not following;last_rd=0;previous=None;active=False;last_frame=0
    followtext.set('自动读屏' if following else '手记回合')
    paint()
def tts():
    global voice
    voice=not voice
    if not voice:
        while not vqueue.empty():
            try:vqueue.get_nowait()
            except queue.Empty:break
        (LOG/'YY口令.txt').unlink(missing_ok=True)
        import psutil
        for proc in psutil.process_iter(['name']):
            try:
                if (proc.info['name'] or '').lower()=='commandvoice.exe' and Path(proc.exe()).resolve()==(BASE/'CommandVoice.exe').resolve():proc.terminate()
            except (psutil.Error,OSError):pass
    if voice and yy_window() and not voice_process() and (BASE/'CommandVoice.exe').exists():
        import subprocess
        subprocess.Popen([str(BASE/'CommandVoice.exe')],cwd=BASE,creationflags=subprocess.CREATE_NO_WINDOW)
    voicetxt.set('播报 开' if voice else '播报 关')
    voicebutton.config(bg=G if voice else D,fg=C if voice else Y)
    linktext.set(('YY · 口令已开' if yy_ready() else '仅本机') if voice else '已静音')

def calibrate():
    token=session;i=selected;w=pop(f'{i+1} 号位 · 设置当前剩余量')
    label(w,'只填已知项，支持 6500-8000。填 ? 清空，留空不修改。',G,size=9).pack(pady=6)
    name=entry(w,'角色或门派',s['names'][i]);ed={}
    row=ledger(s)[0][i]
    for k,t in [('cap','血量上限'),('hp','当前气血'),('rage','当前愤怒'),('med','余药格'),('pet','剩余宠物'),('kid','余孩子')]:
        ed[k]=entry(w,t+' '+fmt(row[k]))
    rate=entry(w,'每掉满血估增怒',s['rate'])
    label(w,'增怒系数全队共用。未实测请留空，受伤后仅放宽上界。',M,size=9).pack()
    label(w,'每人 7 只宝宝，另有 1 个孩子，分开记账。',M,size=9).pack()
    def ok():
        if session!=token:w.destroy();return
        try:
            vals={k:a.get().strip() for k,a in ed.items() if a.get().strip()}
            for k,v in vals.items():
                pair=span(v)
                if pair and pair[1]>{'rage':150,'pet':7,'kid':1,'med':10,'hp':99999,'cap':99999}.get(k,99):raise ValueError('数值超出范围')
            if span(rate.get()) and span(rate.get())[1]>500:raise ValueError('系数过大')
            cap=span(vals.get('cap','')) if 'cap' in vals else row['cap'];hp=span(vals['hp']) if 'hp' in vals else row['hp']
            if cap and hp and hp[1]>cap[1]:raise ValueError('气血超过上限')
            snapshot();s['names'][i]=name.get().strip()[:6] or str(i+1)+'号';s['rate']=rate.get().strip();s['same']=False
            if vals:s['events'].append(dict(k='校准',values=vals,i=i,r=s['rd']))
            paint();w.destroy()
        except ValueError as e:messagebox.showerror('核对',str(e),parent=w)
    left(button(bar(w),'保存到本局',ok,True))
def submit(k):
    if k in ('用药','出宠','孩子','倒地','可能免药'):
        add(k);return
    val=value.get().strip()
    if not val:
        val=simpledialog.askstring(k,'填入数量或区间，例如 1200 或 600-800',parent=root)
    if not val:return
    try:
        if not span(val):return
        add(k,v=val);value.delete(0,'end')
    except ValueError as ex:info.set(str(ex))
def record(form=False,guess='',rd=None,done=None,valid=None):
    token=session
    i=selected;w=pop('记录阵技' if form else '特技 / 技能 / 状态')
    turn=entry(w,'生效回合',rd or s['rd']);side=entry(w,'使用方','敌',['敌','我'])
    names=['鸟翔阵','虎翼阵','龙飞阵','蛇蟠阵','天覆阵','风扬阵','云垂阵','地载阵','雷绝阵'] if form else ['天地护法','绵里藏针','群体清心','涅槃重生','法术反制','五雷连诛','莲心琉璃','星爆','破阵旗']
    skill=entry(w,'阵技' if form else '名称',guess or names[0],names)
    if not form:
        who=entry(w,'敌方施法位',str(i+1),[str(n) for n in range(1,6)])
        ours=entry(w,'我方施法者','我方');cost=entry(w,'实际耗怒或区间');target=entry(w,'受影响的敌方位','',['']+list('12345'));minus=entry(w,'该目标被减怒')
    dur=entry(w,'持续几轮含本轮');cd=entry(w,'再用间隔回合数');memo=entry(w,'备注 / 目标')
    label(w,'不确定就留空。例：第 3 轮开、间隔 5，提示第 8 轮。',M,size=9).pack()
    def save():
        if token!=session or (valid and not valid()):w.destroy();return
        try:
            r=int(turn.get());d=int(dur.get() or 0);c=int(cd.get() or 0);l=skill.get().strip();sd=side.get()
            if not (0<r<=s['rd'] and 0<=d<200 and 0<=c<200 and l and sd in ('我','敌')):raise ValueError('请核对回合、名称和使用方')
            opts=dict(r=r,side=sd,label=l[:16],dur=d,cd=c,note=memo.get()[:48])
            if form:add('阵技',**opts)
            else:
                n=int(who.get())-1;t=int(target.get() or 0)-1
                for v in (minus.get(),cost.get()):
                    if span(v) and span(v)[1]>150:raise ValueError('请核对耗怒')
                if not (0<=n<5 and -1<=t<5) or (minus.get() and t<0):raise ValueError('请选择施法位和减怒目标')
                add('特技',i=n,ours=ours.get().strip() or '我方',v=cost.get(),target=t,reduce=minus.get(),**opts)
            if done:done()
            w.destroy()
        except ValueError as e:messagebox.showerror('核对',str(e),parent=w)
    left(button(bar(w),'记入时间线',save,True))
def compare_hits():
    w=pop('本场血怒对照 · 卦象与腰带')
    t=tk.Text(w,bg=C,fg=F,width=72,height=17,wrap='word',font=('Microsoft YaHei UI',10));t.pack(padx=12,pady=8)
    if 'schools' in s:
        t.insert('end','敌方逐人估怒   ·   同场两轮明确耗怒一致才采用减耗档\n')
        for i in range(5):
            q=infer(s,i)
            last='   '.join(k+' +'+fmt(v) for k,v in q['options'].items())
            who=s.get('actors',{}).get(str(i),'')
            z=q['spend'];evidence=[]
            if z:evidence.append(f"R{z['r']} {z['label']} "+('实耗' if z['actual'] else '估耗')+fmt(z['value']))
            if q.get('trial'):evidence.append('琉璃若耗24，试算怒 '+fmt(q['trial']))
            if q.get('audit'):
                a=q['audit'];evidence.append(f"R{a['r']} 校准前 {fmt(a['before'])} · 琉璃若耗24得{fmt(a['trial'])} · 实报{fmt(a['observed'])}")
            if q['linked']:evidence.append(f"{q['linked']}击推满血 {fmt(q['cap'])}")
            if evidence:t.insert('end',f"{i+1} {who}  "+'  ·  '.join(evidence)+'\n')
            t.insert('end',f"{i+1} {s['names'][i]}  {q['gear']}  {q['basis']}   {last or '本轮无可分档单击'}\n")
        t.insert('end','以上为本轮末次可分档受击的候选增量，不能相加。愤怒腰带按八折，减耗卦象按八五折，不叠加。坎坎与震怒分开试算，不能据此确定装备。\n\n')
    pairs=s.get('rageSamples',[])
    t.insert('end','已对齐 %d 次单段受击  ·  头像怒气未绑定，不自动当作某位队友\n\n'%len(pairs))
    if not pairs:
        t.insert('end','历史复盘参考（不计入本场）\n首场 R20　五庄受击 1240，29 → 39　·　普陀受击 1297，44 → 56。\n次场 R22　头像 86 → 97 未绑定角色，仅作线索。\n')
    for e in pairs:
        t.insert('end',f"R{e['r']}"+("→R"+str(e['endRound']) if e.get('endRound',e['r'])!=e['r'] else "")+f"  我方{e['i']+1}号 {e['role']}   伤害 {e['damage']}  掉血约 {e['drop']}%   怒 {e['start']} → {e['end']}  (+{e['delta']})\n")
    for i in range(5):
        cap=allied_max(pairs,i)
        if cap:t.insert('end',f"\n我方{i+1}号   多轮血条反推满血约 {fmt(cap)}，仅供本场参考。")
    t.insert('end','\n\n只用同一人、同轮或相邻轮、前后血条与怒气都稳定的单次战报伤害。\n多段、触顶、回血、酒、额外加减怒和复活混在一起时跳过。\n跨两轮且同门派相近比例至少三次才调整后续受击参考。')
    t.config(state='disabled')
    z=bar(w)
    left(button(z,'战队档案',lambda:os.startfile(LOG/'实战研究'/'战队档案.html'),True))
    left(button(z,'有树研读',lambda:os.startfile(LOG/'实战研究'/'有树研读.html'),True))
    left(button(z,'实战笔记',lambda:os.startfile(LOG/'实战研究'/'实战笔记.html'),True))
    left(button(z,'解说目录',lambda:os.startfile(LOG/'实战研究'/'赛事目录.csv')))
def blood_history():
    w=pop('血怒明细 · 按战报顺序结算')
    slot=tk.IntVar(w,selected)
    current=tk.BooleanVar(w,False)
    auto=tk.BooleanVar(w,True)
    header=bar(w);buttons=[]
    subtitle=label(w,'',G,size=10,bold=True,anchor='w')
    subtitle.pack(fill='x',padx=12,pady=3)
    status=label(w,'',M,size=9,anchor='w',justify='left',wraplength=740)
    status.pack(fill='x',padx=12)
    wrap=bar(w)
    style=ttk.Style(w)
    style.configure('Blood.Treeview',background=C,fieldbackground=C,foreground=F,
                    font=('Microsoft YaHei UI',9),rowheight=29,borderwidth=0)
    style.map('Blood.Treeview',background=[('selected',H)],foreground=[('selected',F)])
    grid=ttk.Treeview(wrap,columns=('round','action','hp','rage','why'),show='headings',
                      height=12,style='Blood.Treeview',selectmode='browse')
    for key,title,width in zip(grid['columns'],('回合','动作与数值','结算后气血','结算后怒气','依据'),(60,188,142,122,225)):
        grid.heading(key,text=title,anchor='w');grid.column(key,width=width,anchor='w')
    scroll=ttk.Scrollbar(wrap,command=grid.yview);scroll.pack(side='right',fill='y')
    grid.config(yscrollcommand=scroll.set);grid.pack(fill='both',expand=True)
    for tag,color in [('bad','#ff938c'),('up',G),('warn',Y),('normal',F)]:
        grid.tag_configure(tag,foreground=color,background=D if tag=='up' else C)
    cache=None
    def refresh(force=False):
        nonlocal cache
        i=slot.get()
        key=(session,s['rd'],s.get('partial'),s.get('logGap'),stale,tuple(s['names']),
             tuple(s.get('actors',{}).items()),len(s.get('rageSamples',[])),repr(s['events']))
        if not force and key==cache:return
        cache=key
        trail=[];q=infer(s,i,trace=trail);p=ledger(s)[0][i]
        hp,rage=panel_estimate(s,i,p)
        for j,b in enumerate(buttons):
            b.config(text=f'{j+1} '+s['names'][j][:4],bg=G if j==i else D,fg=C if j==i else F)
        loss,heal=p['rounds'].get(s['rd'],(0,0))
        nick=s.get('actors',{}).get(str(i),'')
        subtitle.config(text=f"R{s['rd']}  敌{i+1} {nick}    气血 {hp}    怒 {rage}    本轮伤 {loss}  回 {heal}  净扣 {loss-heal:+d}")
        warnings=[]
        if stale:warnings.append('画面过期')
        if s.get('logGap'):warnings.append(f"截至 R{s['logGap']} 有漏报")
        if s.get('partial'):warnings.append('战报不完整')
        if p['pendingRaise']:warnings.append('待核起身')
        if q['conflict']:warnings.append('血线冲突')
        if q['weak_hp'] or q['weak_rage']:warnings.append('带 * 的数字需核实')
        status.config(text='  ·  '.join(warnings+[q['source'],q['basis'],q['gear']]),fg=Y if warnings else M)
        grid.delete(*grid.get_children())
        for row in trail:
            e=row['event'];k=e['k']
            if current.get() and e['r']!=s['rd']:continue
            name=e.get('label') or e.get('drug') or ''
            value=e.get('v') or ''
            if row['reason']=='受到减怒':value=e.get('reduce','')
            tag='bad' if row['conflict'] or k in ('倒地','伤害') else 'up' if k in ('复活','回血') else 'warn' if k in ('拉起待核','特技') else 'normal'
            grid.insert('',0,values=(f"R{e['r']}",f'{k} {name} {value}',fmt(row['hp']),fmt(row['rage']),row['reason']),tags=(tag,))
        if not grid.get_children():grid.insert('','end',values=('','尚无可核对的变化','','','等待战报或校准'))
        grid.yview_moveto(0)
    def select_slot(j):
        slot.set(j);refresh(True)
    for j in range(5):buttons.append(left(button(header,'',lambda j=j:select_slot(j))))
    for caption,var in [('仅本轮',current),('自动更新',auto)]:
        left(tk.Checkbutton(header,text=caption,variable=var,bg=C,fg=F,selectcolor=D,activebackground=C,activeforeground=G,command=lambda:refresh(True)))
    left(button(header,'刷新',lambda:refresh(True)))
    label(w,'最新动作在上  ·  数字按当前已知证据重算  ·  取消自动更新可停留查看旧记录',M,size=9).pack(pady=4)
    def tick():
        if auto.get():refresh()
        w.after(750,tick)
    refresh();w.after(750,tick)
    w.bind('<Escape>',lambda _:w.destroy())
    return w

def timeline():
    w=pop('本局记录 · 双方阵技与特技')
    t=tk.Text(w,bg=C,fg=F,width=75,height=19,wrap='word',font=('Microsoft YaHei UI',10));t.pack(padx=10,pady=6)
    joined=[(team,e,prefix) for team,prefix in [(s,'敌方  '),(s.get('ours'),'我方  ')] if team
            for e in ordered_events(dict(team,rd=s['rd'])) if e['k']!='校准' or e.get('note') not in ('自动先验','中途接入，高低界')]
    for team,e,prefix in sorted(joined,key=lambda a:(a[1]['r'],a[1].get('ts') or 0)):
        line=prefix+describe(team,e)+('  · '+e.get('via','跨轮补记') if e.get('backfilled') or e.get('pairedName') else '')
        if e['k'] in ('阵技','特技'):line+='  '+elapsed(e,s['rd']).split(e['label'],1)[-1]
        t.insert('end',line+'\n')
    for q in s.get('reassignedMeds',[]):
        t.insert('end',f"R{q['r']:02d}  已撤回 {q['team']}方{q['i']+1}号药格扣减 · {q['by']} {q['drug']} 归属待核\n")
    for q in s.get('unassignedMeds',[]):
        t.insert('end',f"R{q['r']:02d}  待核药品 · 未扣格   {q['by']}  {q['drug']}  {q['line']}\n")
    t.see('end');t.config(state='disabled')
    left(button(bar(w),'打开本机存档',lambda:os.startfile(LOG)))
def review():
    w=pop('读屏候选 · 只确认属于敌方的记录');items=pending[:]
    box=tk.Listbox(w,width=73,height=11,font=('Microsoft YaHei UI',10),bg=D,fg=F,selectbackground=H,selectmode='single',exportselection=False)
    for r,t in items:box.insert('end',f'R{r}  '+t)
    box.pack(padx=10,pady=8)
    if items:box.selection_set(0)
    label(w,'先核对受到影响的人。药格扣在用药者所属角色，不扣受治疗者。',Y,size=9).pack()
    target=entry(w,'记到敌方位',str(selected+1),list('12345'))
    token=session
    def accept(k):
        if not box.curselection() or target.get() not in list('12345'):return
        pos=box.curselection()[0];r,t=items[pos];i=int(target.get())-1
        def valid():return token==session and (r,t) in pending and r<=s['rd'] and w.winfo_exists()
        def consume():
            catchup.ignored.add((r,t))
            if (r,t) in pending:pending.remove((r,t))
            pos=items.index((r,t));items.pop(pos);box.delete(pos);counter.set('未归属 '+str(len(pending)))
            if items:box.selection_set(min(pos,len(items)-1))
        if not valid():info.set('记录已处理或回合不符，请重新打开候选');return
        choose(i)
        if k in ('特技','阵技'):
            m=re.search(r'使用了?\[?([\u4e00-\u9fff]{2,7})',t);record(k=='阵技',m[1] if m else '',r,consume,valid);return
        if k in ('伤害','回血'):
            v=re.search(r'(\d+)点'+('伤害' if k=='伤害' else '气血'),t)
            num=simpledialog.askstring(k,'确认本次净变化',initialvalue=v[1] if v else '',parent=w)
            if not num or not valid():return
            try:
                if not span(num):return
            except ValueError:return
            add(k,i=i,r=r,v=num)
        elif k in ('用药','忽略'):
            hit=next((q for q in s.get('unassignedMeds',[]) if q['r']==r and q['line']==t),None)
            if hit:s['unassignedMeds'].remove(hit)
            if k=='用药':add(k,i=i,r=r,drug=hit['drug'] if hit else '单格药',by=hit['by'] if hit else '')
            elif hit:paint()
        else:add(k,i=i,r=r)
        consume()
    row=bar(w)
    for k in ('伤害','回血','用药','出宠','孩子','特技','阵技','忽略'):left(button(row,k,lambda k=k:accept(k)))


def recap():
    w=pop('实战留档 · 12 月 22 日 · 第 13 回合')
    label(w,'历史画面  /  R13      与当前活动分开保存',Y,bold=True).pack(pady=8)
    file=LOG/'20261222-第13回合.md'
    txt=file.read_text(encoding='utf-8-sig') if file.exists() else '\n本机没有这场复盘，请用逐轮复盘选择已有对局。'
    t=tk.Text(w,bg=D,fg=F,width=61,height=19,wrap='char',padx=12,pady=8,font=('Microsoft YaHei UI',10))
    t.pack(padx=10,pady=8)
    for l in txt.splitlines()[1:]:
        if '---' not in l:t.insert('end',l.strip('|').replace('|','       ').replace('**','')+'\n')
    t.config(state='disabled')
def coach():
    rows,forms=ledger(s);r=s['rd'];parts=[]
    for side,e in forms.items():
        if e.get('dur') and e['r']+e['dur']==r:parts.append(side+'方'+e['label']+'预计结束')
        if e.get('cd') and e['r']+e['cd']==r:parts.append(side+'方'+e['label']+'间隔已到')
    for e in s['events']:
        if e['k']!='特技':continue
        a=e['r'];who=s['names'][e['i']] if e['side']=='敌' else e.get('ours','我方')
        if e.get('dur') and a+e['dur']==r:
            if e['label'] in ('罗汉','天地护法','群体法防'):
                parts.append('对面法防可能已断，先控接防位，再交法系爆发' if e['side']=='敌' else '我方法防可能已断，二号接防人准备')
            else:parts.append(who+e['label']+'预计结束')
        if e.get('cd') and a+e['cd']==r:parts.append(who+e['label']+'间隔已到')
    for i,p in enumerate(rows):
        if p.get('pendingRaise') or p.get('down') or s.get('partial'):continue
        q=infer(s,i)
        if q['down'] or q['conflict']:continue
        if not q['weak_hp'] and 0<q['hp'][0]<=q['hp'][1]<=.25*q['cap'][0]:parts.append(str(i+1)+'号血低，点杀前查保护')
        if not q['weak_rage'] and q['rage'][0]>=100:
            guard=any(e['k']=='特技' and e['r']<=r and e['i']==i and e['side']=='敌' and e['label'] in ('天地护法','罗汉','群体法防') for e in s['events'])
            parts.append(str(i+1)+'号高怒，'+('交过法防，优先核对减怒目标' if guard else '留意接防'))
    return '。'.join(dict.fromkeys(parts))[:72]
def call():
    t=coach()
    if not t:
        p=ledger(s)[0][selected]
        q=infer(s,selected)
        if p.get('pendingRaise'):status='拉起待核'
        elif p['down'] or q['down']:status='已倒地'
        elif q['conflict'] or s.get('partial'):status='血怒待核'
        else:status=('气血待核' if q['weak_hp'] else '估血'+fmt(q['hp']))+'。'+('怒气待核' if q['weak_rage'] else '估怒'+fmt(q['rage']))
        t=(note.get()+'。'+status) if active or not following else '指挥席就绪，等待战斗回合'
    if active and (stale or time.monotonic()-last_frame>=6):return
    if active and cached_team:
        draw_allies()
        t=cached_team[1]['goal'] if pin is None else f'我方{pin+1}号，'+cached_team[1]['actions'][pin]['act']+'。宠物，'+cached_team[1]['actions'][pin]['pet']
    if auto_left!=None and following and 'schools' not in s and not s['events']:t='上次读到自动战斗还剩%d回合。保持跟队。'%auto_left
    speak('第%d回合。'%s['rd']+t if active or not following else t)
identity_jobs=queue.Queue(maxsize=1)
def identities_worker():
    votes=LayoutVotes();layout_gen=None
    try:o=Reader()
    except:error();return
    while running:
        try:
            gen,hw,picture,slots=identity_jobs.get(timeout=1)
        except queue.Empty:continue
        try:
            if gen!=session or not following:continue
            if (gen,hw)!=layout_gen:votes=LayoutVotes();layout_gen=(gen,hw)
            anchors=s.get('barAnchors')
            if not anchors:
                fresh=votes.update(allied_layout(picture,o))
                if fresh and hw==last_h:
                    anchors=fresh[0];results.put(('layout',gen,*fresh,hw))
            if s.get('rosterVerified'):continue
            enemy=o.identities(picture,slots);ours=o.identities(picture,slots,True,anchors) if anchors else {}
            results.put(('names',gen,enemy,ours,hw))
        except Exception:error()
def report_context():
    if following and active and last_h and not stale and time.monotonic()-last_frame<6 and 'schools' in s:
        return session,last_h,s['rd']
auto_reopen=True

def toggle_reopen():
    global auto_reopen
    auto_reopen=not auto_reopen
    recovery_text.set('战报自启 ✓' if auto_reopen else '战报自启 关')
def report_worker():
    follow(report_context,results.put,lambda:running,error,lambda:(auto_reopen,s.get('reportRound',0)))
def write_report(v,actions,mine,unassigned):
    path=LOG/('战报-'+s['created'].replace(':','')+'.jsonl')
    data=dict(time=time.strftime('%H:%M:%S',time.localtime(v[7])),delayMs=round((time.time()-v[7])*1000),r=v[2],source=v[6],sig=v[4],lines=v[3],enemy=actions,ours=mine,unassigned=unassigned)
    try:
        with path.open('a',encoding='utf8') as f:f.write(json.dumps(data,ensure_ascii=False)+'\n')
    except OSError:error()
def show_report(state):
    rd=s['rd'];last=s.get('reportRound',0)
    prefix=f'战报 R{last}' if last else '战报'
    if state=='未展开':status='请展开战斗信息'
    elif state=='旧战报':status='上局战报 · 重开战斗信息'
    elif state=='异轮':status='战报回合不符'
    elif last==rd:status=prefix+' · '+s.get('reportTime','')
    elif last<rd-1:status=prefix+' 停滞 · 重开战报'
    else:status=prefix+f' · 等待 R{rd}'
    partial=state in ('未展开','旧战报','异轮') or not last or last<rd-1
    if auto_reopen and partial:status=prefix+' · 自动检查中'
    if catchup.pages and catchup.key==(session,last_h,s['created']):
        status+=' · 待认人回查'+str(len(catchup.pages))+'屏'
    if s.get('reportDropped'):status+=' · 队列漏帧'+str(s['reportDropped'])
    if s.get('reassignedMeds'):status+=' · 撤回错扣'+str(len(s['reassignedMeds']))
    if s.get('nameRecovered'):status+=' · 认人补记'+str(s['nameRecovered'])
    if s.get('reportRecovered'):status+=' · 补记'+str(s['reportRecovered'])
    logstate.set(status+(' · 有漏记' if s.get('logGap') else ''))
    if s.get('partial')!=partial:
        s['partial']=partial;paint()

liveBars=[None]*5
bar_stamp=0
bar_time=0
bar_key=None
def replay_watch():
    # 仅查询绑定客户端已打开的录像尺寸，写入成批发生，不能把它当成回合号。
    import psutil,win32process
    owner=path=None;old=0
    while running:
        time.sleep(3)
        if not (following and last_h and active):continue
        gen=session
        try:
            pid=win32process.GetWindowThreadProcessId(last_h)[1]
            if owner!=(gen,pid) or not path:
                process=psutil.Process(pid)
                base=Path(process.exe()).parent.parent/'record'
                items=[Path(x.path) for x in process.open_files() if x.path.lower().endswith('.swr') and Path(x.path).is_relative_to(base)]
                if len(items)!=1:time.sleep(10);continue
                owner=(gen,pid);path=items[0];old=0
            with path.open('rb') as f:
                if f.read(4) not in (b'K1RW',b'J0RW'):path=None;continue
                length=f.seek(0,2)
            if length>old:
                results.put(('recording',gen,length,time.monotonic()));old=length
        except (OSError,psutil.Error,win32gui.error):path=None;time.sleep(5)
def healing_worker():
    try:o=Reader()
    except Exception:error();return
    last_shift=None;prior=[None]*5;sent=0;bound_gen=None;portrait=None;checked=0
    while running:
        time.sleep(.16)
        if not (active and not stale and following and last_h and len(used_anchor)==5):continue
        try:
            gen=session;rd=s['rd'];hw=last_h;slots=used_anchor.copy()
            pic=grab(hw);captured=time.time();captured_mono=time.monotonic()
            if (gen,hw,rd)!=bound_gen:
                last_shift=None;prior=[None]*5;portrait=None;bound_gen=(gen,hw,rd);guard=PoseGuard()
            if time.monotonic()-checked>.65:
                checked=time.monotonic()
                n=portrait_rage(pic,o)
                if n is not None and (rd,n)==portrait:results.put(('portrait',gen,rd,n,captured,hw))
                portrait=rd,n
            anchors=s.get('barAnchors')
            if anchors:
                bars=team_bars(pic,anchors)
                confirmed=[b if b!=None and old!=None and abs(b-old)<=6 else None for b,old in zip(bars,prior)]
                prior=bars
                if time.monotonic()-sent>=.4:
                    results.put(('bars',gen,rd,confirmed,captured_mono,captured,hw));sent=time.monotonic()
                # 只解析游戏画面中已展开的提示框，不记录按键。
                tip=shift_read(pic,o,anchors,s['ours']['schools'])
                if tip and last_shift==(rd,tip):results.put(('shift',gen,rd,tip,confirmed[tip[0]],captured,hw))
                last_shift=(rd,tip)
            poses=guard.scan(pic,slots)
            if poses:results.put(('pose',gen,rd,poses))
            vals=o.floaters(pic,slots,green=(time.monotonic()-reader_state.lastlog<4))
            if gen==session and hw==last_h:results.put(('heal',gen,rd,vals))
        except Exception:time.sleep(.7)
def scanner():
    import ctypes
    try:o=Reader()
    except: error();results.put(('error','读屏未加载，可用手记'));return
    blocked={};lastsearch=0
    bound_title=None
    jump=JumpGuard();miss=0;hw=0;prev_auto=None;prev_lines=set();last_gen=-1
    prior_children=set();last_scan=0;lastcheck=0;bad=False;last_identity=0;remember=[];last_rd_seen=0;previous_valid=0
    while running:
        time.sleep(.28 if remember else .84)
        if not following:continue
        try:
            gen=session;now=time.monotonic()
            wins=[w for w in sorted(online()) if blocked.get(w,0)<now]
            if chosen and chosen not in wins:
                hw=0;remember=[];last_gen=-1
                results.put(('error','指定窗口暂不可见 · 已暂停跟随'));continue
            if not wins:
                hw=0;remember=[];last_gen=-1
                results.put(('error','等待登录 · 已跳过登录页和断线窗口'));continue
            if chosen and chosen in wins:hw=chosen
            if hw not in wins:hw=wins[0];miss=3;last_gen=-1
            if not active and miss>=3 and len(wins)>1 and now-lastsearch>2.2 and not chosen:
                lastsearch=now
                for w in wins:
                    if w==hw:continue
                    probe=grab(w)
                    if o.fields(probe) and not o.disconnected(probe):
                        hw=w;last_gen=-1;break
            h=hw
            caption=win32gui.GetWindowText(h)
            if caption!=bound_title or last_gen!=gen:
                bound_title=caption
                results.put(('bind' if last_gen!=gen else 'caption',gen,h,caption.split(' - ')[-1] if ' - ' in caption else '竞技窗口'))
            if last_gen!=gen:prior_children=set();prev_auto=None;prev_lines=set();last_gen=gen;remember=[];lastcheck=0;bad=False
            im=grab(h);now=time.monotonic()
            if now-lastcheck>6:
                bad=o.disconnected(im);lastcheck=now
            if bad:
                blocked[h]=now+12;hw=0;last_gen=-1
                results.put(('error','绑定窗口已掉线，暂停播报'));time.sleep(2);continue
            quick=bool(remember and s.get('points') and now-last_scan<2.4)
            if not quick:last_scan=now
            d=o.fields(im,quick)
            if d and not quick and 'schools' in s and d['round']==s['rd']:
                childs=set(o.children(im,s['schools']))
                for j,role in childs&prior_children:results.put(('child',gen,d['round'],j,role))
                prior_children=childs
            if d and 'schools' in s and not jump.allow(gen,h,s['rd'],d['round'],im,o):
                results.put(('skipround',gen,d['round']));continue
            if d and s.get('points') and d['round']>=s['rd']:
                found=d['slots']
                d['slots']=[next((u for u in found if u[2]==name and abs(u[0]-x)<18 and abs(u[1]-y)<20),[x,y,name,None,None]) for (x,y),name in zip(s['points'],s['schools'])]
            n=o.autoplay(im) if d and not d.get('slots') else None
            if n!=None and n==prev_auto:results.put(('auto',gen,n))
            prev_auto=n
            if not d:
                miss+=1
                if miss==3 or miss%8==0:results.put(('wait',gen,h))
                if miss>=5:remember=[]
                continue
            miss=0
            if d['round']==1 and last_rd_seen>1:remember=[]
            if remember and d.get('source')=='卡片' and all(row[2]!='待辨' for row in remember):
                d['slots']=[next((u for u in d['slots'] if u[2]==name and abs(u[0]-x)<18 and abs(u[1]-y)<20),[x,y,name,None,None]) for x,y,name,*_ in remember]
            if d['slots']:
                if d.get('source')=='卡片' and remember:
                    d['slots']=[cur if cur[2]!='待辨' else [old[0],old[1],'待辨',None,None] for old,cur in zip(remember,d['slots'])]
                remember=d['slots'];previous_valid=now
            if not d['slots'] and now-previous_valid>55:remember=[]
            last_rd_seen=d['round']
            d['anchored']=bool(remember)
            results.put(('read',gen,h,d,now))
            if remember and (not s.get('rosterVerified') or not s.get('barAnchors')) and now-last_identity>=(1.6 if s.get('barAnchors') else .52) and not identity_jobs.full():
                last_identity=now;identity_jobs.put_nowait((gen,h,im,remember))
            if remember and (not reader_state.haslog or now-reader_state.lastlog>4):results.put(('float',gen,d['round'],[],o.floaters(im,remember,True)))
        except Exception as e:
            last_gen=-1;results.put(('error','画面暂不可读，稍后重试'));time.sleep(2)
auto_left=None;warned=set();last_h=0;paw_votes={}
def apply(d,h):
    global last_rd,previous,active,frozen,last_h,used_anchor,reader_state
    last_h=h;rd=d['round'];old=previous;previous=d
    if not old or rd!=old['round']:
        info.set(f'正在复核第 {rd} 回合 · 窗口 {h}');return
    if last_rd and rd<last_rd and rd!=1:
        active=False;paint()
        info.set('回合倒退，暂停同步，请核对是否新局');return
    if rd==1 and (last_rd>1 or (last_rd==0 and s['rd']>1) or ('schools' in s and not d['slots'] and not active and auto_left!=None)):
        if not frozen:reset(True)
    if s['rd']>rd and (s['events'] or s['rd']>1):
        info.set('已存档回合更高，点「新局」后跟随当前画面');return
    resumed=not active
    active=True;s.pop('lastActive',None)
    if rd!=last_rd or resumed:
        if 'schools' in s and rd>s['rd']:
            if s.get('reportRound',0)<rd-1:
                s['logGap']=rd-1
                s.setdefault('missingRounds',[]).extend(range(max(s.get('reportRound',0)+1,s['rd']),rd))
            s['partial']=s.get('reportRound',0)<rd-1
        last_rd=rd;s['rd']=rd;paint()
    slots=d['slots'];prev=old['slots'];status='暂无五人读数' if auto_left is None else f'自动战斗上次读到剩 {auto_left} 回合'
    if len(slots)==5 and len(prev)==5:
        names=[item[2] if item[2]==prev[idx][2] else '待辨' for idx,item in enumerate(slots)]
        if 'schools' in s:
            names=[prevname if name=='待辨' else name for prevname,name in zip(s['schools'],names)]
            if any(a!=b and a!='待辨' for a,b in zip(s['schools'],names)):
                info.set('检测到不同阵容，等待下一帧复核');return
        if 'schools' in s and s['schools']!=names and '待辨' in s['schools']:
            s['schools']=names;s['names']=[v if v in ('力五庄','封五庄') and n=='五庄' else n for v,n in zip(s['names'],names)]
            for a in seed(names,s.get('start',rd)):
                for x in s['events']:
                    if x['k']=='校准' and x['i']==a['i'] and x.get('note') in ('自动先验','中途接入，高低界'):x.update(a);break
            paint()
        if 'schools' not in s:
            s['schools']=names;s['start']=rd;s['autoEst']=True;s['created']=datetime.datetime.now().isoformat(timespec='seconds')
            if not s['events']:s['events'].extend(seed(names,rd))
            mine=initial();mine.update(rd=rd,start=rd,schools=['待辨']*5,names=['待辨']*5,autoEst=True)
            mine['events']=list(seed(mine['schools'],rd))
            s['ours']=mine
            if s['names']==initial()['names']:s['names']=names.copy()
            paint()
        if names!=s['schools'] and '待辨' in names:
            orders();info.set('沿用已确认的门派 · 正在读取战况');return
        if names!=s['schools']:
            info.set('阵容与已存档不同，请核对窗口或点新局');return
        if d.get('source')=='名牌' and '待辨' not in names and not s.get('points'):
            s['points']=[slot[:2] for slot in slots]
        used_anchor=slots;stable=0;rows,_=ledger(s);updates=[]
        for j,item in enumerate(slots):
            v=item[3]
            if v is None or v>7 or item[2]!=prev[j][2]:continue
            reading=(session,rd,j)
            before=paw_votes.get(reading)
            paw_votes[reading]=v
            if before!=v:continue
            p=rows[j];stable+=1
            if p['pet'] and v>p['pet'][1] and p['paw']:continue
            if p['pet'] and v==p['pet'][0]==p['pet'][1] and p['paw']==rd:continue
            updates.append(dict(k='爪印',r=rd,i=j,v=str(v),note='双帧'))
        if updates:snapshot();s['events'].extend(updates);paint()
        autotext.set('五人对战 · R'+str(rd))
        status=f'已连接 {server.get()} · 自动记账'
    if 'schools' in s and (d.get('anchored') or slots):
        if s.get('partial'):status='战报正在复核 · 飘字辅助'
        orders()
        if not slots:status='锁定五人 · 位置沿用上次读数'
    if s.get('recordBytes') and active:status+=f" · 录像 {s['recordBytes']//1024} KB"
    info.set(status)
def poll():
    global active,previous,auto_left,liveBars,bar_time,bar_key,last_frame,stale,bar_stamp
    deadline=time.monotonic()+.035
    try:
        while not results.empty() and time.monotonic()<deadline:
            v=results.get_nowait()
            if not following:continue
            if v[0]=='fault':
                if v[1]==session:info.set(v[2])
                continue
            if v[0]=='error':
                server.set('未连接');logstate.set('画面不可读')
                info.set(v[1]);was=active;active=False;previous=None
                if was or recent.get().startswith("角色"):paint()
                continue
            if v[1]!=session:continue
            if v[0]=='bind':
                global last_h
                if last_h and last_h!=v[2] and 'schools' in s:
                    reset(True)
                    last_h=v[2];active=False;continue
                last_h=v[2];server.set(v[3]);previous=None;active=False
                info.set('已连接 '+server.get()+' · 等待战斗');paint()
            elif v[0]=='caption' and v[2]==last_h:
                server.set(v[3])
            elif v[0]=='skipround':
                if active and not stale:stale=True;previous=None;paint()
                info.set('回合数字跳变，暂缓记账 · 等待确认')
            elif v[0]=='overflow' and last_h==v[4] and active:
                s['reportDropped']=s.get('reportDropped',0)+v[3]
                s['overflowRound']=max(s.get('overflowRound',0),v[2])
                s['logGap']=max(s.get('logGap',0),v[2]);s['partial']=True
                paint()
            elif v[0]=='recovery' and report_context()==(v[1],v[4],v[2]):
                logstate.set('战报 · '+v[3])
                s['reportRecovery']=dict(r=v[2],result=v[3],time=time.strftime('%H:%M:%S'))
                if v[3] in ('未确认关闭','未确认展开'):info.set('战报开关未响应，将自动复查')
            elif v[0]=='logstatus' and report_context()==(v[1],v[4],v[2]):
                show_report(v[3])
            elif v[0]=='pose' and active and s['rd']==v[2] and 'schools' in s:
                rows=ledger(s)[0]
                for idx,kind in v[3]:
                    row=rows[idx]
                    if (kind=='倒地')==row['down']:continue
                    if kind=='站立' and not row['down']:continue
                    event=dict(i=idx,r=v[2],ts=round(time.time(),2),note='姿态双帧确认')
                    if kind=='倒地':event.update(k=kind)
                    else:event.update(k='复活',v='',label='起身方式未知')
                    snapshot();s['events'].append(event);paint()
            elif v[0]=='child' and active and v[2]==s['rd'] and 'schools' in s:
                idx,role=v[3:5]
                if not any(e['i']==idx and e['k']=='孩子' for e in s['events']):
                    snapshot();s['events'].append(dict(k='孩子',r=v[2],i=idx,label=role,note='155门派卡双帧 · 首次看见'))
                    paint()
            elif v[0]=='layout' and active and v[-1]==last_h and 'ours' in s and not s.get('barAnchors'):
                s['barAnchors']=v[2];s['ours']['schools']=v[3];paint()
            elif v[0]=='portrait' and active and v[2]==s['rd'] and last_h==v[5]:
                if s.get('portrait',{}).get(str(v[2]))!=v[3]:
                    s.setdefault('portrait',{})[str(v[2])]=v[3]
                    s.setdefault('portraitHistory',[]).append(dict(r=v[2],rage=v[3],ts=round(v[4],3),hw=v[5],t=time.strftime('%H:%M:%S',time.localtime(v[4]))))
                    paint()
            elif v[0]=='recording':
                s['recordBytes']=v[2]
                if s.get('reportRound',0)<s['rd']-1:info.set('录像已增长 · 战报自动检查中' if auto_reopen else '战报落后 · 自动重开已关')
            elif v[0]=='bars' and active and s['rd']==v[2] and last_h==v[6]:
                # 取帧后 OCR 可能阻塞，过期条只可用于历史核对。
                liveBars=v[3];bar_time=v[4];bar_stamp=v[5];bar_key=(session,v[2],v[6]);draw_allies()
                if any(b is not None for b in liveBars):
                    hist=s.setdefault('barHistory',[])
                    if not hist or hist[-1]['r']!=v[2] or hist[-1]['hpPct']!=liveBars:
                        hist.append(dict(r=v[2],ts=round(v[5],3),hw=v[6],hpPct=liveBars))
                        del hist[:-2500]
            elif v[0]=='shift' and active and s['rd']==v[2] and last_h==v[6]:
                idx,amount=v[3];key=str(idx);rd=str(v[2])
                values=s.setdefault('shift',{}).setdefault(rd,{})
                last_read=next((e for e in reversed(s.get('shiftReadings',[])) if e['r']==v[2] and e['i']==idx),None)
                bound=s.get('ours',{}).get('actors',{}).get(key)
                renewed=bool(last_read and any(e['i']==idx and e['r']==v[2] and (last_read.get('ts') or 0)<(e.get('ts') or 0)<=v[5] for e in s.get('ours',{}).get('events',[])))
                if values.get(key)!=amount or not last_read or last_read.get('actor')!=bound or renewed:
                    values[key]=amount
                    s.setdefault('shiftReadings',[]).append(dict(r=v[2],i=idx,rage=amount,hpPct=v[4],hw=v[6],actor=s['ours'].get('actors',{}).get(key),ts=round(v[5],3),t=time.strftime('%H:%M:%S',time.localtime(v[5]))))
                    paint()
            elif v[0]=='auto':
                n=v[2]
                if auto_left!=None and n>auto_left+2:warned.clear()
                changed=n!=auto_left
                auto_left=n;autotext.set(f'自动战斗 · 上次余 {n} 回合')
                if changed:handoff()
                band=1 if n<=2 else 2 if n<=5 else 3
                if band<3 and band not in warned:
                    speak('自动战斗还剩%d回合，请检查是否需要续自动，保持跟队。'%n);warned.add(band)
            elif v[0]=='wait':
                if active and 'schools' in s:s['lastActive']=time.strftime('%H:%M:%S')
                info.set('已连接 '+server.get()+' · 等待进入战斗');active=False;previous=None
                if logstate.get()!='等待战斗':logstate.set('等待战斗');paint()
            elif v[0]=='read' and v[2]==last_h:
                last_frame=v[4]
                if time.monotonic()-last_frame>6:continue
                if stale and previous and previous['round']==v[3]['round']:
                    stale=False
                    last_rd_before=last_rd
                    apply(v[3],v[2])
                    if active and last_rd_before==last_rd:paint()
                else:apply(v[3],v[2])
            elif v[0]=='names' and active and v[-1]==last_h and 'schools' in s:
                before_names=(dict(s.get('actors',{})),dict(s.get('ours',{}).get('actors',{})))
                recovered=0
                if not s.get('rosterVerified'):reader_state.names({t:j for t,j in v[2].items() if j<5})
                if len(v)>3:
                    if not s.get('rosterVerified'):friendly.names(v[3])
                    from 自动战术 import norm
                    for nick,idx in v[3].items():
                        if not s.get('rosterVerified') and idx<5 and friendly.aliases.get(norm(nick))==idx and 'ours' in s:
                            actors=s['ours'].setdefault('actors',{})
                            actors[str(idx)]=friendly.preferred(idx,actors.get(str(idx),''),nick)
                            s['ours']['names'][idx]=actors[str(idx)][:8]
                for nick,idx in v[2].items():
                    from 自动战术 import norm
                    if not s.get("rosterVerified") and idx<5 and reader_state.aliases.get(norm(nick))==idx:
                        actors=s.setdefault('actors',{})
                        actors[str(idx)]=reader_state.preferred(idx,actors.get(str(idx),''),nick)
                if active and following:
                    recovered=catchup.recover((session,last_h,s['created']),(reader_state,friendly),s,pending)
                    if recovered:info.set('认全双方，回查补记 '+str(recovered)+' 条')
                if recovered or before_names!=(s.get('actors',{}),s.get('ours',{}).get('actors',{})):paint()
            elif v[0] in ('log','float','heal') and 'schools' in s and active and (v[2]==s['rd'] or (v[0]=='log' and v[2]==s['rd']-1)):
                if v[0] in ('float','heal'):actions=reader_state.floating(v[3],v[2]);unknown=[]
                else:
                    if last_h!=v[5] or not v[3]:continue
                    if v[2]<s['rd']:
                        if v[2]<s.get('start',1):continue
                        from 战报跟踪 import backfill,close_gap
                        actions,mine=backfill(s,reader_state,friendly,v[3],v[2],v[7],v[6] in ('标题','双标题补尾'))
                        # 两个连续标题之间的完整上轮正文可以解除整轮缺失。局部补到的尾页保留缺失标志。
                        recovered_gap=close_gap(s,v[2],v[6],actions,mine,v[3])
                        if recovered_gap:
                            s.setdefault('reportTime',time.strftime('%H:%M:%S',time.localtime(v[7])))
                            show_report('标题')
                        write_report(v,actions,mine,[])
                        if actions or mine or recovered_gap:paint()
                        continue
                    if s.get('reportSig')==v[4] and (s.get('reportRound')==v[2] or v[6]!='标题'):continue
                    s['reportSig']=v[4]
                    if s.pop('skipFirstLog',False) and v[6]!='标题':store();continue
                    s.update(reportRound=v[2],lastReportTs=v[7],reportTime=time.strftime('%H:%M:%S',time.localtime(v[7])))
                    show_report(v[6])
                    # 标题上半屏已被剔除。同额伤害或同一种药跨回合重现，仍要计入。
                    if v[6]=='标题':
                        reader_state.prev.clear();friendly.prev.clear()
                    if any(re.search('火风铃|风火铃|愤怒|灵印|古巫|元神怒意|狂化怒意|绵里藏针|枯木逢春|喝了|醉生梦死',l) for l in v[3]):
                        s.setdefault('rageHazards',[]).append(round(v[7],3))
                    catchup.keep((session,last_h,s['created']),(reader_state,friendly),v[2],v[7],v[6],v[3])
                    actions,mine,unknown,unassigned=paired_lines(reader_state,friendly,v[3],v[2],s)
                    if 'ours' not in s:mine=[]
                if v[0]!='log':
                    mine=friendly.floating(v[4],v[2]) if 'ours' in s and v[0]=='float' and len(v)>4 else []
                if v[0]=='log':
                    write_report(v,actions,mine,unassigned)
                    if unassigned:mednote.set('药待核 '+str(len(s['unassignedMeds'])))
                    if not actions and not mine:
                        if v[6]=='标题':paint()
                        else:store()
                if actions or mine:
                    for event in actions:
                        if event.get('role') and s['schools'][event['i']]=='五庄':s['names'][event['i']]=event['role']
                    for event in actions+mine:event.setdefault('ts',round(v[7] if v[0]=='log' else time.time(),2))
                    snapshot();s['events'].extend(actions)
                    if mine:s['ours']['events'].extend(mine)
                    paint()
                for l in unknown:
                    key=re.sub(r'\W','',l)
                    if not key or v[2]-seen.get(key,-20)<=1:continue
                    seen[key]=v[2];pending.insert(0,(v[2],l))
                del pending[50:];counter.set('未归属 '+str(len(pending)))
    except:error()
    finally:root.after(12 if not results.empty() else 70,poll)
def windows():
    global chosen,previous,session
    a=sorted(online())
    if not a:info.set('请先显示幻唐志的游戏窗口');return
    cur=chosen or last_h or a[0];chosen=a[(a.index(cur)+1)%len(a)] if cur in a else a[0];previous=None;session+=1;pending.clear();seen.clear();paint();info.set('绑定窗口 '+str(chosen))
def close():
    global running,active
    store()
    if not journal.flush():
        if not messagebox.askyesno('存档尚未写入','本机写入失败，后台仍在重试。仍要关闭并放弃最后的未保存改动吗？',parent=root):return
    advisor.live.clear('已关闭')
    running=False;active=False;vqueue.put(None)
    try:handoff()
    finally:journal.close();root.destroy()
def mini():
    if body.winfo_manager():
        body.pack_forget();call_bar.pack_forget();small.config(text='展开')
    else:
        call_bar.pack(fill='x',padx=9,pady=3);body.pack(fill='both');small.config(text='精简')
def dragstart(e):root.x=e.x_root-root.winfo_x();root.y=e.y_root-root.winfo_y()
def drag(e):root.geometry('+%d+%d'%(max(0,e.x_root-root.x),max(0,e.y_root-root.y)))
def sv(t=''):return tk.StringVar(root,t)
server=sv('连接中');detail=sv();linktext=sv();autotext=sv('等候自动战斗读数');title=sv();info=sv('正在加载本机识别 · 可先手动登记');formtxt={i:sv() for i in ['我','敌']};recent=sv();counter=sv();note=sv();voicetxt=sv('播报 关');followtext=sv('自动读屏')
stats=sv('150 级  ·  5v5');listen=sv();logstate=sv('等待识别');owntext=sv();shifttext=sv()
top=bar(root)
head=left(label(top,'幻唐志   指挥席',G,size=11,bold=True,cursor='fleur'));head.bind('<Button-1>',dragstart);head.bind('<B1-Motion>',drag)
left(label(top,textvariable=title,fg=Y,bold=True,width=10))
left(label(top,textvariable=server,fg=M,size=9))
small=button(top,'精简',mini);small.pack(side='right',padx=2)
e=button(top,'',tts);e.config(textvariable=linktext);e.pack(side='right',padx=4)
left(label(top,textvariable=listen,fg=G,size=9))
left(label(top,textvariable=logstate,fg=Y,size=8,wraplength=330))
button(top,'逐轮复盘',lambda:replay(root,LOG,s),True).pack(side='right',padx=3)
strip=Strip(root,lambda:diagnostics())
banner=frame(root,D);banner.pack(fill='x',padx=10,pady=(4,2))
left(label(banner,'建议',G,D,9,True))
alert=sv()
alert_label=label(root,textvariable=alert,fg=Y,bg='#222e37',size=9,bold=True,anchor='w')
copy_btn=button(banner,'复制口令',lambda:copy_calls())
copy_btn.pack(side='right',padx=3)
msg=left(label(banner,textvariable=recent,fg=F,bg=D,anchor='w',size=10,bold=True,wraplength=820))
from 推演面板 import Advisor
advisor=Advisor(root,LOG/'模型设置.json',pop,button,label,bar)
transcript_cache={}
def command_log():
    if 'schools' not in s:return {}
    if not active and following and not s.get('lastActive'):return s.get('yyRounds',{})
    when=datetime.datetime.fromisoformat(s['created'])
    day=when.strftime('%Y%m%d')
    items={}
    for path in sorted(LOG.glob('旁听-'+day+'-*.jsonl')):
        stamp_key=(path.stat().st_mtime_ns,path.stat().st_size)
        if path not in transcript_cache or transcript_cache[path][0]!=stamp_key:
            transcript_cache[path]=(stamp_key,path.read_text(encoding='utf8',errors='ignore').splitlines())
        for line in transcript_cache[path][1]:
            try:
                e=json.loads(line);r=e.get('rd');stamp=e['t'];r=s.get('callCorrections',{}).get(stamp,r)
                if not isinstance(r,int) or not 1<=r<=s['rd'] or stamp<when.strftime('%H:%M:%S'):continue
                if s.get('lastActive') and stamp>s['lastActive']:continue
                msg=e['txt'].replace('\n',' ').strip()
                if not msg or re.search('语音测试|听到请回',msg):continue
                items.setdefault(str(r),[]).append(stamp+'  '+msg)
            except (ValueError,KeyError,TypeError):continue
    return items or s.get('yyRounds',{})
def script_text():
    lines=[]
    for rd in range(s['rd'],s.get('start',1)-1,-1):
        lines.append(f'第 {rd} 回合')
        if str(rd) in s.get('callNotes',{}):lines.append(s['callNotes'][str(rd)])
        if str(rd) in s.get('calls',{}):lines.append('回合初建议  '+s['calls'][str(rd)])
        saved=s.get('positionCalls',{}).get(str(rd))
        first=s.get('firstPositionCalls',{}).get(str(rd))
        if first and first!=saved:
            lines.append('初次分工  '+first['goal'])
            for item in first['actions']:lines.append(item['title']+'  '+item['act']+'  宠 '+item.get('pet','未记录'))
        if saved:
            lines.append('分位建议  '+saved['goal'])
            if saved.get('case'):lines.append('依据  '+saved['why']+'   参考 '+saved['case'])
            for item in saved['actions']:
                rage=f" · {item['rage']}怒" if item.get('rage') is not None else ''
                lines.append(item['title']+rage+'  '+item['act']+'   '+item.get('alt',''))
                if item.get('pet'):lines.append('    宠物 · '+item['petType']+'  '+item['pet']+'  '+item['petAlt']+'  依据 '+item['petProof'])
        lines.extend(s.get('yyRounds',{}).get(str(rd)) or ['本轮没有清晰的 YY 转写'])
        lines.append('')
    return '\n'.join(lines)
def show_commands():
    global call_view
    if call_view and call_view.winfo_exists():call_view.winfo_toplevel().lift();return
    w=pop('本局指挥记录 · YY 频道')
    label(w,'YY 战术转写   /   频道混音，可能有误听，按发言时间保留改令',G,bold=True).pack(padx=12,pady=6)
    a=frame(w);a.pack(padx=10,pady=8)
    sb=tk.Scrollbar(a);sb.pack(side='right',fill='y')
    call_view=tk.Text(a,bg=C,fg=F,width=68,height=19,wrap='char',yscrollcommand=sb.set,font=('Microsoft YaHei UI',10),relief='flat')
    sb.config(command=call_view.yview);call_view.pack(side='left')
    render_calls()
def render_calls():
    if call_view and call_view.winfo_exists():
        top=call_view.yview()[0];call_view.config(state='normal');call_view.delete('1.0','end')
        call_view.tag_config('rd',foreground=G,spacing1=5,spacing3=4)
        for line in script_text().splitlines():call_view.insert('end',line+'\n','rd' if line.startswith('第 ') else '')
        call_view.config(state='disabled');call_view.yview_moveto(top)
def refresh_calls():
    global call_key
    try:
        if active and cached_team and cached_team[0][1] and time.monotonic()-bar_time>=1.8:
            draw_allies()
        items=command_log()
        key=(active,following,s.get('created'),s['rd'],items,s.get('calls',{}).copy(),s.get('positionCalls',{}).get(str(s['rd'])))
        if key!=call_key:
            current=items.get(str(s['rd']),[])
            if not active and following:
                live_call.set('等待新对局 · 上局口令点「指挥记录」查看' if 'schools' in s else '进场后按回合记录人宠分工')
            else:
                prefix='R' if active and following else '复盘 R'
                live_call.set(prefix+str(s['rd'])+'  '+('   /   '.join(z[10:] for z in current[-2:])[-47:] if current else '暂无本回合转写'))
            if 'schools' in s and (active or not following or items!=s.get('yyRounds',{})):
                s['yyRounds']=items
                lines='本场 YY 战术转写 · 频道混音，可能有误听\n\n'+script_text()
                dst=LOG/('指挥记录-'+s['created'].replace(':','')+'.txt')
                dst.write_text(lines,encoding='utf-8-sig')
                store()
            render_calls();call_key=key
    except Exception:error()
    finally:root.after(1200,refresh_calls)
call_key=None;call_view=None;live_call=sv()
call_bar=a=bar(root)
left(button(a,'指挥记录',show_commands,True))
left(label(a,'YY 转写',M,size=9))
left(label(a,textvariable=live_call,fg=Y,anchor='w',size=9,wraplength=780))
root.after(150,refresh_calls)
body=frame(root);body.pack(fill='both')
team_box=bar(body);cards=[];meters=[];pin=None;pin_name='';pin_session=None;cached_team=None;by_slot=False
def toggle_target():
    global by_slot,pin_name,pin_session
    by_slot=not by_slot
    pin_name='' if by_slot or pin==None else s.get('ours',{}).get('actors',{}).get(str(pin),'')
    pin_session=s.get('created')
    mode_btn.config(text='固定号位' if by_slot else '跟随昵称',fg=Y if by_slot else G)
    draw_allies()
def focus_member(j):
    global pin,pin_name,pin_session
    pin=None if pin==j else j
    pin_name=s.get('ours',{}).get('actors',{}).get(str(pin),'') if pin!=None and not by_slot else ''
    pin_session=s.get('created')
    draw_allies()
def draw_team(bars):
    global cached_team,pin,pin_session,pin_name
    if 'schools' not in s or 'ours' not in s or (not active and following) or (stale and following):
        cached_team=None
        alert.set('');alert_label.pack_forget()
        if not active and following:
            team_box.pack_forget();aux.pack_forget()
        elif not team_box.winfo_manager():
            team_box.pack(fill='x',padx=9,pady=3,before=controls);aux.pack(fill='x',padx=9,pady=3,before=controls)
        if active:recent.set('画面超时 · 暂停派令，保留最后读数' if stale else '正在辨认双方阵容，等待站位确认')
        for j,(c,h,b,pb) in enumerate(cards):h.config(text=f'{j+1} 号');b.config(text='等待识别');pb.config(text='宠 · 待辨')
        tip.set('点击队员，只看该位置的动作和备选方案。');return
    if not team_box.winfo_manager():
        anchor=tablewrap if tablewrap.winfo_manager() else controls
        team_box.pack(fill='x',padx=9,pady=3,before=anchor)
        aux.pack(fill='x',padx=9,pady=3,before=anchor)
    roster=s['ours'].get('actors',{})
    if not by_slot and pin!=None and pin_session==s.get('created') and not pin_name:
        pin_name=roster.get(str(pin),'')
    if pin_name:
        matches=[i for i in range(5) if roster.get(str(i))==pin_name]
        pin=matches[0] if len(matches)==1 else None
    elif not by_slot and pin_session!=s.get('created'):pin=None
    key=(s['rd'],tuple(bars or []),active,following,s.get('created'),tuple(sorted(s.get('shift',{}).get(str(s['rd']),{}).items())))
    current_rows=ledger(s)[0]
    if cached_team is None or cached_team[0]!=key:
        a=assignments(s,current_rows,bars)
        cached_team=key,a
        if active and following:
            keyrd=str(s['rd'])
            s.setdefault('positionCalls',{})[keyrd]=a
            s['order']='第%d回合。'%s['rd']+a['goal']
            if sum('待辨' not in x['title'] for x in a['actions'])==5:
                s.setdefault('firstPositionCalls',{}).setdefault(keyrd,a)
    a=cached_team[1];live=active and following
    signals=cues(s,current_rows,a,bars)
    alert.set('    ·    '.join(t for t,_ in signals[:3]))
    if signals:
        alert_label.config(fg=signals[0][1])
        if not alert_label.winfo_manager():alert_label.pack(fill='x',after=banner,padx=10)
    else:alert_label.pack_forget()
    for i,(c,h,b,pb) in enumerate(cards):
        x=a['actions'][i];bg=H if i==pin else D
        level=bars[i] if bars and len(bars)>i else None
        tint='#ff938c' if level is not None and level<=35 else G if level is not None else '#31465d'
        meters[i].config(bg=bg)
        meters[i].delete('all')
        meters[i].create_rectangle(0,0,900,4,fill='#31465d',outline='')
        if level is not None:meters[i].create_rectangle(0,0,max(1,meters[i].winfo_width())*level/100,4,fill=tint,outline='')
        c.configure(bg=bg,highlightbackground=G if i==pin else '#35495d' if x.get('petDrug') else D)
        suffix=('  '+str(x['rage'])+'怒') if x.get('rage') is not None else ''
        h.configure(text=x['title']+suffix,fg=G if i==pin else M,bg=bg)
        pb.configure(text=x['petType']+' '+x['pet'],bg=bg,fg=Y if x.get('petDrug') else '#81d8ff')
        b.configure(text=x['act'],bg=bg,fg={'已动':M,'限制':Y,'保护':G,'输出':'#ffc5a6','待起':'#ff9089'}.get(x['tag'],F))
    prefix='实战' if live else '手记'
    if pin is None:
        recent.set(prefix+'  '+a['goal'])
        tip.set(('暂未匹配 '+pin_name+'  ' if pin_name else '')+a['why']+'   |   '+a['case']+'   ·   点队员看备选')
    else:
        x=a['actions'][pin];opp=x['foe']
        recent.set(prefix+'  '+x['title']+'   →   '+x['act']+'   宠物 · '+x['pet']+'（'+x['petProof'][:12]+'）')
        target_text=('目标 '+a['enemy'][opp]+'  ' if opp is not None else '')
        if 'petTarget' in x:
            slot=x['petTarget']
            target_text+='送药给我'+str(slot+1)+' '+roster.get(str(slot),'')+'  '
        tip.set(target_text+'备选  '+x['alt']+'  ·  宠物  '+x['petAlt'])
    all_btn.config(text='全队' if pin==None else '返回全队',fg=G if pin!=None else M)
for i in range(5):
    team_box.columnconfigure(i,weight=1,uniform='member')
    c=tk.Frame(team_box,bg=D,highlightthickness=1,highlightbackground=D,cursor='hand2')
    c.grid(row=0,column=i,padx=2,sticky='nsew')
    h=label(c,'',M,D,size=8,anchor='w');h.pack(fill='x',padx=3)
    b=label(c,'',F,D,size=9,bold=True,anchor='w',wraplength=195,justify='left');b.pack(fill='x',padx=3)
    pb=label(c,'',M,D,size=8,anchor='w',wraplength=195,justify='left');pb.pack(fill='x',padx=3)
    meter=tk.Canvas(c,height=4,width=1,highlightthickness=0,bg='#31465d')
    meter.pack(fill='x',padx=6,pady=(2,4))
    meters.append(meter)
    for obj in (c,h,b,pb,meter):obj.bind('<Button-1>',lambda e,i=i:focus_member(i))
    cards.append((c,h,b,pb))
tip=sv();aux=bar(body)
all_btn=left(button(aux,'全队',lambda:focus_member(None)))
mode_btn=left(button(aux,'跟随昵称',toggle_target));mode_btn.config(fg=G)
left(label(aux,textvariable=tip,size=9,fg=M,anchor='w',wraplength=820))

standby=frame(body);tablewrap=frame(body)
overview=bar(standby)
left(label(overview,'150 级    5v5',Y,size=10,bold=True))
left(label(overview,'人物排位   /   跨服擂台',fg=M,size=9))
left(label(overview,'进场后自动分配人物和宠物动作',fg=F,size=9))
guide=bar(standby)
for t,cmd in [('查看存档回合',lambda:replay(root,LOG,s)),('运行自检',lambda:diagnostics()),('使用说明',lambda:os.startfile(BASE/'指挥席使用.md'))]:
    left(button(guide,t,cmd))
left(label(guide,'面板内 1–5 聚焦队员    0 全队    F2 精简',fg=M,size=9))
a=bar(tablewrap);left(label(a,'敌方阵容',F,bold=True));left(label(a,textvariable=stats,fg=G,size=9))
mednote=sv('药待核 0')
medbutton=button(a,'',timeline);medbutton.config(textvariable=mednote,fg=Y);medbutton.pack(side='right')
button(a,'血怒明细',blood_history).pack(side='right',padx=4)
label(a,'* 待核 · ≤ 上限',M,size=8).pack(side='right')
table=bar(tablewrap);cells=[]
for j,(name,width) in enumerate(zip(['站位  /  门派  /  昵称','本轮净扣','累计净扣','估算气血','估怒','余药格','宝宝','孩子','最近技能'],[21,8,8,14,10,7,5,5,12])):
    table.columnconfigure(j,weight=1)
    label(table,name,M,width=width,size=9,anchor='w' if not j else 'center').grid(row=0,column=j,sticky='nsew')
for i in range(5):
    cells.append([])
    for j in range(9):
        z=label(table,'',cursor='hand2',size=9,bold=j==0,anchor='w' if j==0 else 'center');z.grid(row=i+1,column=j,sticky='nsew',pady=1,ipady=3)
        z.bind('<Button-1>',lambda e,i=i:choose(i));z.bind('<Double-Button-1>',lambda e:calibrate());cells[i].append(z)
a=bar(tablewrap);left(label(a,textvariable=note,fg=G,size=9,bold=True));left(label(a,textvariable=detail,anchor='w',fg=M,size=9,wraplength=958))
a=bar(tablewrap)
for side in ['敌','我']:left(label(a,textvariable=formtxt[side],fg=Y if side=='敌' else G,anchor='w',size=9,width=38))
a=bar(tablewrap);left(label(a,'我方  /  当前血条',F,bold=True,size=9));allycells=[]
for i in range(5):
    z=left(label(a,'',G,D,size=8,width=13,cursor='hand2'));z.bind('<Button-1>',lambda e,i=i:focus_member(i));allycells.append(z)
a=bar(tablewrap);left(label(a,'我方  /  实读怒气',F,bold=True,size=9));ragecells=[]
left(label(allycells[0].master,textvariable=owntext,fg=Y,size=9))
for i in range(5):ragecells.append(left(label(a,'—',M,D,size=8,width=13)))
left(label(a,textvariable=shifttext,fg=M,size=9))
controls=bar(body)
fitnote=sv('血怒研读')
left(button(controls,'',compare_hits)).config(textvariable=fitnote,fg=G)
def toolshelf():
    if editor.winfo_manager():editor.pack_forget();more.config(text='更多')
    else:editor.pack(fill='x');more.config(text='收起工具')
left(button(controls,'时间线',timeline,True));left(button(controls,'本机复盘',lambda:os.startfile(LOG)))
left(button(controls,'双场复盘',lambda:os.startfile(LOG/'双场复盘'/'复盘.html')))
voicebutton=left(button(controls,'',tts));voicebutton.config(textvariable=voicetxt,fg=Y,width=9);more=left(button(controls,'更多',toolshelf))
recovery_text=sv('战报自启 ✓')
left(button(controls,'',toggle_reopen)).config(textvariable=recovery_text,fg=G)
label(controls,textvariable=info,fg=M,size=8,anchor='e',wraplength=278).pack(side='right',padx=4)
editor=frame(body);a=bar(editor)
left(button(a,'−',lambda:alter(-1)));left(button(a,'＋',lambda:alter(1)))
e=left(button(a,'',setmode));e.config(textvariable=followtext)
left(button(a,'换窗口',windows));e=left(button(a,'',review));e.config(textvariable=counter)
left(button(a,'新局',reset));left(button(a,'R13 复盘',recap));left(label(a,textvariable=autotext,fg=Y,size=8))
a=bar(editor);left(button(a,'校准',calibrate,True))
value=left(tk.Entry(a,width=10,font=('Microsoft YaHei UI',11)))
for k in ['伤害','回血','加怒','减怒','倒地','复活']:left(button(a,k,lambda k=k:submit(k)))
a=bar(editor)
for k in ['用药','可能免药','出宠','孩子']:left(button(a,k,lambda k=k:submit(k)))
for k,cmd in [('特技',record),('阵技',lambda:record(True)),('撤销',undo)]:left(button(a,k,cmd))
foot=bar(body)
root.minsize(min(1020,root.winfo_screenwidth()-38),1)
def copy_calls():
    if not cached_team or stale or time.monotonic()-last_frame>=6 or not active or not following:
        info.set('当前没有可复制的实时口令');return
    draw_allies()
    draw_allies()
    if not cached_team:return
    text=team_text(s,cached_team[1],pin)
    if text:
        root.clipboard_clear();root.clipboard_append(text)
        info.set('已复制'+('全队' if pin is None else f'我{pin+1}')+'口令 · 未发送')

def diagnostics():
    w=pop('运行自检 · 本机状态')
    titlebar=bar(w)
    left(label(titlebar,'读屏与存档',G,bold=True))
    left(label(titlebar,'每秒更新  ·  仅本机',M,size=9))
    fields=[]
    for name in ('画面','战报','完整性','识别队列','后台任务','本地存档','语音'):
        line=bar(w)
        left(label(line,name,M,width=10,anchor='w'))
        fields.append(left(label(line,'',F,D,9,anchor='w',width=52,wraplength=475,justify='left')))
    left(button(bar(w),'打开本机目录',lambda:os.startfile(LOG)))
    def tick():
        if not w.winfo_exists():return
        missing=s.get('missingRounds',[])
        workers=globals().get('supervisor')
        status='  '.join(k+'重启'+str(v)+'次' for k,v in workers.failures.items()) if workers else ''
        data=[server.get()+'  '+(f'距上次有效帧 {time.monotonic()-last_frame:.1f} 秒' if active and last_frame else '等待战斗'),
              logstate.get()+'  '+recovery_text.get(),
              '缺轮 '+(','.join(map(str,missing[-8:])) or '未发现')+f"   漏帧 {s.get('reportDropped',0)}   补记 {s.get('reportRecovered',0)+s.get('nameRecovered',0)}",
              f"待读取 {results.qsize()}   待归属药 {len(s.get('unassignedMeds',[]))}",
              status or '未记录到后台任务重启',
              journal.failure or journal.notice or f'已完成 {journal.commits} 次写入  ·  自动保留备份',
              linktext.get()+'  '+listen.get()]
        for field,text in zip(fields,data):field.config(text=text)
        w.after(1000,tick)
    tick()
    return w

def heartbeat():
    global stale,active,previous
    try:
        age=time.monotonic()-last_frame
        if active and following and age>=6 and not stale:
            stale=True;previous=None;paint()
        lag=max(0,time.time()-s['lastReportTs']) if s.get('lastReportTs') else None
        strip.update(s,active,following,age,lag,journal,results.qsize(),cached_team[1] if cached_team else None)
        try:
            advisor.tick(s,session,last_h,active and following and not stale and age<6,cached_team,pin,store)
        except Exception:
            advisor.enabled=False
            advisor.live.clear('分析暂停')
            advisor.render(pin)
            info.set('模型分析已暂停，检查模型设置 · 本地指挥继续')
            error()
        copy_btn.config(state='normal' if cached_team and active and following and not stale else 'disabled')
    finally:
        if running:root.after(500,heartbeat)

def shortcut(e):
    if e.widget.winfo_toplevel()!=root or e.widget.winfo_class() in ('Entry','TEntry','TCombobox','Text') or e.state&0x0c:return
    if e.keysym=='F2':mini()
    elif e.keysym=='F3':blood_history()
    elif e.keysym in ('0','1','2','3','4','5') and cached_team:
        focus_member(int(e.keysym)-1 if e.keysym!='0' else None)
    else:return
    return 'break'
root.bind('<KeyPress>',shortcut)
root.after(100,heartbeat)

def route():
    try:
        linktext.set('YY · 口令已开' if voice and yy_ready() else '仅本机' if voice else '已静音')
        signal=(LOG/'旁听状态.txt')
        listen.set('YY 旁听中' if signal.exists() and time.time()-signal.stat().st_mtime<12 and '仅 YY' in signal.read_text(encoding='utf8') else '旁听未连接')
    except:linktext.set('YY 未连接')
    root.after(5000,route)
route()
paint();root.protocol('WM_DELETE_WINDOW',close);root.update_idletasks()
root.geometry('-24+36')
supervisor=Supervisor(lambda:running,error)
for worker_name,job in [('语音',speaker),('血条',healing_worker),('录像',replay_watch),('画面',scanner),('战报',report_worker),('姓名',identities_worker)]:
    supervisor.launch(worker_name,job)
if not (LOG/'播报.log').exists() or time.time()-(LOG/'播报.log').stat().st_mtime>7200:speak('指挥席就绪。请保持跟队，自动战斗快用完时我会提醒。')
if '--minimized' in sys.argv:root.iconify()
root.after(400,poll);root.mainloop()
