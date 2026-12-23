"""本机公开解说索引，音频仅流式转写。中止后可继续。"""
from 研读 import CACHE,ROOT,info,asr,process,base
import csv,json,ctypes,re,time,sys,collections
folder=ROOT/'对局'/'实战研究';folder.mkdir(exist_ok=True)
path=CACHE/'服战索引.json'
def match(t):
    return re.search('神武|幻唐志|有树解说',t) and re.search('服战|神武之战|幻唐之战',t) and not re.search('手游|梦幻西游|逍遥外传|赛季服|帮战|怀旧服|私服|全明星|跨服战场|跨服战队',t)
def load():
    primary=json.loads((CACHE/'more.json').read_text(encoding='utf8'))
    pool={b:d for b,d in primary.items() if match(d['title'])}
    if path.exists():pool.update(json.loads(path.read_text(encoding='utf8')))
    return pool
topics={'控怒':'减怒|控怒|喝酒|笑里|愤怒|绵里|留怒|怒气','法防':'罗汉|天地护法|魔反|法术反制','复起':'卡拉|拉人|守尸|复活|九转|拉起来|拉起|枯木','点杀':'点杀|点死|集火|补刀|杀人','争速':'一速|卡速|尾速|配速|抢速','续航':'药格|药品|没药|出孩子|没宠|断宠|补宠|清宠|清宝宝','复盘':'失误|关键|转折|逆转|翻盘|错误'}
def chapter(d):
    if match(d['title']):
        if '高光时刻' in d['title']:return '集锦'
        if '装备' in d['title']:return '装备'
        if '解说' not in d['title']:return '视角待核'
        return '服战'
    if '150' in d['title'] and re.search('排位|跨服|擂台',d['title']) and not re.search('手游|赛季服|逍遥外传',d['title']):return '跨服' if re.search('跨服|擂台',d['title']) else '排位'
def jump(b,t):
    p=CACHE/(b+'.pages.json')
    url=base+b+'/'
    if p.exists():
        for v in json.loads(p.read_text(encoding='utf8')):
            if t<v['duration']:return url+'?p='+str(v['page'])+'&t='+str(t)
            t-=v['duration']
        return url
    return url+'?t='+str(t)
def export(pool):
    primary=json.loads((CACHE/'more.json').read_text(encoding='utf8'))
    counts=collections.Counter();rows=[];clips=[]
    for b,d in {**primary,**pool}.items():
        typ=chapter(d)
        if not typ:continue
        text=CACHE/(b+'.txt');links=[];url=base+b+'/'
        marks=collections.defaultdict(list);lines=[]
        if text.exists():
            lines=text.read_text(encoding='utf8').splitlines()
            for l in lines:
                if '\t' not in l:continue
                t,s=l.split('\t',1)
                if not t.isdigit():continue
                tags=[key for key,reg in topics.items() if re.search(reg,s)]
                if tags:
                    clips.append([typ,d['title'],int(t),'、'.join(tags),jump(b,int(t))])
                    for key in tags:marks[key].append((len(tags),int(t)))
        status='已转写' if lines else d.get('status','未转写')
        counts[typ,status]+=1
        for key in topics:
            links.append(jump(b,max(marks[key])[1]) if marks[key] else '')
        rows.append([typ,status,d['title'],d.get('author',''),d['duration'],len(lines),url,*links])
    for name,header,items in [('赛事目录',['分类','转写状态','视频','作者','标称秒数','转写段数','原片',*topics],rows),('战术时间轴',['分类','视频','秒数','转写关键词候选','片段'],clips)]:
        dest=folder/(name+'.csv')
        tmp=dest.with_suffix('.tmp')
        with tmp.open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f);w.writerow(header)
            for row in items:w.writerow(["'"+v if isinstance(v,str) and v.startswith(('=','-','+','@')) else v for v in row])
        try:tmp.replace(dest)
        except PermissionError:tmp.replace(dest.with_name(name+'-更新.csv'))
    print(counts,len(clips),flush=True)
def save(pool):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(pool,ensure_ascii=False),encoding='utf8');tmp.replace(path)
if __name__=='__main__':
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(),0x4000)
    pool=load()
    if '--index' not in sys.argv:
        fails=0
        for b in list(pool):
            if (ROOT/'暂停研读.txt').exists():break
            if pool[b].get('scanned'):continue
            try:
                meta,other=info(b);pool[b]=dict(meta,scanned=True)
                for x in other:
                    if match(x['title']):pool.setdefault(x['bvid'],x)
                save(pool);fails=0
            except Exception as exc:
                fails+=1
                if getattr(getattr(exc,'response',None),'status_code',0) in (412,429) or fails>=3:break
            time.sleep(1)
        export(pool)
        rec=None;fails=0
        for b in sorted(pool,key=lambda b:('决赛' not in pool[b]['title'],'150' not in pool[b]['title'])):
            if (ROOT/'暂停研读.txt').exists():break
            if (CACHE/(b+'.txt')).exists():continue
            try:
                if rec is None:rec=asr()
                process(b,rec);fails=0;pool[b].pop('status',None)
            except Exception as exc:
                fails+=1;pool[b]['status']='未完成 '+type(exc).__name__
                if getattr(getattr(exc,'response',None),'status_code',0) in (412,429) or fails>=3:break
            save(pool);export(pool);time.sleep(2)
    save(pool);export(pool)
