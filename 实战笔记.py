"""重建本机研究页。只索引已有的本机转写，不联网。"""
import csv,json,re,collections,datetime
from 服战扩展 import readmore,load,folder,CACHE,chapter,jump,topics,export
def build(final=False):
    directory={**load(),**readmore()}
    if final:export(directory)
    primary=json.loads((CACHE/'more.json').read_text(encoding='utf8'))
    rows=[];seen=collections.Counter()
    for b,d in {**primary,**directory}.items():
        category=chapter(d)
        if not category:continue
        f=CACHE/(b+'.txt')
        stamps=collections.defaultdict(list)
        completed=0
        if f.exists():
            for s in f.read_text('utf8').splitlines():
                if '\t' not in s:continue
                start,line=s.split('\t',1)
                if not start.isdigit():continue
                completed+=1
                tags=[k for k,reg in topics.items() if re.search(reg,line)]
                for tag in tags:stamps[tag].append((len(tags),int(start)))
        marks={}
        for tag,points in stamps.items():
            candidates=[]
            for score,sec in sorted(points,key=lambda x:(-x[0],x[1])):
                if all(abs(sec-v)>=48 for v in candidates):candidates.append(sec)
                if len(candidates)==3:break
            marks[tag]=[[f'{sec//60:02d}:{sec%60:02d}',jump(b,sec)] for sec in sorted(candidates)]
        title=d['title'].replace('神武【有树解说】','')
        rows.append(dict(group=category,vid=b,title=title,author=d.get('author',''),duration=d['duration'],count=completed,marks=marks))
        seen[category,completed>0]+=1
    path=folder/'实战笔记.html'
    tmp=path.with_suffix('.tmp')
    tmp.write_text(open('实战笔记模板.html',encoding='utf-8-sig').read().replace('__ROWS__',json.dumps(rows,ensure_ascii=False).replace('<',r'\u003c')).replace('__STAMP__',datetime.datetime.now().strftime('%m-%d %H:%M')),encoding='utf8')
    tmp.replace(path)
    print(seen,len(rows),sum(q['count'] for q in rows),flush=True)
    return seen
if __name__=='__main__':build(True)
