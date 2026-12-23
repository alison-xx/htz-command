"""供主面板与本机自检共用的战况摘要。"""
import tkinter as tk
from 战术账本 import recent_gap

BG='#0b1320'
CARD='#162539'
TEXT='#f0f6ff'
DIM='#a5bad0'
MINT='#61e5c2'
GOLD='#ffd27a'
RED='#ff938c'
BLUE='#89cbff'
SELECTED='#1c4052'


def cues(s, rows, jobs, bars=None):
    """摘要只显示可核对的触发条件，不以累计净扣判定己方濒死。"""
    out=[]
    for i,row in enumerate(rows):
        if row['pendingRaise']:out.append(('敌%d 待起'%(i+1),GOLD))
        elif row['down']:out.append(('敌%d 倒地'%(i+1),RED))
    low=sorted((v,i+1) for i,v in enumerate(bars or []) if v is not None and 0<v<=35)
    if low:out.insert(0,('我%d 低血 %d%%'%(low[0][1],low[0][0]),RED))
    if jobs:
        for i,j in enumerate(jobs['actions']):
            if 'petDrug' in j:
                out.append((f"{i+1}宠 → 我{j['petTarget']+1}  "+j['petDrug']+'待核',GOLD))
    return out


def team_text(state, jobs, pin=None):
    if not jobs:return ''
    out=[f"R{state['rd']}  "+jobs['goal']]
    for i,j in enumerate(jobs['actions']):
        if pin is None or pin==i:
            out.append(j['title']+'  '+j['act']+'  /  '+j['petType']+' '+j['pet'])
    return '\n'.join(out)


class Strip:
    def __init__(self, parent, callback):
        self.frame=tk.Frame(parent,bg=BG)
        self.frame.pack(fill='x',padx=10,pady=(2,4))
        self.fields=[]
        for j,weight in enumerate((4,3,3,3)):
            self.frame.columnconfigure(j,weight=weight,uniform='status')
            cell=tk.Label(self.frame,bg=CARD,fg=DIM,font=('Microsoft YaHei UI',9),anchor='w',
                          cursor='hand2',padx=8,pady=4,width=1)
            cell.grid(row=0,column=j,sticky='ew',padx=(0,3))
            cell.bind('<Button-1>',lambda e:callback())
            self.fields.append(cell)

    def update(self,state,active,following,age,report_age,journal,queue_size,jobs):
        if not following:status='手记模式',GOLD
        elif not active:status='等待读取战斗',DIM
        elif age>=6:status='画面过期 · 暂停派令',RED
        elif state.get('partial') or recent_gap(state):status='战报有缺 · 核实后行动',GOLD
        elif not state.get('schools'):status='正在确认站位',GOLD
        elif report_age is None:status='等待首条战报',GOLD
        elif report_age>=15:status=f'正文已静止 {int(report_age)} 秒',GOLD
        else:status=f'战报更新于 {int(report_age)} 秒前'+(f" · R{state['logGap']} 漏" if state.get('logGap') else ''),MINT
        names=[len(t.get('actors',{})) for t in (state,state.get('ours',{}))]
        roster=('认人  敌 %d/5   我 %d/5'%tuple(names),MINT if names==[5,5] else DIM) if active else ('识别   双方各 5 人',DIM)
        done=sum(x['tag']=='已动' for x in jobs['actions']) if jobs else 0
        measure=(f'已见行动   {done}/5',BLUE) if active else ('人物与宠物分派',DIM)
        if queue_size>15:measure=(f'待读取   {queue_size} 条',GOLD)
        if journal.failure:save='存档失败 · 重试中',RED
        elif journal.notice:save=journal.notice,GOLD
        elif journal.pending is not None:save='保存中',DIM
        else:save='本机存档正常',MINT
        for field,(text,color) in zip(self.fields,(status,roster,measure,save)):
            field.config(text=text,fg=color)
