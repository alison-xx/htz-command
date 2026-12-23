"""独立于截图、语音和战报线程的战术建议。只传结构化站位数据。"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import queue
import time
import http.client
from pathlib import Path

from 分位指挥 import roles
from 战术账本 import ledger, fmt, ordered_events
from 自动战术 import SKILLS, FORMS
from 面板估算 import infer, display

GPT='GPT'
DS='DeepSeek'
MODELS={GPT:('自动','gpt-6.3-astra'),DS:('deepseek-flash','deepseek-v4-pro')}
TARGET='HTZ.CommandBoard/DeepSeek'
SCHOOLS=set('待辨 未知 普陀 无量 佛门 灵月 地府 封五庄 方寸 天魔 盘丝 高速天宫 封天宫 龙宫 魔王 鬼谷 魔天宫 风雷天宫 力五庄 天策 力天宫 万兽 无名 无名谷 力天魔 五庄 天宫'.split())
FIELDS=['goal','why','backup']+['slot'+str(i) for i in range(1,6)]
SCHEMA=dict(type='object',additionalProperties=False,required=FIELDS,
            properties={k:dict(type='string') for k in FIELDS})
PROMPT="""你是幻唐志端游150级常规服5v5战术分析师。只基于提供的数据，不使用工具。
五个站位按数组顺序编号1到5，敌我分开。*表示不可靠，空或—为未知。正净扣是损血，不能据此推定残血。
按双方阵容、近期特技、血怒下界与可见行动，给一个本轮集火或保人方案。
倒地不点杀，待起不重复拉，已动不重复派令。未知怒、装备、速度、封印、宠型和药品不作确定判断。
严格依据敌法系位，只有至少两个确认法系才可说双法。未辨流派不推定输出。优先查守尸、是否要控怒。药仅在给定候选位确认速度和存药后丢，不能随意派药。
只返回单个JSON对象，所有值为中文短句。goal为全队口令不超过26字，why为局面依据不超过38字，backup为转火或救援条件不超过30字。
slot1到slot5各不超过28字，格式为人物动作／宠物动作，用敌几我几明确目标。禁止额外字段、Markdown和解释。
"""

class AdviceError(Exception):
    pass

def credential(value=None):
    import win32cred as c
    if value is not None:
        if not re.fullmatch(r'[a-zA-Z0-9._-]{12,240}',value):
            raise AdviceError('密钥格式有误')
        c.CredWrite(dict(Type=c.CRED_TYPE_GENERIC,TargetName=TARGET,UserName='DeepSeek',
                         CredentialBlob=value,Persist=c.CRED_PERSIST_LOCAL_MACHINE),0)
        return
    try:
        blob=c.CredRead(TARGET,c.CRED_TYPE_GENERIC,0)['CredentialBlob']
        return blob.decode('utf-16-le') if isinstance(blob,bytes) else blob
    except Exception as err:
        if getattr(err,'winerror',None)!=1168:raise AdviceError('Windows 凭据读取失败') from None
        return os.getenv('DEEPSEEK_API_KEY','').strip()

def packet(s,jobs,bars):
    r=s['rd']
    data={'回合':r,'战报有缺':bool(s.get('partial') or s.get('logGap'))}
    for side,team in [('敌',s),('我',s['ours'])]:
        team=dict(team,rd=r)
        rows,forms=ledger(team)
        names=roles(team,r)
        data[side]=[]
        for i,p in enumerate(rows):
            loss,heal=p['rounds'].get(r,(0,0))
            if names[i] in ('五庄','天宫') and team['names'][i] in SCHOOLS and team['names'][i].endswith(names[i]):
                names[i]=team['names'][i]
            unit={'门派':names[i] if names[i] in SCHOOLS else '待辨','本轮净扣':loss-heal,
                  '余药格上界':p['med'][1] if p['med'] else None,'余宠':fmt(p['pet']),'孩子':fmt(p['kid'])}
            if side=='敌':
                q=infer(s,i)
                hp,rage=display(q)
                unit.update(血=hp,怒=rage,状态='待起' if p['pendingRaise'] else '倒地' if p['down'] else '血线冲突' if q['conflict'] else '未见倒地')
                if p['pendingRaise']:unit.update(血=None,怒=None)
            else:
                x=jobs['actions'][i]
                unit.update(血百分比=bars[i] if bars else None,怒=x['rage'],人物=x['tag'],
                            宠=x['petType'],宠指令=x.get('pet',''),目标敌位=x['foe']+1 if x['foe'] is not None else None)
            data[side].append(unit)
        events=[]
        for e in ordered_events(team):
            if e['r']<r-2 or e['k'] not in ('特技','阵技','倒地','复活','出宠','孩子','宠离场','拉起待核','用药'):continue
            name=e.get('label','')
            if name not in SKILLS and name not in FORMS.split('|'):name=''
            events.append([e['r'],e['i']+1,e['k'],name])
        data[side+'近三轮']=events[-15:]
    data['敌法系位']=[i+1 for i,x in enumerate(data['敌']) if x['门派'] in ('魔王','龙宫','鬼谷','魔天宫','风雷天宫')]
    return data

def parse_reply(raw):
    obj=json.loads(raw)
    if not isinstance(obj,dict) or set(obj)!=set(FIELDS):raise AdviceError('返回字段不全')
    for k,v in obj.items():
        if not isinstance(v,str) or not v.strip() or len(v)>86 or re.search(r'[\x00-\x1f]|https?://',v):
            raise AdviceError('返回格式不合要求')
        obj[k]=v.strip()
    return obj

def login_env():
    return {k:v for k,v in os.environ.items() if k.upper() not in ('DEEPSEEK_API_KEY','OPENAI_API_KEY','CODEX_API_KEY')}

def chatgpt_ready():
    exe=shutil.which('codex.exe')
    if not exe:return False
    try:
        result=subprocess.run([exe,'login','status'],env=login_env(),capture_output=True,
                              timeout=5,creationflags=subprocess.CREATE_NO_WINDOW)
        return result.returncode==0 and b'logged in using chatgpt' in (result.stdout+result.stderr).lower()
    except (OSError,subprocess.TimeoutExpired):return False

def codex(model,prompt,cancel,timeout):
    exe=shutil.which('codex.exe')
    if not exe:raise AdviceError('未找到 Codex，请确认已安装并登录')
    with tempfile.TemporaryDirectory(prefix='htz-') as tmp:
        schema=Path(tmp)/'reply.json'
        schema.write_text(json.dumps(SCHEMA),encoding='utf8')
        args=[exe,'exec','--effort','low','--ignore-user-config','--ephemeral','--skip-git-repo-check',
              '--disable','apps','--disable','plugins','--disable','shell_tool','--sandbox','read-only',
              '--output-schema',str(schema)]
        if model!='自动':args+=['--model',model]
        env=login_env()
        with subprocess.Popen(args+['-'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                              cwd=tmp,env=env,creationflags=subprocess.CREATE_NO_WINDOW) as p:
            end=time.monotonic()+timeout
            data=prompt.encode('utf8')
            while True:
                if cancel.is_set() or time.monotonic()>end:
                    p.kill();p.communicate()
                    raise AdviceError('分析超时或已撤销')
                try:
                    out,err=p.communicate(data,timeout=.3)
                    break
                except subprocess.TimeoutExpired:data=None
            if p.returncode:
                reason=err.decode('utf8','ignore').lower()
                if 'usage limit' in reason or 'quota' in reason:raise AdviceError('GPT 额度不足')
                if 'unauthorized' in reason or 'not logged' in reason:raise AdviceError('请重新登录 Codex')
                raise AdviceError('GPT 调用失败，请检查登录、网络或模型')
            return out.decode('utf8')

def deepseek(model,prompt,key,timeout):
    key=key or credential()
    if not key:raise AdviceError('请先设置 DeepSeek 密钥')
    body=dict(model=model,messages=[dict(role='user',content=prompt)],response_format=dict(type='json_object'),
              thinking=dict(type='disabled'),stream=False,max_tokens=650)
    conn=http.client.HTTPSConnection('api.deepseek.com',timeout=timeout)
    try:
        conn.request('POST','/chat/completions',json.dumps(body,ensure_ascii=False).encode('utf8'),
                     {'Authorization':'Bearer '+key,'Content-Type':'application/json'})
        res=conn.getresponse()
        if res.status!=200:
            raise AdviceError({401:'密钥未通过认证',402:'余额不足',429:'请求过频'}.get(res.status,'DeepSeek HTTP '+str(res.status)))
        return json.loads(res.read(65536))['choices'][0]['message']['content']
    finally:conn.close()

def ask(provider,model,data,cancel,key='',timeout=20):
    if provider not in MODELS or model not in MODELS[provider]:raise AdviceError('模型不可用')
    prompt=PROMPT+json.dumps(data,ensure_ascii=False,separators=(',',':'))
    raw=codex(model,prompt,cancel,timeout) if provider==GPT else deepseek(model,prompt,key,timeout)
    return checked(parse_reply(raw),data)


def checked(obj,data):
    if len(data['敌法系位'])<2 and any('双法' in v for v in obj.values()):
        raise AdviceError('阵容判断冲突，沿用本地指令')
    for i,u in enumerate(data['我'],1):
        key='slot'+str(i)
        pieces=re.split('[／/]',obj[key],maxsplit=1)
        act=pieces[0]
        if u['人物'] in ('待起','已动'):act=u['人物']
        pet=u['宠指令']
        # 药物归属、离场和行动以本地证据为准。
        if (len(pieces)==2 and u['宠'] in ('攻宠','法宠') and '已动' not in pet
                and not re.search('药|九转|丹|丸|酒|拉|复活|解封',pieces[1]+pet)):
            pet=pieces[1]
        obj[key]=act+'／'+pet
    for i,u in enumerate(data['敌'],1):
        if u['状态'] in ('倒地','待起') and any(re.search(
                r'(集火|点杀|单攻|封住|跟打|单法)敌'+f'[{i}{"一二三四五"[i-1]}](?!宠)',v) for v in obj.values()):
            raise AdviceError('目标已倒，沿用本地指令')
    return obj

def background(out,token,provider,model,data,cancel,key=''):
    start=time.monotonic()
    try:
        obj=ask(provider,model,data,cancel,key)
        error=''
    except AdviceError as err:obj=None;error=str(err)
    except TimeoutError:obj=None;error='网络超时'
    except (ValueError,KeyError,IndexError,TypeError):obj=None;error='返回内容无法解析'
    except Exception:obj=None;error='连接失败，请检查网络和配置'
    if not cancel.is_set():out.put((token,obj,error,round(time.monotonic()-start,1)))

class Live:
    """只在 UI 线程提交快照与消费结果，后台不接触账本或控件。"""
    def __init__(self):
        self.out=queue.Queue()
        self.cancel=threading.Event()
        self.token=0
        self.round=None
        self.result=None
        self.running=False
        self.note='等待战斗'
        self.seen=None
        self.count=0
        self.stable=0

    def clear(self,note):
        self.cancel.set()
        self.token+=1
        self.result=None
        self.running=False
        self.note=note
        self.seen=None

    def update(self,round_id,signature,provider,model,build,now):
        if self.round!=round_id:
            self.clear('核对本轮战况')
            self.round=round_id
            self.count=0
        if self.seen!=signature:
            self.clear('战况变化，沿用本地' if self.count else '核对本轮战况')
            self.seen=signature
            self.stable=now
        if self.running and now-self.start>=20:
            self.clear('已超时，沿用本地')
            self.seen=signature
        while True:
            try:t,obj,error,seconds=self.out.get_nowait()
            except queue.Empty:break
            if t!=self.token:continue
            self.running=False
            self.note=error or f'{seconds:.1f} 秒'
            self.result=obj
            if obj:return dict(obj,provider=provider,model=model,seconds=seconds)
        if self.running or self.count or now-self.stable<.8:return
        data=build()
        self.count+=1
        self.start=now
        self.running=True
        self.cancel=threading.Event()
        threading.Thread(target=background,args=(self.out,self.token,provider,model,data,self.cancel),daemon=True).start()
