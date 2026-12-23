from 研读 import *
def watch(b,targets,w=760):
 pool=json.loads((CACHE/'pool.json').read_text(encoding='utf-8'))
 d=pool.get(b) or json.loads((CACHE/'more.json').read_text(encoding='utf-8'))[b]
 if not d.get('cid'):d=info(b)[0]
 v=[x for x in stream(b,d['cid'])['video'] if x['codecs'].startswith('avc') and x['id']==32][0]
 u=v['baseUrl']
 with av.open(u,options={'user_agent':ua,'referer':base+b+'/','rw_timeout':'12000000','seekable':'1'}) as media:
  st=media.streams.video[0]
  for t in targets:
   media.seek(int(t/st.time_base),stream=st)
   for f in media.decode(st):
    if f.time>=t:
     im=f.reformat(width=w,height=round(w*f.height/f.width),format='rgb24').to_image()
     yield t,im
     break
if __name__=='__main__':
 for t,im in watch(sys.argv[1],list(map(int,sys.argv[2:])),852):
  im.save(CACHE/('frame%d.jpg'%t),quality=92)
