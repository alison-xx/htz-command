import os,sys,time,requests,json,re,io,numpy as np,av,concurrent.futures as cf
from pathlib import Path
from datetime import datetime
sys.stdout.reconfigure(encoding='utf-8')
ROOT=Path(__file__).resolve().parent
CACHE=ROOT/'.study'; CACHE.mkdir(exist_ok=True)
base='https://www.bilibili.com/video/'
ua='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36'
def get(u,**kwargs):
 r=requests.get(u,headers={'User-Agent':ua,'Referer':kwargs.pop('ref','https://www.bilibili.com/')},timeout=25,**kwargs)
 r.raise_for_status();return r
def info(b):
 u=base+b+'/'
 t=get(u).content.decode()
 j=json.JSONDecoder().raw_decode(t.split('window.__INITIAL_STATE__=')[1])[0]
 d=j['videoData']
 def rec(x):return {k:x.get(k) for k in ('bvid','title','duration','pubdate','cid')}|{'author':x.get('owner',{}).get('name')}
 assert d['bvid']==b
 meta=rec(d)
 if len(d.get('pages',[]))>1:
  meta['parts']=[{'page':v['page'],'duration':v['duration'],'cid':v['cid']} for v in d['pages']]
 return meta,[rec(x) for x in j.get('related',[]) if x.get('bvid')]
def stream(b,cid):
 r=get('https://api.bilibili.com/x/player/playurl',params={'bvid':b,'cid':cid,'qn':16,'fnval':16},ref=base+b+'/').json()
 if r['code']!=0:raise RuntimeError(str(r['code']))
 return r['data']['dash']
def audio(d):
 b=d['bvid'];a=min(stream(b,d['cid'])['audio'],key=lambda a:a['bandwidth'])
 with get(a['baseUrl'],ref=base+b+'/',stream=True) as r:
  print('stream',b,r.status_code,r.headers.get('content-length'),flush=True)
  with av.open(r.raw,format='mp4') as s:
   rs=av.AudioResampler(format='flt',layout='mono',rate=16000)
   arr=[m.to_ndarray().ravel() for frame in s.decode(audio=0) for m in rs.resample(frame)]
   return np.concatenate(arr)
def asr():
 import sherpa_onnx
 root=Path.home()/'.cache'/'htz-sensevoice'
 return sherpa_onnx.OfflineRecognizer.from_sense_voice(model=str(root/'model.int8.onnx'),tokens=str(root/'tokens.txt'),language='zh',use_itn=True,num_threads=4)
def timed_segments(d):
 # 老分P源的媒体时钟可能与音频采样数有偏差。按真实帧时间切段，不改写音频。
 b=d['bvid'];a=min(stream(b,d['cid'])['audio'],key=lambda a:a['bandwidth'])
 with get(a['baseUrl'],ref=base+b+'/',stream=True) as r:
  with av.open(r.raw,format='mp4') as s:
   rs=av.AudioResampler(format='flt',layout='mono',rate=16000)
   block=[];prev=0;start=0
   for frame in s.decode(audio=0):
    t=frame.time
    if t is None or t<prev-.1:raise RuntimeError('unusable clock')
    if t-prev>.25:
     if t-prev>20:raise RuntimeError('audio clock gap')
     block.extend(m.to_ndarray().ravel() for m in rs.resample(None))
     if block:yield start,np.concatenate(block)
     print('source gap',b,prev,t,flush=True)
     yield int(prev),('缺音 %.2f–%.2f 秒，未推断'%(prev,t))
     rs=av.AudioResampler(format='flt',layout='mono',rate=16000)
     block=[];start=int(t)
    prev=t+frame.samples/frame.sample_rate
    if t>=start+24:
     if not block:raise RuntimeError('empty segment')
     yield start,np.concatenate(block)
     block=[];start+=24
    block.extend(m.to_ndarray().ravel() for m in rs.resample(frame))
   if abs(prev-d['duration'])>3:raise RuntimeError('audio clock incomplete')
   block.extend(m.to_ndarray().ravel() for m in rs.resample(None))
   if block:yield start,np.concatenate(block)
   print('verified media clock',b,prev,flush=True)
def priority(x):
 t=x['title']
 return bool(re.search(r'150.{0,9}(排位|跨服|擂台)|(?:排位|跨服|擂台).{0,5}150',t)) and not re.search('手游|逍遥外传|梦幻西游|赛季服',t)
def research():
 pool={}
 ids=['BV1UeKD6CEkp','BV1DjaU6BEqz','BV1eano6gEtz','BV175fzBpEh7','BV17hUizBEPs','BV1XkMt6dEiB','BV1tR3EzmEQd','BV1HLN6eXEkp','BV1P6421M7KM','BV1xoawesEGg','BV15Q4y147Lf','BV1bZ421q7BN']
 for idx,b in enumerate(ids):
  try:d,rel=info(b)
  except Exception as e:print('info error',b,str(e)[:60]);continue
  pool[b]=d
  for v in rel:
   if re.search('神武|幻唐志|有树解说',v['title']) and re.search('排位|跨服|擂台|全明星|巅峰|服战|指挥|复盘|天选',v['title']) and not re.search('手游|逍遥外传|梦幻西游|赛季服',v['title']):pool.setdefault(v['bvid'],v)
  (CACHE/'pool.json').write_text(json.dumps(pool,ensure_ascii=False),encoding='utf8')
  time.sleep(.65)
 print('pool',len(pool),sum(priority(v) for v in pool.values()),flush=True)
def process(b,rec):
 path=CACHE/(b+'.txt')
 if path.exists():return
 d,_=info(b);print('begin',b,d['title'],flush=True)
 parts=d.get('parts',[dict(page=1,cid=d['cid'],duration=d['duration'])])
 if abs(sum(v['duration'] for v in parts)-d['duration'])>5:raise RuntimeError('page duration mismatch')
 tmp=path.with_suffix('.part')
 offset=0
 with tmp.open('w',encoding='utf8') as f:
  for page in parts:
   for second,seg in timed_segments(dict(d,**page)):
    if isinstance(seg,str):
     f.write(f'{offset+second}\t{seg}\n');continue
    if len(seg)<1600:continue
    s=rec.create_stream();s.accept_waveform(16000,seg)
    rec.decode_stream(s)
    f.write(f'{offset+second}\t{s.result.text}\n');f.flush()
   offset+=page['duration']
 if len(parts)>1:
  path.with_suffix('.pages.json').write_text(json.dumps(parts),encoding='utf8')
 tmp.replace(path);print('done',b,flush=True)
if __name__=='__main__':
 if sys.argv[1]=='index':research()
 else:
  rec=asr()
  pool=json.loads((CACHE/'pool.json').read_text(encoding='utf8')) if (CACHE/'pool.json').exists() else {}
  ids=sys.argv[1:] if sys.argv[1]!='priority' else [k for k,v in pool.items() if priority(v)]
  for b in ids:
   try:process(b,rec)
   except Exception as e:
    print('failed',b,type(e),str(e).split('https://')[0][:130],flush=True)
    if getattr(getattr(e,'response',None),'status_code',0) in (412,429):break
   time.sleep(.7)
