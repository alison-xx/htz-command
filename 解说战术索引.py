"""只整理已保存在本机的端游解说转写。保留原视频定位，自动转写仅作线索。"""
import csv,re,collections
from pathlib import Path
topics={'控怒与留怒':'喝酒|减怒|控怒|愤怒|绵里|笑里|留怒','守尸与复起':'九转|拉人|拉起来|拉起|守尸|复活|卡拉|枯木逢','药品与续航':'药格|用药|丢药|吃药|给药|药品|血还|寄生丸|济生丸|药量','卡速与宠物':'卡速|卡苏|清宠|补宠|出宠|孩子|补宝宝|清宝宝','法防与阵技':'天地护法|罗汉|法防|开阵|阵技|虎阵|龙阵'}
groups=collections.Counter();hits=collections.Counter();clips=[]
for row in list(csv.reader(open('解说进度.csv',encoding='utf-8-sig')))[1:]:
 kind,_,title,author,duration,url=row[:6]
 path=Path('.study')/(url.rstrip('/').split('/')[-1]+'.txt')
 if not path.exists() or '150' not in kind or re.search(r'手游|逍遥外传',title):continue
 groups[kind]+=1
 marked=set()
 for l in path.read_text(encoding='utf8').splitlines():
    if '\t' not in l:continue
    stamp,line=l.split('\t',1)
    if not stamp.isdigit():continue
    for tag,pat in topics.items():
        if re.search(pat,line):
            marked.add(tag)
            if kind in ('150排位或跨服','150指挥'):
                sec=int(stamp);clips.append([kind,title,author,tag,'%02d:%02d'%(sec//60,sec%60),url+'?t='+stamp])
 for tag in marked:hits[tag]+=1
with Path('对局/双场复盘/解说定位.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['标题分类','视频','作者','转写主题候选','定位起点','原片']);w.writerows(clips)
print(groups,hits,len(clips),len(set((x[1],x[4]) for x in clips)))
