from 研读 import *
import cv2
folder=CACHE/'review2';folder.mkdir(exist_ok=True)
def frames(b):
 d=info(b)[0]
 v=next(x for x in stream(b,d['cid'])['video'] if x['codecs'].startswith('avc') and x['id']==32)
 with av.open(v['baseUrl'],options={'user_agent':ua,'referer':base+b+'/','rw_timeout':'12000000','seekable':'1'}) as media:
  st=media.streams.video[0];st.thread_type='AUTO';st.thread_count=2;stamp=52 if b=="BV17hUizBEPs" else 160;media.seek(int(stamp/st.time_base),stream=st)
  for f in media.decode(st):
   if f.time<stamp:continue
   if stamp>(88 if b=="BV17hUizBEPs" else 184):break
   a=f.to_ndarray(format='bgr24')
   cv2.imwrite(str(folder/(b+'_'+str(round(stamp*5))+'d'+'.jpg')),a,[cv2.IMWRITE_JPEG_QUALITY,97])
   stamp+=.2
if __name__=='__main__':
 for b in sys.argv[1:]:
  try:frames(b)
  except Exception as e:print(type(e).__name__)
