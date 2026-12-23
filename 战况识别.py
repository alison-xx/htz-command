"""只读本机游戏客户区，识别后给悬浮窗候选值。无游戏输入、无网络。"""
import ctypes,ctypes.wintypes as wt,os
from PIL import Image
import win32gui as gui,win32ui,win32process
def games(replay=False):
    out=[]
    def check(w,_):
        if not gui.IsWindowVisible(w) or not re.fullmatch(r'《幻唐志》录像播放器' if replay else r'幻唐志(?: - .+)?',gui.GetWindowText(w).strip()) or gui.IsIconic(w):return
        _,pid=win32process.GetWindowThreadProcessId(w)
        k=ctypes.WinDLL('kernel32')
        k.OpenProcess.restype=wt.HANDLE
        h=k.OpenProcess(0x1000,False,pid)
        if not h:return
        try:
            path=ctypes.create_unicode_buffer(2048);n=wt.DWORD(2048)
            if k.QueryFullProcessImageNameW(wt.HANDLE(h),0,path,ctypes.byref(n)) and os.path.basename(path.value).lower() in ('htzmain.dll','htzmain.exe','幻唐志.exe'):out.append(w)
        finally:k.CloseHandle(wt.HANDLE(h))
    gui.EnumWindows(check,None)
    return out
def online():
    return [w for w in games() if gui.GetWindowText(w).strip().startswith('幻唐志 - ') or gui.GetClientRect(w)[2]/max(1,gui.GetClientRect(w)[3])>1.55]
def grab(w,replay=False):
    if w not in games(replay):raise ValueError('找不到可见的幻唐志窗口')
    _,_,a,b=gui.GetClientRect(w)
    if min(a,b)<350 or max(a,b)>6400:raise ValueError('窗口尺寸异常')
    dc=gui.GetDC(w);src=win32ui.CreateDCFromHandle(dc);dst=src.CreateCompatibleDC();bmp=win32ui.CreateBitmap()
    try:
        bmp.CreateCompatibleBitmap(src,a,b);old=dst.SelectObject(bmp)
        ok=ctypes.windll.user32.PrintWindow(wt.HWND(w),wt.HDC(dst.GetSafeHdc()),3)
        if not ok:raise ValueError('未读到游戏画面')
        im=Image.frombuffer('RGB',(a,b),bmp.GetBitmapBits(True),'raw','BGRX',0,1).copy()
        dst.SelectObject(old)
        bounds=im.getbbox()
        if bounds and bounds[:2]==(0,0) and bounds[2]>600 and bounds[3]>350:im=im.crop(bounds)
        return im
    finally:
        gui.DeleteObject(bmp.GetHandle());dst.DeleteDC();src.DeleteDC();gui.ReleaseDC(w,dc)
def roi(im,*r):
    return im.crop(tuple(round(t*(im.width if n%2==0 else im.height)) for n,t in enumerate(r)))


