from 研读 import *
import cv2
def sample(b):
 d=info(b)[0]
 v=next(x for x in stream(b,d['cid'])['video'] if x['codecs'].startswith('avc') and x['id']==32)
 root=CACHE/'rage';root.mkdir(exist_ok=True)
 with av.open(v['baseUrl'],options={'user_agent':ua,'referer':base+b+'/','rw_timeout':'12000000','seekable':'1'}) as media:
  st=media.streams.video[0];st.thread_type='AUTO';st.thread_count=2;stamp=35;media.seek(int(stamp/st.time_base),stream=st)
  with (root/(b+'.csv')).open('w') as f:
   for frame in media.decode(st):
    if frame.time<stamp:continue
    if stamp>min(d['duration']-1,670):break
    im=frame.to_ndarray(format='bgr24')[:390,90:750]
    vals=[]
    for x in [23,589]:
     for i in range(5):
      y=152+41*i
      a=im[y:y+7,x:x+49].astype('int16')
      hits=np.where(((a[:,:,2]-a[:,:,0]>57)&(a[:,:,2]>98)).sum(0)>=3)[0]
      vals.append(int(max(hits)+1) if len(hits) else 0)
    f.write(str(stamp)+','+','.join(map(str,vals))+'\n')
    cv2.imwrite(str(root/('%04d.jpg'%int(stamp*2))),im,[cv2.IMWRITE_JPEG_QUALITY,88])
    stamp+=.5
if __name__=='__main__':sample('BV1DjaU6BEqz')
