"""补核公众号里的技能表与战例；保留公共图片地址供本机复核，不储存网页正文 HTML。"""
from 有树研读 import *
from bs4 import BeautifulSoup
def skill(c):
    key='2247757129_1'
    data=call(c,'detail','image-table',url=read('a'+key)['url'])['content']
    if data['user_name']!='gh_4d5cde5fecc6':return
    soup=BeautifulSoup(data['content_noencode'],'html.parser')
    imgs=[]
    for x in soup.find_all('img'):
        u=x.get('data-src') or x.get('src') or ''
        if urlsplit(u).hostname=='mmbiz.qpic.cn':
            imgs.append([x.find_previous(string=True).strip()[-30:] if x.find_previous(string=True) else '',u])
    put('skillTable',imgs)
    print(len(imgs),flush=True)
if __name__=='__main__':
    c=Wechat(auth());d=catalogue()
    if count()<466 and not read('skillTable'):skill(c)
    for k in ['2247730204_2','2247720050_2','2247711977_2','2247724616_1','2247729696_1','2247730290_2','2247737559_2','2247730487_2','2247737224_2','2247750489_2']:
        if count()>=478:break
        if not read('a'+k):body(c,d[k]['url'],k)
