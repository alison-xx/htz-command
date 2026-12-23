import sys,time,re,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'.study'/'yydeps'))
import win32gui,win32process
from proctap import ProcessAudioCapture
from 研读 import asr
import numpy as np
def resample_poly(a,u,d):return a[:len(a)//3*3].reshape(-1,3).mean(axis=1)
room=(ROOT/'YY.local.txt').read_text('utf-8-sig').strip() if (ROOT/'YY.local.txt').exists() else ''
out=ROOT/'对局';log=out/'旁听状态.txt';notes=out/('旁听-'+time.strftime('%Y%m%d-%H%M%S')+'.jsonl')
def state(t):log.write_text(time.strftime('%H:%M:%S ')+t,encoding='utf8')
def run():
 if not room:return
 w=win32gui.FindWindow(None,room)
 if not w:return
 pid=win32process.GetWindowThreadProcessId(w)[1];rec=asr()
 c=ProcessAudioCapture(pid);c.start();state('YY 旁听已启动')
 t0=time.monotonic();samples=[];n=0;start=t0;heard=0;last=time.monotonic();report=t0
 seenfight=False;end=None
 try:
  while time.monotonic()-t0<5400 and win32gui.FindWindow(None,room)==w and not (out/'停止旁听.txt').exists():
   raw=c.read(timeout=.25);now=time.monotonic()
   if raw:
    v=np.frombuffer(raw,dtype='<f4').reshape(-1,2).mean(axis=1)
    if not np.all(np.isfinite(v)):continue
    v=np.clip(v,-1,1)
    if np.abs(v).max()>.003:last=now
    if samples or now-last<.6:samples.append(v);n+=len(v)
   if now-report>3:
    state('仅 YY 播放端 · %d 条战术片段 · 最近有声 %d 秒前'%(heard,now-last));report=now
    try:
     p=json.loads((out/'当前.json').read_text(encoding='utf8'))
     if p.get('schools') and p.get('rd',0)>=2:seenfight=True
     if seenfight and not p.get('schools'):break
    except Exception:pass
   if not samples or (n<48000*5.2 and now-last<.52 and now-start<7):continue
   a=np.concatenate(samples);samples=[];n=0;start=now
   if len(a)<10500 or np.max(np.abs(a))<.005:continue
   a=resample_poly(a,1,3).astype('float32');a*=min(5,.92/max(.01,np.abs(a).max()))
   stream=rec.create_stream();stream.accept_waveform(16000,a);rec.decode_stream(stream);text=stream.result.text
   if not re.search('听到|听见|测试|声音|有声|收[到到]|能听|回合|封|拉|速|输出|打|杀|救|解|卡|怒|清|控|宠|宝宝|法|阵|守|血|蓝|药|倒|开|防|点|保|孩子|群|龙|宫|王|物理|盘丝|方寸|普陀|五庄|武装|天策|地府|灵月|明月|止戈|罗汉|喝酒|灵动|魔免|特技|加伤|虎头|变身|辅助|扫|集火|出手|出个|涅槃|破甲|佛门|四海|无名|万兽|鬼谷|减|压|补|飞机|笑|龟|扫|撤|转|灵敏',text):continue
   if re.search(r'1[3-9]\d{9}|密码|手机号|微信号|验证码|银行卡',text):continue
   try:
    s=json.loads((out/'当前.json').read_text(encoding='utf8'));rd=s['rd'] if s.get('schools') else None
   except:rd=None
   with notes.open('a',encoding='utf8') as f:f.write(json.dumps(dict(t=time.strftime('%H:%M:%S'),rd=rd,txt=text),ensure_ascii=False)+'\n')
   heard+=1
 finally:
  c.stop();state('旁听结束，共 %d 条战术片段'%heard)
if __name__=='__main__':run()
