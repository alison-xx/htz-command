"""只对已校验的战斗信息开关发送窗口消息，不移动系统指针或抢焦点。"""
import ctypes, time, json
from pathlib import Path
from PIL import Image, ImageChops, ImageStat
import win32gui, win32con
from 战况识别 import grab

ROOT=Path(__file__).parent
BUTTON=Image.open(ROOT/'战报toggle.png').convert('RGB')
BAR=Image.open(ROOT/'战报opened.png').convert('RGB')
def matches(im,rect,sample):
    diff=ImageChops.difference(im.crop(rect),sample)
    return max(ImageStat.Stat(diff).mean)<8

def panel(pic):
    if pic.size!=(1333,768):return None
    # 鼠标悬停时双剑按钮变绿，保留左右两个不变的图标作为位置验证。
    if not matches(pic,(1030,755,1062,768),BUTTON.crop((0,0,32,13))):return None
    if not matches(pic,(1078,755,1094,768),BUTTON.crop((48,0,64,13))):return None
    on=matches(pic,(1031,363,1113,379),BAR)
    blue=sum(pic.getpixel((x,371))==(0,0,255) for x in (1190,1220,1266,1285,1300))
    if on and blue>=4:return True
    if not on and not blue:return False
    return None

def toggle(hw):
    # 游戏接收 96 DPI 逻辑坐标，不能按桌面缩放后的坐标发送。
    u=ctypes.windll.user32
    u.SetThreadDpiAwarenessContext.restype=ctypes.c_void_p
    old=u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-1))
    if not old:return False
    try:
        if win32gui.GetClientRect(hw)!=(0,0,1333,768) or u.GetDpiForWindow(hw)!=96:return False
        if any(u.GetAsyncKeyState(k)&0x8000 for k in (1,2,4,16,17,18)):return False
        pos=1070 | (761<<16)
        win32gui.PostMessage(hw,win32con.WM_MOUSEMOVE,0,pos)
        win32gui.PostMessage(hw,win32con.WM_LBUTTONDOWN,win32con.MK_LBUTTON,pos)
        win32gui.PostMessage(hw,win32con.WM_LBUTTONUP,0,pos)
        return True
    finally:u.SetThreadDpiAwarenessContext(ctypes.c_void_p(old))

def reopen(ctx,context,reader,reason,stale_sig):
    from 战报跟踪 import fingerprint
    gen,hw,rd=ctx
    def check():
        if context()!=ctx:return None
        pic=grab(hw)
        if reader.fields(pic,True).get('round')!=rd or context()!=ctx:return None
        if reason=='停滞' and fingerprint(pic)!=stale_sig:return None
        return panel(pic)
    def wait_for(expected):
        for _ in range(14):
            time.sleep(.085)
            if context()!=ctx:return False
            if panel(grab(hw)) is expected:return True
        return False
    visible=check()
    if visible is None:return '等待核对'
    if reason=='未展开' and visible:return '已展开'
    if visible:
        if not toggle(hw):return '等待核对'
        if not wait_for(False):return '未确认关闭'
    if context()!=ctx:return '回合已变'
    pic=grab(hw)
    if panel(pic) is not False:return '等待核对'
    if reader.fields(pic,True).get('round')!=rd or context()!=ctx:return '回合已变'
    if not toggle(hw):return '等待展开'
    if not wait_for(True):return '未确认展开'
    return '已重开' if visible else '已展开'

class Watch:
    def __init__(self):
        self.ctx=None;self.retry=0
        self.changed=self.cool=0
        self.lastsig=None
        self.tried=None
        self.state=None
    def update(self,ctx,sig,state,report_rd,now):
        # sig 由战报正文产生。游戏动画引起的背景变化不会重置计时。
        if self.ctx!=ctx:
            self.retry=0
            self.tried=None
        elif sig!=self.lastsig and state in ('内容','标题'):
            self.tried=None
        rd=ctx[2]
        if self.ctx!=ctx or sig!=self.lastsig or state!=self.state:
            self.ctx=ctx;self.changed=now;self.lastsig=sig;self.state=state
        if now<self.cool:return
        age=now-self.changed
        if state=='未展开' and age>=1.6:return '未展开'
        if self.tried==ctx and (self.retry>=2 or age<25):return
        if state in ('旧战报','异轮') and age>=4:return '停滞'
        if report_rd and report_rd<rd-1 and age>=3:return '停滞'
        # 操作阶段可能等待半分钟，执行阶段出现战报后再用短阈值。
        if age>=(15 if report_rd==rd and state in ('内容','标题') else 50):return '停滞'
    def record(self,ctx,reason,result):
        if result=='已重开':
            self.tried=ctx;self.retry+=1;self.changed=time.monotonic()
        self.cool=time.monotonic()+(1.8 if result in ('等待展开','等待核对','回合已变') else 12)
        event=dict(time=time.strftime('%Y-%m-%d %H:%M:%S'),rd=ctx[2],reason=reason,result=result)
        with (ROOT/'对局'/'战报恢复.jsonl').open('a',encoding='utf8') as out:
            out.write(json.dumps(event,ensure_ascii=False)+'\n')
