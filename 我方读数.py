import re
import numpy as np,cv2 as cv
SCHOOL=re.compile(r'150(天宫|盘丝|龙宫|无名|五庄|无量|天策|方寸|魔王|普陀|鬼谷|灵月|地府|万兽|天魔)')

def bar_candidates(pic):
    # 人物和宠物的血条很相似，先找两端边框，再独立识别条下的等级。
    if pic.width<1024 or pic.height!=768:return []
    a=np.asarray(pic)[300:590,410:992,:3].astype('int16')
    r,g,b=a.transpose(2,0,1)
    rim=(r>145)&(g>155)&(g>b)&(g-b<132)
    red=(r>164)&(g<100)&(b<136)
    both=rim[:,:-43]&rim[:,43:]&red[:,4:-39]
    ys,xs=np.where(both[:-2]&both[1:-1]&both[2:])
    return [(int(x+432),int(y+302)) for y,x in zip(ys,xs)]

def allied_layout(pic,o):
    a=np.asarray(pic)
    found=[]
    for x,y in bar_candidates(pic):
        if any(abs(x-xx)<4 and abs(y-yy)<4 for xx,yy,_ in found):continue
        for dy in (61,54,44,48,58,66):
            strip=a[y+dy-8:y+dy+9,x-27:x+28,::-1].copy()
            raw=o.ocr(cv.resize(strip,None,fx=4,fy=4),use_cls=False,use_det=False)[0]
            if not raw:continue
            text,score=raw[0]
            if score>.90 and text.strip()=='155':break
            m=SCHOOL.fullmatch(text.strip())
            if m and score>.84:
                found.append((x,y,m[1]));break
    return sorted(found,reverse=True)

class LayoutVotes:
    def __init__(self):
        self.frames=[]
    def update(self,items):
        self.frames=(self.frames+[items])[-12:]
        valid=[]
        for frame in reversed(self.frames):
            for x,y,school in frame:
                if any(abs(x-a)<8 and abs(y-b)<8 for a,b,_ in valid):continue
                votes=sum(any(abs(x-a)<4 and abs(y-b)<4 and school==c for a,b,c in f) for f in self.frames)
                if votes>=2:valid.append((x,y,school))
        valid.sort(reverse=True)
        if len(valid)==5 and all(a[0]-b[0]>4 and abs(a[0]-b[0])+abs(a[1]-b[1])>35 for a,b in zip(valid,valid[1:])):
            return [[x,y] for x,y,_ in valid],[c for _,_,c in valid]

def portrait_rage(pic,o):
    if pic.height!=768 or pic.width<1024:return
    block=np.asarray(pic)[40:55,961:1010,:3]
    mask=cv.inRange(block,(155,60,0),(255,159,65))
    if cv.countNonZero(mask)<22:return
    res=o.ocr(cv.resize(255-mask,None,fx=5,fy=5),use_cls=False,use_det=False)[0]
    if not res or res[0][1]<.94 or not re.fullmatch(r'(\d{1,3})/150',res[0][0]):
        res=o.ocr(cv.resize(block[:,:,::-1].copy(),None,fx=5,fy=5),use_cls=False,use_det=False)[0]
    if res and res[0][1]>=.88:
        m=re.fullmatch(r'(\d{1,3})/150',res[0][0])
        if m and int(m[1])<=150:return int(m[1])

def team_bars(pic,anchors):
    # 两侧金色边框 + 连续红条，只读已绑定的同一场次人物栏
    if pic.height!=768 or pic.width<1024:return [None]*5
    pixels=pic.load();bars=[]
    def gold(x,y):
        r,g,b=pixels[x,y];return r>145 and g>155 and 0<g-b<132
    def red(x,y):
        r,g,b=pixels[x,y];return r>164 and g<100 and b<136
    for x,y in anchors:
        candidates=[]
        for dy in range(-4,5):
            yy=y+dy
            for dx in range(-4,5):
                xx=x+dx
                if not gold(xx-22,yy) or not gold(xx+21,yy):continue
                if not (red(xx-18,yy) and red(xx-18,yy-1)):continue
                width=0
                for u in range(xx-19,xx+19):
                    if not red(u,yy):break
                    width+=1
                if width<2:continue
                candidates.append((abs(dx)+abs(dy),-width))
        bars.append(round(-min(candidates)[1]*100/38) if candidates else None)
    return bars
def tooltip(pic):
    import cv2 as cv,numpy as np
    a=np.asarray(pic)[:720,:1024]
    mask=cv.inRange(a,(180,165,0),(255,255,106))
    strokes=cv.dilate(mask,cv.getStructuringElement(cv.MORPH_RECT,(6,3)))
    for c in cv.findContours(strokes,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]:
        x,y,w,h=cv.boundingRect(c)
        if not (8<=h<=19 and w>23 and x>130 and y>60):continue
        green=cv.inRange(a[y+12:y+27,max(0,x-50):x+w+123],(0,155,0),(95,255,105))
        if cv.countNonZero(green)<8:continue
        strip=a[y+12:y+26,max(0,x-50):x+w+123]
        white=cv.inRange(strip,(175,175,175),(255,255,255))
        if cv.countNonZero(white)<35:continue
        if x+w+120<1024:yield (x,y,w,h)
def shift_read(pic,o,anchors,schools):
    if not anchors or not schools or pic.height!=768 or pic.width<1024:return
    a=np.asarray(pic)[:720,:1024]
    for left,y,w,h in tooltip(pic):
        for i,(cx,cy) in enumerate(anchors):
            x=cx-260
            if min(abs(left-x),abs(left-x-74),abs(left-x-66))>5 or y>cy+45:continue
            mask=cv.inRange(a,(180,165,0),(255,255,105))
            strip=a[y+13:y+29,x:x+214]
            m=cv.inRange(strip,(0,175,0),(65,255,65))
            hits=np.where((m>0).sum(0)>0)[0]
            if not len(hits) or hits[-1]<95:continue
            d=np.split(hits,np.where(np.diff(hits)>5)[0]+1)[-1]
            if not 2<=d[-1]-d[0]<=19 or d[0]<95:continue
            if cv.countNonZero(cv.inRange(strip[:,d[0]-39:d[0]],(174,174,174),(255,255,255)))<22:continue
            def read(cut):
                line=o.ocr(cv.cvtColor(cv.resize(255-cut,None,fx=5,fy=5),cv.COLOR_GRAY2BGR),use_cls=False,use_det=False)[0]
                return line[0] if line else ('',0.)
            digits,sc=read(m[:,d[0]-2:d[-1]+3])
            if not re.fullmatch('[0-9]{1,3}',digits) or sc<.91 or int(digits)>150:continue
            name,score=read(mask[y-2:y+14,x-2:x+154])
            if schools[i] not in name or '级' not in name:
                bgr=a[y-1:y+14,x-2:x+154,::-1].copy()
                raw=o.ocr(cv.resize(bgr,None,fx=4,fy=4),use_cls=False,use_det=False)[0]
                if not raw or schools[i] not in raw[0][0] or not re.search('150|级',raw[0][0]):continue
            return i,int(digits)
