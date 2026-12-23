"""按音轨时间戳分窗，避免重采样时长漂移导致片段错位。"""
from 研读 import *
def bytime(b):
 d,_=info(b)
 assert not d.get('parts')
 a=min(stream(b,d['cid'])['audio'],key=lambda a:a['bandwidth'])
 rec=asr();txt=[];buf=[];start=0;last=0
 def commit():
  if not buf:return
  s=rec.create_stream();s.accept_waveform(16000,np.concatenate(buf));rec.decode_stream(s)
  txt.append(str(start)+'\t'+s.result.text+'\n');buf.clear()
 with get(a['baseUrl'],ref=base+b+'/',stream=True) as r:
  with av.open(r.raw,format='mp4') as c:
   rs=av.AudioResampler(format='flt',layout='mono',rate=16000)
   for frame in c.decode(audio=0):
    t=frame.time
    if not -.1<=t-last<=.25:
     if b!='BV1ur4y1o7VV' or abs(last-517.527)>.01 or abs(t-524.214)>.01:raise ValueError('timestamp gap')
     print('源音轨断点',last,t,flush=True)
    last=t
    if t>=start+24:commit();start+=24
    buf.extend(x.to_ndarray().ravel() for x in rs.resample(frame))
   buf.extend(x.to_ndarray().ravel() for x in rs.resample(None))
   commit()
 print(last,d['duration'],len(txt),flush=True)
 if abs(last-d['duration'])<1.5 and len(txt)==(d['duration']+23)//24:
  dest=CACHE/(b+'.txt')
  if not dest.exists():
   p=dest.with_suffix('.part');p.write_text(''.join(txt),'utf8');p.replace(dest)
if __name__=='__main__':bytime(sys.argv[1])
