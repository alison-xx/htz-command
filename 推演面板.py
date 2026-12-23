"""战术副席。显示、测试、保存配置都不触发游戏操作和语音。"""
import json
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk

from 临场视图 import BG,CARD,MINT,DIM,TEXT,GOLD,BLUE
from 推演引擎 import chatgpt_ready,Live,credential,packet,background,GPT,DS,MODELS,AdviceError
from 运行保障 import atomic

def settings(path):
    try:
        obj=json.loads(path.read_text('utf-8-sig'))
        p=obj['provider']
        if obj['model'] in MODELS[p]:return p,obj['model'],obj.get('enabled') is True
    except (KeyError,TypeError,OSError,ValueError):pass
    return GPT,'自动',False

def demo():
    return {'回合':1,'敌法系位':[1],'敌':[{'门派':n,'状态':'未见倒地'} for n in ('魔王','五庄','普陀','方寸','天策')],
            '我':[{'门派':n,'人物':'待命','宠':'待辨','宠指令':'在场待核'} for n in ('鬼谷','五庄','普陀','灵月','五庄')]}

class Advisor:
    def __init__(self,root,path,pop,button,label,bar):
        self.live=Live()
        self.path=path
        self.provider,self.model,self.enabled=settings(path)
        self.pop,self.button,self.label,self.bar=pop,button,label,bar
        self.dialog=None
        self.details=None
        row=bar(root)
        self.switch=button(row,'',self.toggle)
        self.switch.pack(side='left')
        button(row,'模型设置',self.setup).pack(side='right',padx=2)
        self.more=button(row,'看分位',self.show)
        self.more.pack(side='right')
        self.line=label(row,'',BLUE,size=9,anchor='w',wraplength=700,justify='left')
        self.line.pack(fill='x',expand=True,padx=6)
        self.render(None)
        if not path.exists():
            # 首次启动不阻塞读屏。登录检测期间的手动选择始终优先。
            detected=queue.Queue()
            def probe():
                detected.put(chatgpt_ready())
            def apply_login():
                if path.exists():return
                try:ok=detected.get_nowait()
                except queue.Empty:root.after(150,apply_login);return
                if self.dialog and self.dialog.winfo_exists():
                    detected.put(ok);root.after(500,apply_login);return
                if ok:
                    self.enabled=True
                    self.render(None)
                else:
                    self.line.config(text='在 Codex 登录 ChatGPT 后自动启用 · 可用模型设置切换服务')
                    root.after(30000,check)
            def check():
                if path.exists():return
                threading.Thread(target=probe,daemon=True).start()
                root.after(150,apply_login)
            check()

    def save(self,provider,model,enabled):
        if provider==DS and enabled and not credential():raise AdviceError('请填入 DeepSeek API Key')
        atomic(self.path,json.dumps(dict(provider=provider,model=model,enabled=enabled)).encode())
        self.provider,self.model,self.enabled=provider,model,enabled
        self.live.clear('等待下轮' if self.live.count else '等待战斗')
        self.render(None)

    def toggle(self):
        try:self.save(self.provider,self.model,not self.enabled)
        except Exception:self.setup()

    def setup(self):
        if self.dialog and self.dialog.winfo_exists():self.dialog.lift();return self.dialog
        w=self.dialog=self.pop('模型设置 · 实时战术分析')
        self.label(w,'每回合自动分析',MINT,bold=True).pack(anchor='w',padx=12,pady=6)
        def choice(name,options,value):
            row=self.bar(w)
            self.label(row,name,DIM,width=12,anchor='w').pack(side='left')
            field=ttk.Combobox(row,values=options,state='readonly',width=30)
            field.set(value);field.pack(side='left',padx=4)
            return field
        provider=choice('服务',list(MODELS),self.provider)
        model=choice('模型',MODELS[self.provider],self.model)
        row=self.bar(w)
        self.label(row,'DeepSeek 密钥',DIM,width=12,anchor='w').pack(side='left')
        secret=tk.Entry(row,show='●',width=32)
        secret.pack(side='left',padx=4)
        desc=self.label(w,'',DIM,size=9,wraplength=430,justify='left')
        desc.pack(anchor='w',padx=12,pady=6)
        enabled=tk.BooleanVar(w,self.enabled)
        tk.Checkbutton(w,text='启用实时分析',variable=enabled,bg=BG,fg=TEXT,selectcolor=CARD,activebackground=BG,activeforeground=MINT).pack(anchor='w',padx=9)
        self.label(w,'每轮最多一次，消耗所选服务额度。仅发送门派、站位、资源与动作摘要。分析不会自动播报或操作游戏。',DIM,size=9,wraplength=420,justify='left').pack(anchor='w',padx=12)
        status=self.label(w,'',GOLD,size=9,wraplength=415)
        status.pack(anchor='w',padx=12,pady=5)
        out=queue.Queue()
        cancel=threading.Event()
        def changed(event=None):
            p=provider.get()
            model.config(values=MODELS[p])
            if event:model.set(MODELS[p][0])
            secret.config(state='normal' if p==DS else 'disabled')
            msg='使用本机 Codex 的 ChatGPT 登录。自动档跟随当前默认 GPT。'
            if p==DS:
                try:msg='已配置，留空沿用。' if credential() else '尚未配置。'
                except Exception:msg='暂时无法读取凭据。'
                msg+='保存到 Windows 凭据管理器。仅请求 api.deepseek.com。'
            desc.config(text=msg);status.config(text='')
        provider.bind('<<ComboboxSelected>>',changed)
        model.bind('<<ComboboxSelected>>',lambda _:status.config(text=''))
        changed()
        def commit():
            try:
                if provider.get()==DS and secret.get().strip():credential(secret.get().strip())
                self.save(provider.get(),model.get(),enabled.get())
            except AdviceError as exc:status.config(text=str(exc));return
            except Exception:status.config(text='保存失败，请检查凭据及本机目录权限');return
            w.destroy()
        def test():
            p,m=provider.get(),model.get()
            key=secret.get().strip() if p==DS else ''
            status.config(text='使用示例阵容测试中…')
            test_btn.config(state='disabled')
            def poll():
                try:_,obj,err,seconds=out.get_nowait()
                except queue.Empty:w.after(250,poll);return
                test_btn.config(state='normal')
                if (provider.get(),model.get())==(p,m):
                    status.config(text=err or f'{p} 已连接 · {seconds} 秒 · '+obj['goal'])
            threading.Thread(target=background,args=(out,0,p,m,demo(),cancel,key),daemon=True).start()
            poll()
        controls=self.bar(w)
        test_btn=self.button(controls,'测试连接',test);test_btn.pack(side='left')
        self.button(controls,'保存设置',commit,True).pack(side='right')
        w.bind('<Destroy>',lambda e:cancel.set() if e.widget==w else None)
        w.bind('<Escape>',lambda _:w.destroy())
        return w

    def show(self):
        if self.details and self.details.winfo_exists():self.details.lift();return
        w=self.details=self.pop('模型分析 · 本轮人宠建议')
        self.rows=[]
        for j in range(8):
            row=self.label(w,'',MINT if j==0 else TEXT if j>=3 else GOLD,CARD if j%2 else BG,
                           size=10,anchor='w',wraplength=590,width=60,justify='left')
            row.pack(fill='x',padx=10,pady=3)
            self.rows.append(row)
        w.bind('<Escape>',lambda _:w.destroy())
        self.render(None)

    def render(self,pin):
        a=self.live
        obj=a.result
        self.switch.config(text=self.provider+('  开' if self.enabled else '  关'),fg=MINT if self.enabled else DIM)
        self.more.config(state='normal' if obj else 'disabled')
        text=a.note if self.enabled else '本地指挥 · 点击左侧开启模型'
        if a.running:text=f'R{a.round[-1]} 分析中 · {int(time.monotonic()-a.start)} 秒，先按本地建议'
        if obj:
            brief=obj['goal'] if pin is None else f'我{pin+1}  '+obj['slot'+str(pin+1)]
            text=f'R{a.round[-1]}  {brief}  ·  '+obj['backup']
        self.line.config(text=text,fg=BLUE if obj or a.running else DIM)
        if self.details and self.details.winfo_exists():
            lines=[text]+['']*7
            if obj:lines=[f'{self.provider}  R{a.round[-1]}  '+obj['goal']+' · '+a.note,'依据  '+obj['why'],'备选  '+obj['backup']]+[f'我{i}  '+obj[f'slot{i}'] for i in range(1,6)]
            for widget,value in zip(self.rows,lines):widget.config(text=value)

    def tick(self,s,session,hw,ready,cached,pin,save):
        a=self.live
        if not self.enabled or not ready or not cached or 'ours' not in s:
            if a.seen is not None:a.clear('等待战况')
        elif s.get('partial') or s.get('logGap') or s.get('reportRound',0)<s['rd']-1:
            a.clear('战报有缺，暂用本地建议')
        elif any(len(t.get('schools',[]))!=5 or '待辨' in t['schools'] for t in (s,s['ours'])):
            a.clear('等待双方门派')
        else:
            key,jobs=cached
            bars=key[1]
            # 同轮血条轻微抖动不重复发请求。行动、血怒、倒地、用药等变化撤销旧答案。
            signature=tuple(tuple(t['schools'])+tuple((e['i'],e['k'],e.get('v'),e.get('label'),str(e.get('values'))) for e in t['events'] if e['r']>=s['rd']-1 and e['k']!='爪印') for t in (s,s['ours']))
            signature+=(tuple((x['tag'],x['foe'],x['rage'],x['pet']) for x in jobs['actions']),
                        tuple(i for i,v in enumerate(bars) if v is not None and 0<v<=35))
            result=a.update((session,hw,s['created'],s['rd']),signature,self.provider,self.model,
                            lambda:packet(s,jobs,bars),time.monotonic())
            if result:
                s.setdefault('modelCalls',{})[str(s['rd'])]=result
                save()
        self.render(pin)
