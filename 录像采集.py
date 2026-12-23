"""仅限端游离线录像窗口，自动按帧采集用于本机复盘。"""
from 战况识别 import games,grab
import sys,time,ctypes,zlib
from pathlib import Path
def main():
    ctypes.windll.user32.SetProcessDPIAware()
    folder=Path('.study')/('replay'+sys.argv[1]);folder.mkdir(exist_ok=True)
    h,=games(True);prev=None;t=time.monotonic();i=0
    while time.monotonic()-t<3200 and not (folder/'stop').exists():
        try:pic=grab(h,True)
        except ValueError:break
        if pic.size!=(1024,768):break
        sig=zlib.crc32(pic.resize((64,48)).tobytes())
        if prev!=sig:
            i+=1;prev=sig;pic.save(folder/('%09d.jpg'%round(1000*(time.monotonic()-t))),quality=91,subsampling=0)
        time.sleep(.102)
    print(i)
if __name__=='__main__':main()
