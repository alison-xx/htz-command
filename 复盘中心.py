"""独立只读快照。历史按回合末重算，不触碰直播状态和语音队列。"""
from copy import deepcopy
import tkinter as tk
from tkinter import ttk
from 战术账本 import ledger, ordered_events, describe, fmt
from 面板估算 import panel_estimate
from 分位指挥 import assignments, roles
from 运行保障 import decode


def at_round(source, rd):
    if rd not in range(source.get('start',1), source['rd']+1):
        raise ValueError('超出存档范围')
    state = deepcopy(source)
    state['rd'] = rd
    for team in [state, state.get('ours')]:
        if not team:continue
        team['rd'] = rd
        team['events'] = [e for e in team['events'] if e['r']<=rd]
        if team is state and 'schools' in team:
            team['names'] = roles(team, rd)
    for key in ('shiftReadings','rageSamples','barHistory','unassignedMeds'):
        state[key] = [e for e in state.get(key,[]) if e.get('endRound',e['r'])<=rd]
    for key in ('shift','calls','positionCalls','firstPositionCalls','modelCalls','yyRounds','portrait'):
        state[key] = {k:v for k,v in state.get(key,{}).items() if int(k)<=rd}
    if rd < source['rd']:
        gap = state.get('logGap',0)
        state['logGap'] = max([n for n in state.get('missingRounds',[]) if n<=rd]+[gap if gap<=rd else 0])
        state['partial'] = rd in state.get('missingRounds',[]) or (gap>rd and not state.get('missingRounds'))
    return state


def turn_data(source, rd):
    state = at_round(source,rd)
    rows,_ = ledger(state)
    enemy = []
    for i,row in enumerate(rows):
        loss,heal=row['rounds'].get(rd,(0,0))
        hp,rage = panel_estimate(state,i,row)
        name=state.get('actors',{}).get(str(i),'')
        enemy.append((f"{i+1}  {state['names'][i]} {name}",loss,heal,loss-heal,row['net'],hp,rage,fmt(row['med'])))
    calls=state['positionCalls'].get(str(rd))
    derived = not calls
    if not calls and 'ours' in state:calls=assignments(state,rows)
    log=[]
    for side,team in [('敌',state),('我',state.get('ours'))]:
        if team:
            for e in ordered_events(team):
                if e['r']==rd and e.get('note') not in ('自动先验','中途接入，高低界'):
                    log.append((e.get('ts') or 0,side,e['k'],describe(team,e),e.get('via','')))
    log.sort(key=lambda item:item[0])
    return state,enemy,calls,derived,log


