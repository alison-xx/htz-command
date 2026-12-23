"""本机双帧确认。姿态不匹配时不推测死亡，掉血量不能证明已经倒地。"""
from pathlib import Path
import cv2 as cv
import numpy as np
class PoseGuard:
    def __init__(self):
        self.last={}
        with np.load(Path(__file__).with_name('姿态样本.npz')) as z:
            self.refs=[cv.resize(z[k],(w,h)) for k,w,h in [('down',32,46),('standing',46,30),('standing2',46,30)]]
    def scan(self,pic,slots):
        if pic.height!=768 or len(slots)!=5:return []
        gray=cv.cvtColor(np.asarray(pic)[:440,:660],cv.COLOR_RGB2GRAY)
        def score(x,y,w,h,t):
            box=gray[max(y-5,0):y+h+5,max(x-5,0):x+w+5]
            if box.shape[0]<h or box.shape[1]<w:return 0
            return cv.matchTemplate(box,t,cv.TM_CCOEFF_NORMED).max()
        out=[]
        for i,(x,y,*_) in enumerate(slots):
            fallen=score(x+22,y+34,32,46,self.refs[0])
            upright=max(score(x-28,y-45,46,30,t) for t in self.refs[1:])
            state='倒地' if fallen>.83 and upright<.61 else '站立' if upright>.72 and fallen<.58 else None
            if state and self.last.get(i)==state:out.append((i,state))
            self.last[i]=state
        return out
def ended(pic):
    if pic.height!=768 or pic.width!=1333:return False
    a=np.asarray(pic)[341:360,1028:1103,:3]
    red=cv.inRange(a,(145,0,0),(255,80,80))
    return cv.countNonZero(red)>105 and all(cv.countNonZero(r)>10 for r in np.array_split(red,4,axis=1))
