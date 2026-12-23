"""离线播放器 1024×768 战况页，按相同回合压缩重复画面，保留首末和宠物变化。"""
from pathlib import Path
from PIL import Image
from 战况识别 import Reader
import numpy as np,cv2,sys,re,json,collections,time
root=Path('对局/双场复盘')
def scan(n):
    folder=Path('.study/replay'+n);out=root/('录像'+n);out.mkdir(exist_ok=True)
    o=Reader()
    def read(cut):
        line=o.ocr(cv2.resize(cut,None,fx=3,fy=3),use_det=False,use_cls=False)[0]
        return line[0][0] if line and line[0][1]>.72 else ''
    cache={};groups=collections.defaultdict(list)
    for p in sorted(folder.glob('*.jpg'))[::5]:
        x=cv2.imdecode(np.fromfile(p,np.uint8),cv2.IMREAD_COLOR)
        if x is None:continue
        if abs(x[205:319,222:240,:].mean(axis=(0,1))-[143,137,94]).max()>28:continue
        crop=x[178:205,755:865]
        key=hash(crop.tobytes())
        if key not in cache:
            m=re.search(r'第(\d+)回合',read(crop))
            cache[key]=int(m[1]) if m else 0
        r=cache[key]
        if not 1<=r<=40:continue
        groups[r].append((p,x[403:552,523:599].copy()))
    result=[]
    for r,frames in sorted(groups.items()):
        if len(frames)<2:continue
        chosen=[frames[0]]
        for j,(f,c) in enumerate(frames[1:-1],1):
            diff=np.abs(c.astype(int)-chosen[-1][1])
            if (diff>45).sum()>170 and (np.abs(c.astype(int)-frames[j+1][1])>45).sum()<165:chosen.append((f,c))
        if chosen[-1][0]!=frames[-1][0]:chosen.append(frames[-1])
        for j,(f,c) in enumerate(chosen):
            x=cv2.imdecode(np.fromfile(f,np.uint8),cv2.IMREAD_COLOR)
            file=out/f'R{r:02}-{j:02}.jpg'
            cv2.imencode('.jpg',x[140:601,114:891],[1,95])[1].tofile(file)
            result.append(dict(r=r,t=int(f.stem)/1000,file=file.name,first=j==0,last=j==len(chosen)-1))
    (out/'索引.json').write_text(json.dumps(result,ensure_ascii=False,indent=1),encoding='utf8')
    print(n,len(groups),sorted(groups),len(result),len(cache))
    return result
def sheet(n,rs=None):
    out=root/('录像'+n)
    frames=[p for p in json.loads((out/'索引.json').read_text(encoding='utf8')) if p['last'] and (not rs or p['r'] in rs)]
    if not frames:return
    d=6
    pic=Image.new('RGB',(139*d,170*((len(frames)+d-1)//d)))
    for j,f in enumerate(frames):
        im=Image.open(out/f['file'])
        pt=(j%d*139,j//d*170)
        pic.paste(im.crop((627,41,757,63)),pt)
        pic.paste(im.crop((391,267,521,409)),(pt[0],pt[1]+22))
    pic.save(out/'逐回合宠物.png')
if __name__=='__main__':
    n=sys.argv[1];scan(n);sheet(n)
