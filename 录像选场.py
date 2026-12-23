from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import Counter
import csv
import os
folder=Path(os.environ.get('HTZ_RECORD_DIR') or Path(__file__).with_name('录像目录.local.txt').read_text('utf-8-sig').strip())
groups=[]
files=[]
for p in folder.rglob("*.swr"):
 a=p.stem.split('_')
 if len(a)!=3 or not all(i.isdigit() for i in a): continue
 info=p.stat()
 if info.st_size:
  files.append((int(a[0]),a[1],a[2],info.st_size,info.st_mtime))
for t,who,tag,size,last in sorted(files):
 if not groups or t-groups[-1][0]>2 or groups[-1][1]!=tag or who in groups[-1][2]:
  groups.append([t,tag,set(),[],[]])
 g=groups[-1]; g[2].add(who);g[3].append(size);g[4].append(last)
def cn(t):return datetime.fromtimestamp(t,timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S')
dest=Path(__file__).with_name(datetime.now().strftime('本机录像选场-%Y%m%d-%H%M%S.csv'))
with open(dest,'x',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f)
 w.writerow(['文件名时间(北京时间)','末次写入','原始尾码(非模式判定)','候选视角数','单文件最大KB','分组依据','回放确认模式','首个分歧回合','主要失误','重喊口令'])
 for t,tag,ids,sizes,last in reversed(groups):
  w.writerow([cn(t),cn(max(last)),tag,len(ids),round(max(sizes)/1024,1),'同尾码且相差不超过2秒' if len(ids)>1 else '单文件','','','',''])
print(len(files),len(groups),Counter(len(g[2]) for g in groups))
print([(cn(t),tag,len(ids),round(max(sizes)/1024)) for t,tag,ids,sizes,last in groups[-8:]])
print([(cn(t),tag,len(ids),round(max(sizes)/1024)) for t,tag,ids,sizes,last in sorted(groups,key=lambda x:-max(x[3]))[:5]])
