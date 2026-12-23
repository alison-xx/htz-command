"""按关键帧抽样。战斗回合须有重复读数，怒气须经橙条复核，解说只作检索。"""
from 有树全片 import *
from 研读 import info,stream,av,base,ua
import numpy as np,cv2 as cv,psutil
from rapidocr_onnxruntime import RapidOCR
from 回合读数 import read_round
out=CACHE/'场上';out.mkdir(exist_ok=True)
ref=cv.imdecode(np.fromfile(ROOT/'侧栏定位.png',np.uint8),0)
priority=['BV1SiKr6nEBz','BV1xhbR6rEey','BV17hUizBEPs','BV13Vy7zYEe9','BV1NpKK65EvP','BV1QoKH6NEZc','BV1Coe86LEJg']
def read(a):
 z=ocr(cv.resize(a,None,fx=4,fy=4),use_det=False,use_cls=False)[0]
 return z[0] if z else ('',0)
def locate(a):
 m=cv.matchTemplate(cv.cvtColor(a[92:348,65:207],cv.COLOR_BGR2GRAY),ref,cv.TM_CCOEFF_NORMED)
 y,x=np.where((m==cv.dilate(m,np.ones((7,7))))&(m>.57))
 for i,j in zip(y,x):
  if i>90:break
  for step in [40.4,43.3,42,41.3,39.5,44.4]:
   if sum(m[max(0,int(i+step*k)-1):int(i+step*k)+3,max(j-2,0):j+3].max(initial=0)>.54 for k in range(1,5))==4:
    return int(j+65),int(i+92),step
def sample(a,anchor):
 x,y,d=anchor;scale=d/40.4;right=x+round(550*scale)
 if right+30>=852:return None,[]
 cy=y-round(68*scale);cx=right-round(48*scale)
 txt,_=read(a[cy-6:cy+12,cx-24:cx+32])
 m=re.match(r'第([0-9]{1,2}|[|Il])',txt)
 r=int(m[1]) if m and m[1].isdigit() else 1 if m else None
 vals=[]
 for start in [x,right]:
  for j in range(5):
   yy=round(y+13*scale+j*d);xx=start-round(15*scale)
   block=a[yy-5:yy+5,xx:xx+int(48*scale)]
   orange=cv.inRange(block[3:7],(0,67,120),(119,225,255))
   width=np.count_nonzero((orange>0).sum(axis=0)>=2)
   s,c=read(block[:,7:round(40*scale)])
   v=int(s.split('/')[0]) if c>.89 and re.fullmatch(r'\d{1,3}/150',s) else None
   vals.append(v if v!=None and v<=150 and abs(v-width*150/(48*scale))<=14 else None)
 return r,vals
def aggregate(data):
 result=[];prev=0
 for idx,(t,r,v) in enumerate(data):
  if not r or r<prev:continue
  if r>prev+4:
   # 40段等字形识别失败后允许重新同步，须有多次确认和后继回合。
   if r>t/10+2 or sum(k==r for _,k,_ in data[idx:idx+8])<4:continue
   if not any(k==r+1 for _,k,_ in data[idx+1:idx+42]):continue
  if r!=prev:
   if not any(k==r for _,k,_ in data[idx+1:idx+4]):continue
   result.append(dict(r=r,start=t,end=t,seen=0,values=[[] for _ in range(10)]));prev=r
  a=result[-1];a['end']=t;a['seen']+=1
  for j,n in enumerate(v):
   if n is not None:a['values'][j].append([t,n])
 for a in result:
  a['怒复读']=[[[x[0],x[1]] for i,x in enumerate(lst) if i+1<len(lst) and x[1]==lst[i+1][1] and lst[i+1][0]-x[0]<=16 and (not i or lst[i-1][1]!=x[1])] for lst in a.pop('values')]
 return result
