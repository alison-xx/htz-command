from 研读 import *
import csv
def category(v):
 if priority(v):return 0
 if re.search('150.*指挥|指挥.*150',v['title']):return 1
 if '150' in v['title']:return 2
 return 3
pool=json.loads((CACHE/'more.json').read_text(encoding='utf8'))
labels=['150排位或跨服','150指挥','150其他赛事','其他级别或待核']
def index():
 data=[];errors=json.loads((CACHE/'failed.json').read_text()) if (CACHE/'failed.json').exists() else {}
 for b in sorted(pool,key=lambda k:category(pool[k])):
  d=pool[b];p=CACHE/(b+'.txt')
  topics=[]
  if p.exists():
   lines=p.read_text(encoding='utf8').splitlines()
   for topic,keys in [('控怒','减怒|笑里|水清|罗汉|天地护法|绵里'),('阵技','开阵|阵技|鸟阵|虎阵|龙阵'),('点杀','点杀|守尸|补刀'),('续航','药格|吃药|拉人|出宠|拉宠|孩子'),('复盘','关键|失误|转折|翻盘')]:
    hits=[int(l.split('\t')[0]) for l in lines if re.search(keys,l)]
    topics.append((base+b+'/?t='+str(hits[len(hits)//2])) if hits else '')
  state='音轨完成' if p.exists() else errors.get(b,'转写中' if p.with_suffix('.part').exists() else '排队中')
  data.append([labels[category(d)],state,d['title'],d.get('author',''),d.get('duration'),base+b+'/',*topics])
 path=ROOT/'解说进度.csv';tmp=path.with_suffix('.tmp')
 with tmp.open('w',encoding='utf-8-sig',newline='') as f:
  writer=csv.writer(f);writer.writerow(['按标题初筛','自动处理','标题','UP主','秒数','原片','控怒或法防线索','阵技线索','点杀线索','续航线索','复盘线索'])
  for row in data:writer.writerow(["'"+x if isinstance(x,str) and x.startswith(('=','-','+','@')) else x for x in row])
 try:tmp.replace(path)
 except PermissionError:tmp.replace(ROOT/'解说进度-更新.csv')
if __name__=='__main__':
 import ctypes
 ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(),0x4000)
 if 'BV1Cc411z7em' not in pool:
  try:
   d=info('BV1Cc411z7em')[0]
   if re.search('神武|幻唐志',d['title']) and not re.search('手游|逍遥外传',d['title']):
    pool[d['bvid']]=d;(CACHE/'more.json').write_text(json.dumps(pool,ensure_ascii=False),encoding='utf8')
  except Exception:pass
 index()
 if '--index' in sys.argv:sys.exit()
 rec=asr();errors={};fails=0
 for b in sorted(pool,key=lambda k:category(pool[k])):
  if (ROOT/'暂停研读.txt').exists():break
  if (CACHE/(b+'.txt')).exists():continue
  try:process(b,rec);fails=0
  except Exception as e:
   fails+=1;errors[b]='待重试 '+type(e).__name__;print(b,errors[b],flush=True)
   (CACHE/'failed.json').write_text(json.dumps(errors))
   if getattr(getattr(e,'response',None),'status_code',0) in (412,429) or fails>=4:break
  index();time.sleep(2)
 index();print('finished',flush=True)