import re,time
class Reader:
    def __init__(self):
        import numpy as np, cv2
        from rapidocr_onnxruntime import RapidOCR
        self.np=np;self.cv=cv2
        self.ocr=RapidOCR(intra_op_num_threads=1,inter_op_num_threads=1,print_verbose=False)
    def fields(self,pic,round_only=False):
        cv=self.cv;im=cv.cvtColor(self.np.asarray(pic),cv.COLOR_RGB2BGR)
        h,w=im.shape[:2]; scale=h/768
        if scale<.5:return {}
        def crop(x,y,a,b,zoom):
            ar=im[int(y*scale):int(b*scale),int(x*scale):int(a*scale)]
            return cv.resize(ar,None,fx=zoom/scale,fy=zoom/scale,interpolation=cv.INTER_CUBIC)
        def single(region):
            o=self.ocr(region,use_cls=False,use_det=False)[0]
            return o[0] if o else ('',0)
        # 标准 768 高度战斗窗口，先锁定回合字样，失败时不读取其他区域。
        off=0 if 970<=w/scale<=1385 else w/scale-1333
        s,c=single(crop(789+off,57,881+off,88,4))
        s=s.replace(' ','').replace('田合','回合')
        m=re.fullmatch(r'第?([0-9]{1,3})回合',s)
        if '回合' not in s:return {}
        if not m or len(m[1])==1:
            digit,score=single(crop(806+off,57,847+off,87,4))
            digit=digit.strip()
            if re.fullmatch('[0-9]{1,3}',digit) and score>=.66:rd=int(digit)
            elif m and c>.78:rd=int(m[1])
            else:return {}
        else:
            if c<.70:return {}
            rd=int(m[1])
        if not 0<rd<200:return {}
        if round_only:return {'round':rd,'slots':[]}
        found=[]
        x0=55+off/2
        if x0<0:return {}
        raw=self.ocr(cv.resize(im[int(74*scale):int(380*scale),int(x0*scale):int((x0+495)*scale)],None,fx=3/scale,fy=3/scale),use_cls=False)[0] or []
        for box,t,conf in raw:
            mt=re.search(r'150(天宫|盘丝|龙宫|无名|五庄|无量|天策|方寸|魔王|普陀|鬼谷|灵月|地府|万兽|天魔)',t)
            if not mt or conf<.82:continue
            x=round(sum(p[0] for p in box)/12+x0);y=round(sum(p[1] for p in box)/12+74)
            z,sc=single(crop(x-35,y+6,x+36,y+24,4))
            nums=re.sub('[^0-9]','',z)
            pawn=None;speed=None
            if re.fullmatch('[0-9](?:[1-9]|10)',nums) and sc>=.48:
                pawn=int(nums[0]);speed=int(nums[1:])
            q,sc=single(crop(x-12,y+6,x+4,y+24,4))
            pawn=int(q) if re.fullmatch('[0-7]',q) and sc>.86 else None
            if pawn is None and rd==1:
                q,sc=single(crop(x-5,y+6,x+10,y+24,4))
                if q.strip('.')=='7' and sc>.75:pawn=7
            found.append([x,y,mt[1],pawn,speed])
        found.sort()
        if len(found)==5:return {'round':rd,'slots':found,'source':'名牌'}
        # 当人物名牌隐藏时，从底部五个对手卡片判定 150 玩家场次。卡片顺序不等于人物横坐标。
        levels=[single(crop(564+32*j+off,664,595+32*j+off,680,4)) for j in range(5)]
        match=sum(1 for val,score in levels if val.strip()=='150' and score>.77)
        if match==5 or (match>=4 and len(found)>=2) or (len(found)==4 and len({row[0] for row in found})==4 and sum(1 for row in found if row[3] is not None)>=3):
            layouts=[[(129,258),(168,143),(252,282),(338,141),(364,225)],[(119,233),(226,178),(253,276),(329,132),(361,222)],[(125,202),(173,309),(253,203),(379,203),(466,163)]]
            def fit(layout):
                return sum(min((x+off/2-a)**2+(y-b)**2 for x,y in layout)<26**2 for a,b,*_ in found)
            layout=max(layouts,key=fit)
            players=[[int(x+off/2),y,'待辨',None,None] for x,y in layout]
            for row in found:
                dist=sorted((((x-row[0])**2+(y-row[1])**2),i) for i,(x,y,*_) in enumerate(players))
                if dist[0][0]<26**2 and dist[1][0]>40**2:players[dist[0][1]]=row
            if match>=4 or sum(row[2]!='待辨' for row in players)>=4:return {'round':rd,'slots':players,'source':'卡片' if match>=4 else '局部名牌'}
        return {'round':rd,'slots':[]}


    def children(self,pic,schools):
        if pic.size!=(1333,768):return []
        from 我方读数 import SCHOOL
        a=self.np.asarray(pic)
        found=[]
        for j in range(5):
            x=564+32*j
            def read(y):
                block=a[y:y+16,x:x+31,::-1].copy()
                raw=self.ocr(self.cv.resize(block,None,fx=5,fy=5),use_cls=False,use_det=False)[0]
                return raw[0][0].strip() if raw and raw[0][1]>.88 else ''
            child=read(708)
            if not SCHOOL.fullmatch('150'+child) or read(695)!='155':continue
            owner=read(677)
            if owner and schools.count(owner)==1:found.append((schools.index(owner),child))
        return found

    def report_text(self,pic):
        a,b=pic.size
        region=pic.crop((int(a-b*.397),0,a,int(b*.474)))
        cv=self.cv
        x=cv.cvtColor(self.np.asarray(region),cv.COLOR_RGB2BGR)
        if b==768 and x.shape[1]==305:
            texts=[]
            if not hasattr(self,'row_cache'):self.row_cache={}
            if len(self.row_cache)>380:self.row_cache.clear()
            for y in range(0,360,20):
                cut=x[y:y+20,:294];sig=hash(cut.tobytes())
                if sig not in self.row_cache:
                    # 短行末尾是空白背景。避免把两人的独立动作拼成一个宠物名。
                    cols=self.np.flatnonzero((cut[2:18].max(axis=2)>155).any(axis=0))
                    end=int(cols[-1])+1 if len(cols) else 0
                    short=0<end<258
                    region=cut[:,:max(40,end+5)] if short else cut
                    line=self.ocr(cv.resize(region,None,fx=2,fy=2),use_det=False,use_cls=False)[0]
                    word=line[0][0] if line and line[0][1]>.61 else '。'
                    self.row_cache[sig]=word+('。' if short else '')
                texts.append(self.row_cache[sig])
            text=''.join(texts)
        else:
            parts=self.ocr(cv.resize(x,None,fx=1.65,fy=1.65),use_cls=False)[0] or []
            text=''.join(i[1] for i in parts if i[2]>.65)
        return text

    def log(self,pic):
        return self.combat_lines(self.report_text(pic))

    @staticmethod
    def combat_lines(text):
        text=re.sub(r'([一-龥ε])[.．·。](?:[vV√ν为るのな]|ッ)?(?=受到|恢复|回复|使用|对|进入|召唤|增加|损失|获得|减少|被击倒)',r'\1',text)
        text=re.sub(r'((?:受到|遭受)了?\d+点伤)(?=。|$)',r'\1害',text)
        text=re.sub('[【「［]','[',text);text=re.sub('[】」］]',']',text)
        text=re.sub(r'(\d+点(?:伤害(?![，,]?(?:倒地|死亡|被击倒|倒下|因此|因受击|因受伤|由此))|伤势|气血(?![，,和并及]*(?:治疗|(?:[一-龥a-zA-Zε·.]{0,12})?\d{1,3}点愤怒))))',r'\1。',text)
        return [s[-74:] for s in re.split('[。！;；]',text) if re.search(r'使用|受到了?\d+点伤害|[恢回]复了?\d+点气血|阵技|发动|召唤|召回|愤怒|灵印|风火铃|火风铃|元神怒意|狂化怒意|出战|被击倒|倒地|死亡|倒下|被击败|被击飞|离开战场|气血耗尽|救起|拉起|站起来|复活|起身|施放|放出了|派出了|服用|喝了|吃下',s) and not re.search('传闻|世界|购买|恭喜|帮派频道|交易|好友|战盟|充值|上架|出售',s)]



    def autoplay(self,pic):
        a,b=pic.size;x=a/2-666.5*b/768
        if x < -50:return None
        rect=tuple(map(round,(x+40*b/768,.50*b,x+262*b/768,.74*b)))
        box=pic.crop(rect)
        raw=self.ocr(self.np.asarray(box)[:,:,::-1].copy(),use_cls=False)[0] or []
        t=''.join(part[1]+' ' for part in raw if part[2]>.8)
        m=re.search(r'剩余 *([0-9]{1,3})(?![0-9])',t)
        if m and ('自动' in t or '回合' in t) and int(m[1])<=200:return int(m[1])

    def disconnected(self,pic):
        q=roi(pic,.287,.340,.747,.605)
        # 断线弹框遮住画面时，不信任后面仍停留的回合数字。
        arr=self.np.asarray(q)[:,:,::-1].copy()
        raw=self.ocr(arr,use_cls=False)[0] or []
        return bool(re.search('连接服务器|重新登录|重新登陆|离开游戏|网络连接中断',''.join(x[1] for x in raw)))
    def identities(self,pic,slots,ours=False,anchors=None):
        """行进中的角色可能偏离原位，仅在名牌靠近固定锚点时给出候选。"""
        if len(slots)!=5:return {}
        cv=self.cv;np=self.np;z=pic.height/768
        xoff=410 if ours else 0;yoff=315 if ours else 0
        ar=np.asarray(pic)[int(yoff*z):int(z*(683 if ours else 565)),int(xoff*z):int(z*(1024 if ours else max(p[0] for p in slots)+275)),::-1].copy()
        hits=self.ocr(cv.resize(ar,None,fx=1.85/z,fy=1.85/z),use_cls=False)[0] or []
        out={};dups=set();best={};locations={}
        for box,t,sc in hits:
            t=re.sub(r'[^a-zA-Z0-9ε一-龥]','',t)
            if t.isdigit() or sc<.77 or not 2<=len(t)<=12 or re.search('150|回合|阵法|巅峰|天赋|操作|剩余|战斗|倒计时|游戏|技能|气血|状态|目标|攻击|自动|指挥|门派|伤害',t):continue
            x0,y0=np.min(box,axis=0);x1,y1=np.max(box,axis=0)
            if not 14<y1-y0<57:continue
            patch=ar[max(0,int(y0*z/1.85)):int(y1*z/1.85),max(0,int(x0*z/1.85)):int(x1*z/1.85)].astype('int16')
            if not patch.size or ((patch[:,:,1]>125)&(patch[:,:,1]-patch[:,:,2]>33)&(patch[:,:,1]-patch[:,:,0]>20)).mean()<.06:continue
            x=(x0+x1)/3.7+xoff;y=(y0+y1)/3.7+yoff
            if t in locations and abs(locations[t][0]-x)+abs(locations[t][1]-y)>36:dups.add(t)
            locations[t]=(x,y)
            if ours and anchors:
                dist=sorted((((x-a)/33)**2+((y-b-126)/21)**2,i) for i,(a,b) in enumerate(anchors))
            elif ours:
                dist=sorted((((x-(1024-s[0])+dx)/40)**2+((y-(768-s[1])-dy)/44)**2,i+k) for i,s in enumerate(slots) for k,dx,dy in [(0,0,50),(5,114,-18)])
            else:dist=sorted((((x-s[0]-dx)/19)**2+((y-s[1]-dy)/38)**2,i+k) for i,s in enumerate(slots) for k,dx,dy in [(0,0,83),(5,114,146)])
            if dist[0][0]>1.45 or dist[1][0]-dist[0][0]<.75:continue
            cost,i=dist[0]
            if t in out and out[t]!=i:dups.add(t)
            if i not in best or cost<best[i][0]:best[i]=(cost,t)
            out[t]=i
        return {t:i for i,(_,t) in best.items() if t not in dups}

    def floaters(self,pic,slots,ours=False,green=False):
        """战况区没有文本时，仅接受贴近单个人物、颜色与文字一致的数字。"""
        if len(slots)!=5:return []
        cv=self.cv;np=self.np;z=pic.height/768
        y0=290 if ours else 0;x0=440 if ours else 0
        a=np.asarray(pic)[round(y0*z):round((690 if ours else 405)*z),round(x0*z):round((1024 if ours else max(s[0] for s in slots)+75)*z),::-1].copy()
        if z!=1:a=cv.resize(a,None,fx=1/z,fy=1/z)
        hsv=cv.cvtColor(a,cv.COLOR_BGR2HSV);values=[]
        for typ,lo,hi in [('伤害',(6,155,205),(30,255,255)),('回血',(35,151,192),(65,255,255))]:
            if green and typ!='回血':continue
            m=cv.inRange(hsv,lo,hi);blob=cv.dilate(m,cv.getStructuringElement(cv.MORPH_RECT,(8,5)))
            for c in cv.findContours(blob,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]:
                x,y,w,h=cv.boundingRect(c)
                if not (24<=w<=114 and 15<=h<=42 and w>h*1.15):continue
                cx=x+w/2+x0;cy=y+h/2+y0
                if ours:ds=sorted((((cx-(1024-s[0]))/34)**2+((cy-(768-s[1])+41)/52)**2,i) for i,s in enumerate(slots))
                else:ds=sorted((((cx-s[0])/34)**2+((cy-s[1]+25)/52)**2,i) for i,s in enumerate(slots))
                if ds[0][0]>1.1 or ds[1][0]-ds[0][0]<1:continue
                crop=a[max(0,y-3):y+h+3,max(0,x-2):x+w+2]
                res=self.ocr(cv.resize(crop,None,fx=3,fy=3),use_det=False,use_cls=False)[0]
                if not res:continue
                t,sc=res[0]
                if sc>.91 and re.fullmatch('[1-9][0-9]{1,4}',t) and int(t)<30000 and not (typ=='伤害' and t in ('150','155')):values.append((ds[0][1],typ,t))
        return values

    def away(self,pic):
        q=roi(pic,.32,.755,.60,.945)
        raw=self.ocr(self.np.asarray(q)[:,:,::-1].copy(),use_cls=False)[0] or []
        return any(re.search('开始游戏|注册账号|进入游戏|登录游戏',t[1]) for t in raw)
