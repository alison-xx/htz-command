"""只用已取得的目录。不会调用付费接口。不保存远端音视频。"""
from 有树投稿 import videos
from 研读 import CACHE,ROOT,asr,process
from 服战研读 import topics,jump,folder
import time,ctypes,re,datetime,json,collections,os,sys
library=CACHE/'youshu'/'segments'
library.mkdir(exist_ok=True)
def grade(t):
    if re.search('手游|逍遥外传|赛季服',t):return '其他版本'
    if '150' in t and re.search('跨服|擂台|排位',t):return '150跨服' if re.search('跨服|擂台',t) else '150排位'
    if re.search('服战|神武之战|幻唐之战',t):return '服战'
    if re.search('愤怒|怒气|气血|回血|控怒|复活|教学|指挥|点杀|复盘',t):return '机制与复盘'
    if '150' in t:return '150其他'
    if re.search('排位|跨服|擂台|巅峰|全明星|天选',t):return '其他赛事'
    return '其他投稿'
def rank(d):
    return (['150跨服','150排位','服战','机制与复盘','150其他','其他赛事','其他投稿','其他版本'].index(grade(d['title'])),-d['pubdate'])
tags=topics|{'反制':'魔免|魔反|法术反制|物理免疫','治疗':'回春|抬血|加血|治疗量|点灯|奶量|回血','资源':'药格|没药|药品|补宠|断宠|没宠|没孩子|最后一只'}
# 相邻两个窗口只生成供复核的场景，不直接推断胜负或怒气。
cases={
 '残血送怒':('点杀|点死|集火|补刀','没死|没杀|没点掉|没点死|点杀失败|送.*怒|送.*罗汉'),
 '控怒断防':('笑里|减怒|控怒|愤怒|喝酒|绵里','罗汉|护法|法防|慈航'),
 '复起抢出手':('卡拉|拉起|拉人|复活|九转|枯木','出手|补刀|守尸|尾速|卡速|愤怒'),
 '守尸转清宠':('守尸|拉人|拉起|守住','清宠|血宠|清宝宝|卡速|救人宠'),
 '变速争先':('加速|减速|变速|速度卡|鸟阵|迟钝','一速|尾速|卡速|抢速|先手'),
 '反制窗口':('法术反制|魔免|魔反','双法|法师|天火|魔王|龙宫|魔天宫'),
 '断宠与药耗':('没药|药品|药格|吃药|喂药','断宠|出宠|没宠|没宝宝|清宠|血宠'),
}
def extract(b,d):
    f=CACHE/(b+'.txt');out=library/(b+'.json')
    if not f.exists():return {}
    if out.exists() and out.stat().st_mtime>=max(f.stat().st_mtime,os.path.getmtime(__file__)):return json.loads(out.read_text('utf8'))
    clips=[];length=0;last=-1;prev='';prev_t=-1;seen={}
    for l in f.read_text('utf8').splitlines():
        t,sep,txt=l.partition('\t')
        if not sep or not t.isdigit():continue
        prev_t=last;last=int(t);length+=1
        hit=[k for k,v in tags.items() if re.search(v,txt)]
        if hit:clips.append([last,hit])
        for name,(a,c) in cases.items():
            ctx=prev+txt
            if last-seen.get(name,-100)>=48 and re.search(a,ctx) and re.search(c,ctx):
                clips.append([last if re.search(a,txt) and re.search(c,txt) else max(0,prev_t),[name]])
                seen[name]=last
        prev=txt
    a=dict(windows=length,complete=length>0 and last+29>=d['duration'],clips=clips)
    out.with_suffix('.tmp').write_text(json.dumps(a,ensure_ascii=False),encoding='utf8')
    out.with_suffix('.tmp').replace(out)
    return a
def runner():
    # 两条独立音轨并行，各自使用独立识别器。同一个 BV 只能领取一次。
    import concurrent.futures,threading,msvcrt
    control=(library/'worker.lock').open('a+b')
    control.seek(0)
    try:msvcrt.locking(control.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:
        print('已有任务运行');return
    kernel=ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype=ctypes.c_void_p
    kernel.SetPriorityClass(ctypes.c_void_p(kernel.GetCurrentProcess()),0x4000)
    pool=videos();visited=set()
    queue=[b for b in sorted(pool,key=lambda b:rank(pool[b])) if not (CACHE/(b+'.txt')).exists()]
    if '--wars' in sys.argv:queue=[b for b in queue if grade(pool[b]['title'])=='服战']
    print('本次队列',len(queue),flush=True)
    lock=threading.Lock();stop=threading.Event();n=0;failed=[]
    def handle():
        nonlocal n
        rec=asr();fails=0
        while not stop.is_set() and not (ROOT/'暂停研读.txt').exists():
            with lock:
                if not queue:break
                b=queue.pop(0)
                print(time.strftime('%m-%d %H:%M:%S'),len(queue)+1,b,grade(pool[b]['title']),flush=True)
            try:
                process(b,rec);extract(b,pool[b]);fails=0
            except Exception as e:
                status=getattr(getattr(e,'response',None),'status_code',0)
                print('未完成',b,type(e).__name__,status,flush=True)
                fails+=1;failed.append(b)
                if status in (412,429,403) or str(e) in ('-412','-429','-403'):stop.set();break
                if str(e) in ('audio clock gap','audio clock incomplete','unusable clock'):fails=0
                if fails>=3:stop.set();break
                stop.wait(10);continue
            with lock:
                n+=1
                if n%5==1:
                    try:
                        import 有树索引
                        有树索引.build()
                    except Exception as e:print('导出待更新',type(e).__name__,flush=True)
            stop.wait(3)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        a=executor.submit(handle);time.sleep(5);b=executor.submit(handle);a.result();b.result()
    print('本次完成',n,'未完成',failed,'剩余',len(queue),flush=True)
    import 有树索引
    有树索引.build()
if __name__=='__main__':runner()
