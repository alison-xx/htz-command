"""右上角回合号。用相对位置和字形，避免被不同年代窗口边框影响。"""
import numpy as np, cv2 as cv
from pathlib import Path
with np.load(Path(__file__).with_name('round_features.npz')) as src:
    anchors=src['anchor'];bank=src['bank'];labels=src['labels']
def read_round(crop):
    gray=cv.cvtColor(crop,cv.COLOR_BGR2GRAY)
    score,loc=max((lambda q:(q[1],q[3]))(cv.minMaxLoc(cv.matchTemplate(gray,a,cv.TM_CCOEFF_NORMED))) for a in anchors)
    x,y=loc
    if score<.58 or x<24 or y<3 or y+17>len(crop):return None
    b,g,r=crop[y-3:y+16,x-24:x+3].astype('float32').transpose(2,0,1)
    q=np.clip((r-b+15)/110,0,1)*np.clip((r-75)/120,0,1)
    if q.sum()<9:return None
    # 固定宽度滑窗比较。使用向量点积，避免每一帧调用上百次 OCR。
    windows=np.lib.stride_tricks.sliding_window_view(q,(15,23)).reshape(-1,345)
    glyphs=bank.reshape(-1,345)
    dots=np.einsum('ij,kj->ik',windows,glyphs,optimize=False)
    corr=dots/np.maximum(1,np.linalg.norm(windows,axis=1)[:,None]*np.linalg.norm(glyphs,axis=1))
    peaks=corr.max(axis=0);k=peaks.argmax()
    if peaks[k]<.79 or peaks[k]-peaks[labels!=labels[k]].max()<.012:return None
    return int(labels[k])
