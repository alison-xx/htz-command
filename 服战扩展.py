"""补查第一轮新片的公开关联页，不重复处理已在主目录的场次。"""
from 服战研读 import *
extra=CACHE/'服战补充.json'
def readmore():
    return json.loads(extra.read_text('utf8')) if extra.exists() else {}
def write_more(pool):
    tmp=extra.with_suffix('.tmp');tmp.write_text(json.dumps(pool,ensure_ascii=False),encoding='utf8');tmp.replace(extra)
def expand():
    primary=load();pool=readmore()
    fails=0
    for b,d in primary.items():
        if (ROOT/'暂停研读.txt').exists():return
        if d.get('scanned'):continue
        try:
            m,other=info(b)
            for x in other:
                if match(x['title']) and x['bvid'] not in primary:pool.setdefault(x['bvid'],x)
            write_more(pool);fails=0
        except Exception as e:
            fails+=1
            if getattr(getattr(e,'response',None),'status_code',0) in (412,429) or fails>=3:return
        time.sleep(2)
    print('supplement',len(pool),flush=True)
    rec=None
    for b,d in sorted(pool.items(),key=lambda a:('解说' not in a[1]['title'],'150' not in a[1]['title'],a[1]['duration'])):
        if (ROOT/'暂停研读.txt').exists():break
        if (CACHE/(b+'.txt')).exists():continue
        try:
            if rec is None:rec=asr()
            process(b,rec);fails=0;d.pop('status',None)
        except Exception as e:
            fails+=1;d['status']='未完成 '+type(e).__name__
            if getattr(getattr(e,'response',None),'status_code',0) in (412,429) or fails>=3:break
        write_more(pool);time.sleep(2)
    write_more(pool)
if __name__=='__main__':
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(),0x4000)
    expand()
