from 看局 import *
from PIL import Image,ImageDraw
pool=json.loads((CACHE/'pool.json').read_text(encoding='utf-8'))
pool.update(json.loads((CACHE/'more.json').read_text(encoding='utf-8')))
for i,v in enumerate(filter(priority,pool.values())):
 out=CACHE/f'v{i:02d}.jpg'
 if out.exists():continue
 try:
  im=Image.new('RGB',(1200,245));d=ImageDraw.Draw(im)
  frames=list(watch(v['bvid'],[83,v['duration']*.52,v['duration']-59],400))
  assert len(frames)==3
  for j,(t,pic) in enumerate(frames):
   im.paste(pic,(400*j,0));d.text((400*j+6,227),f"{v['bvid']}    {int(t//60):02d}:{int(t%60):02d}",fill='white')
  im.save(out,quality=91);print(i,'ok',flush=True)
 except Exception as e:
  print(i,type(e).__name__,flush=True)
  if getattr(getattr(e,'response',None),'status_code',0) in (412,429):break
 time.sleep(2)