def replay(parent,folder,live):
    sources=[]
    if live.get('schools'):sources.append(('当前快照 · '+live['created'],deepcopy(live)))
    for path in sorted(folder.glob('20*-*.json'), reverse=True):
        sources.append((path.stem,path))
    if not sources:
        from tkinter import messagebox
        messagebox.showinfo('逐轮复盘','尚无五人对局。识别到双方后可查看当前快照。',parent=parent)
        return
    w=tk.Toplevel(parent)
    w.title('指挥席  /  逐轮复盘 · 只读')
    w.transient(parent)
    w.attributes('-topmost',True)
    bg='#0c1521';panel='#162536';mint='#5de4c6';fg='#e9f2fa';muted='#a4bbd0';gold='#ffd178'
    w.configure(bg=bg)
    w.geometry(f"{min(980,w.winfo_screenwidth()-50)}x{min(715,w.winfo_screenheight()-95)}+24+38")
    font='Microsoft YaHei UI'
    def row():
        box=tk.Frame(w,bg=bg)
        box.pack(fill='x',padx=14,pady=4)
        return box
    def button(box,text,cb):
        b=tk.Button(box,text=text,bg=panel,fg=fg,relief='flat',bd=0,padx=10,pady=4,cursor='hand2',command=cb)
        b.pack(side='left',padx=2)
        return b
    def title(box,text,color):
        x=tk.Label(box,text=text,bg=bg,fg=color,font=(font,10,'bold'),anchor='w')
        x.pack(side='left',padx=6)
        return x
    tools=row()
    title(tools,'逐轮复盘',mint)
    picks=ttk.Combobox(tools,state='readonly',values=[x[0] for x in sources],width=32)
    picks.pack(side='left',padx=6);picks.current(0)
    button(tools,'‹ 上轮',lambda:step(-1))
    counter=title(tools,'',gold)
    button(tools,'下轮 ›',lambda:step(1))
    title(tools,'只读 · 不播报',muted)
    scale=tk.Scale(w,orient='horizontal',bg=bg,fg=fg,troughcolor=panel,activebackground=mint,showvalue=False,
                   highlightthickness=0,borderwidth=0,width=9,sliderlength=22)
    scale.pack(fill='x',padx=15)
    note=title(row(),'',gold)
    grid=row()
    cells=[]
    for i in range(6):
        line=[]
        for j,caption in enumerate(('敌方站位','受伤','实回','净扣','累计','估算气血','估怒','药格')):
            grid.columnconfigure(j,weight=3 if j==0 else 1)
            cell=tk.Label(grid,text=caption if not i else '',bg=panel if i%2 else bg,
                          fg=muted if not i else fg,anchor='w' if not j else 'center',pady=3,font=(font,9))
            cell.grid(row=i,column=j,sticky='ew')
            line.append(cell)
        cells.append(line)
    opts=row()
    mode=tk.StringVar(value='分工')
    buttons={}
    for text in ('分工','全部动作','倒地与用药','特技与阵技','YY 转写'):
        buttons[text]=button(opts,text,lambda t=text:select(t))
    box=tk.Frame(w,bg=panel);box.pack(fill='both',expand=True,padx=15,pady=(4,14))
    scroll=ttk.Scrollbar(box);scroll.pack(side='right',fill='y')
    body=tk.Text(box,bg=panel,fg=fg,relief='flat',font=(font,10),wrap='word',padx=12,pady=8,
                 spacing3=5,yscrollcommand=scroll.set,highlightthickness=0)
    body.pack(fill='both',expand=True);scroll.config(command=body.yview)
    for tag,color in [('title',mint),('info',muted),('warn',gold)]:body.tag_config(tag,foreground=color)
    source=result=None
    def select(t):
        mode.set(t)
        for k,b in buttons.items():b.config(bg=mint if k==t else panel,fg=bg if k==t else fg)
        body.config(state='normal');body.delete('1.0','end')
        def put(text,tag=''):body.insert('end',text+'\n',tag)
        if result:
            s,_,calls,derived,log=result;rd=str(s['rd'])
            if t=='分工':
                put('当时口令   '+s['calls'].get(rd,'未保存'),'warn')
                if calls:
                    put(('按本轮末重算   ' if derived else '本轮保存的分工   ')+calls['goal'],'title')
                    put(calls.get('why',''),'info')
                    for x in calls['actions']:
                        put(x['title']+'    '+x['act']+'    /    '+x.get('petType','宠物')+'  '+x.get('pet','未记录'))
                model=s.get('modelCalls',{}).get(rd)
                if model:
                    put(f"{model['provider']}  ·  回合内建议  ·  {model['seconds']} 秒   "+model['goal'],'title')
                    put(model['why']+'  ·  '+model['backup'],'info')
                    for i in range(1,6):put(f'我{i}  '+model[f'slot{i}'])
            elif t=='YY 转写':
                for msg in s['yyRounds'].get(rd,[]):put(msg)
            else:
                for _,side,k,line,via in log:
                    if t=='倒地与用药' and k not in ('用药','倒地','复活','回血','拉起待核','宠离场'):continue
                    if t=='特技与阵技' and k not in ('特技','阵技','加怒','减怒'):continue
                    put(side+'  '+line+'  '+via,'warn' if k in ('倒地','拉起待核') else 'title' if side=='我' else '')
                if t=='倒地与用药':
                    for q in s['unassignedMeds']:
                        if q['r']==s['rd']:put('未扣格  '+q['by']+' '+q['drug'],'warn')
        if not body.get('1.0','end').strip():put('此页没有已确认的记录。','info')
        body.config(state='disabled')
    def refresh(value=None):
        nonlocal result
        if source is None:return
        rd=int(value or scale.get())
        try:
            result=turn_data(source,rd)
            s,enemy,_,_,log=result
            counter.config(text=f"R{rd} / {source['rd']}")
            caution='战报有缺，数值仅供参考' if s.get('partial') or s.get('logGap') else '按存档事件重算'
            note.config(text=f"{s['created'].replace('T',' ')}     {caution}     本轮记录 {len(log)} 条")
            for i,values in enumerate(enemy,1):
                for j,v in enumerate(values):
                    color=gold if j==6 else mint if j==5 else '#ff9686' if j==3 and v>0 else mint if j==3 and v<0 else fg
                    cells[i][j].config(text=str(v),fg=color)
            select(mode.get())
        except (KeyError,TypeError,IndexError,ValueError,AttributeError):
            invalid()
    def invalid():
        nonlocal source,result
        source=result=None
        note.config(text='存档和当前版本不兼容，请选择其他对局。')
        counter.config(text='—')
        for line in cells[1:]:
            for c in line:c.config(text='—')
        select(mode.get())
    def step(n):
        if source:scale.set(max(source.get('start',1),min(source['rd'],scale.get()+n)))
    def load(event=None):
        nonlocal source
        data=sources[picks.current()][1]
        try:
            source=data if isinstance(data,dict) else decode(data.read_bytes())
            scale.config(from_=source.get('start',1),to=source['rd'])
            scale.set(source['rd']);refresh()
        except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError):invalid()
    picks.bind('<<ComboboxSelected>>',load)
    scale.config(command=refresh)
    w.bind('<Left>',lambda e:step(-1));w.bind('<Right>',lambda e:step(1))
    w.bind('<Escape>',lambda e:w.destroy())
    load()
    return w