def scan(b,codec='avc'):
 d=info(b)[0];pages=[]
 for p in d.get('parts',[dict(cid=d['cid'],duration=d['duration'],page=1)]):
  v=next(x for x in stream(b,p['cid'])['video'] if x['codecs'].startswith(codec) and x['id']==32)
  data=[];anchor=None;t=0;last=-5
  with av.open(v['baseUrl'],options={'user_agent':ua,'referer':base+b+'/','rw_timeout':'18000000'}) as m:
   st=m.streams.video[0];st.thread_count=2;st.codec_context.skip_frame='NONKEY'
   for f in m.decode(st):
    t=round(f.time,2)
    if t-last<3:continue
    last=t;a=f.reformat(width=852,height=480,format='bgr24').to_ndarray()
    if not anchor or len(data)%12==0:anchor=locate(a)
    r,vals=sample(a,anchor) if anchor else (None,[])
    visual=read_round(a[25:112,572:752])
    if visual and (not r or r<40):r=visual
    data.append([t,r,vals])
    if len(data)%60==0:print(b,t,len(data),len(aggregate(data)),flush=True)
    if (ROOT/'暂停研读.txt').exists():raise KeyboardInterrupt()
  if not data or abs(t-p['duration'])>25:raise ValueError('未到片尾')
  pages.append(dict(page=p['page'],duration=p['duration'],frames=data,rounds=aggregate(data)))
 old=out/(b+'.json')
 if old.exists() and sum(len(x['rounds']) for x in pages)<=sum(len(aggregate(x['frames'])) for x in json.loads(old.read_text('utf8'))):return
 tmp=out/(b+'.part');tmp.write_text(json.dumps(pages,ensure_ascii=False),'utf8');tmp.replace(out/(b+'.json'))
 print('已扫描',b,len(data),len(aggregate(data)),flush=True)
if __name__=='__main__':
 psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
 cv.setNumThreads(1);ocr=RapidOCR(intra_op_num_threads=1,inter_op_num_threads=1)
 pool=videos();q=priority+[b for b,d in pool.items() if '任剑' in d['title'] or '今年勇' in d['title']]+[b for b,d in pool.items() if grade(d['title']) in ('150排位','150跨服')]
 extra=['BV15ySAzCE5D','BV1PKss6kEfW','BV1u1Usz8ER4','BV1P9dfB2ENn','BV1BkwMzCEiP','BV1eYnV6SE1D']
 if '--wars' in sys.argv:
  q=[b for b in pool if grade(pool[b]['title'])=='150排位']+[b for b in pool if grade(pool[b]['title'])=='服战']
 elif '--extra' in sys.argv:q=extra
 else:
  ranks=[b for b in q if grade(pool[b]['title'])=='150排位']
  cross=[b for b in q if grade(pool[b]['title'])=='150跨服']
  import itertools
  mixed=[b for pair in itertools.zip_longest(ranks,cross) for b in pair if b]
  wars=[b for b in q+extra if b not in mixed]
  q=[b for i in range(0,len(mixed),4) for b in mixed[i:i+4]+wars[i//4:i//4+1]]+wars
 failed=0
 redo=set(sys.argv[2:]) if '--repair' in sys.argv else set()
 for b in dict.fromkeys(list(sys.argv[2:] if redo else [])+q):
  if (out/(b+'.json')).exists() and b not in redo:continue
  if (ROOT/'暂停研读.txt').exists():break
  try:
   try:scan(b)
   except (av.error.InvalidDataError,StopIteration):
    print('切换同清晰度 HEVC',b,flush=True)
    scan(b,'hvc')
   failed=0
   if (ROOT/'战队档案.py').exists():
    import subprocess
    subprocess.run([sys.executable,'-X','utf8','战队档案.py'],creationflags=subprocess.CREATE_NO_WINDOW)

  except Exception as e:
   print(b,type(e).__name__,str(e).split('http')[0][:70],flush=True);failed+=1
   if failed>=3 or getattr(getattr(e,'response',None),'status_code',0) in (403,412,429) or str(e) in ('-412','-429','-403'):break
  time.sleep(3)
