"""TikHub 微信 MCP 研读，密钥仅从终端输入，逐次调用先记预算。"""
import requests,json,sys,getpass,re,time,os,collections,datetime,threading
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
root=Path(__file__).resolve().parent
cache=root/'.study'/'youshu'
cache.mkdir(exist_ok=True,parents=True)
budget=cache/'calls.jsonl'
endpoint='https://mcp.tikhub.io/wechat/mcp'
url0='https://mp.weixin.qq.com/s?__biz=MzU5MTA1NTc4Mg==&mid=2247781550&idx=1&sn=84dfa35937599b659f489ffb92637f45'
def put(p,obj):
    f=cache/(p+'.json')
    f.with_suffix('.tmp').write_text(json.dumps(obj,ensure_ascii=False),encoding='utf8')
    f.with_suffix('.tmp').replace(f)
def read(p,default=None):
    f=cache/(p+'.json')
    return json.loads(f.read_text('utf8')) if f.exists() else default
def count():
    return len(budget.read_text('utf8').splitlines()) if budget.exists() else 0
class Wechat:
    def __init__(self,secret):
        self.s=requests.Session()
        self.s.headers.update({'Authorization':'Bearer '+secret,'Accept':'application/json, text/event-stream'})
        self.i=0
        resp=self.rpc('initialize',dict(protocolVersion='2025-03-26',capabilities={},clientInfo=dict(name='local-study',version='1.0')))
        print(resp.get('serverInfo'),flush=True)
        self.rpc('notifications/initialized',{},True)
    def rpc(self,method,params,notify=False):
        self.i+=1
        q=dict(jsonrpc='2.0',method=method,params=params)
        if not notify:q['id']=self.i
        r=self.s.post(endpoint,json=q,timeout=70,allow_redirects=False)
        if not r.ok:raise RuntimeError('MCP HTTP '+str(r.status_code))
        if r.headers.get('mcp-session-id'):self.s.headers.update({'Mcp-Session-Id':r.headers['mcp-session-id']})
        if notify:return
        if 'text/event-stream' in r.headers.get('Content-Type',''):
            t=next(json.loads(z[6:]) for z in r.content.decode().splitlines() if z.startswith('data: {'))
        else:t=r.json()
        if 'error' in t:raise RuntimeError(str(t['error'].get('code')))
        return t['result']
    def tools(self):
        d={k['name']:k for k in self.rpc('tools/list',{})['tools']}
        put('tools',d)
        print(list(d))
def auth():
    return getpass.getpass('API key (hidden): ').strip()
lock=threading.Lock()
def call(c,kind,key,**args):
    name={'page':'wechat_mp_v2_fetch_account_articles','detail':'wechat_mp_v2_fetch_article_detail_h5','search':'wechat_search_v2_fetch_search'}[kind]
    with lock:
        if count()>=500:raise RuntimeError('budget reached')
        with budget.open('a',encoding='utf8') as f:f.write(json.dumps([kind,key,time.time()])+'\n')
    r=c.rpc('tools/call',dict(name=name,arguments={**args,'raw':False}))
    t=r.get('content',[{}])[0].get('text','')
    try:z=json.loads(t)
    except ValueError:raise RuntimeError('non-JSON: '+re.sub('[A-Za-z0-9/+_=.-]{25,}','...',t[:160]))
    if r.get('isError') or z.get('code',200)!=200:
        raise RuntimeError('status '+str(z.get('code'))+' '+str(z.get('message_zh') or z.get('message') or z.get('detail'))[:130])
    return z.get('data',z)
def body(c,url,key):
    a=call(c,'detail',key,url=url)
    x=a.get('content',{})
    print('detail',key, list(a)[:10],str(x.get('nick_name')),x.get('user_name'),x.get('title'),len(x.get('content_text') or ''),flush=True)
    if x.get('nick_name') not in ['有树的游戏分享','有树的神武分享']:raise RuntimeError('author not verified')
    put('a'+key,{k:x.get(k) for k in ['mid','idx','title','nick_name','user_name','link','create_time','content_text','_content_type','author','desc'] }|{'url':url})
    return x
def pages(c,n):
    a=read('a2247781550_1') or body(c,url0,'2247781550_1')
    username=a['user_name']
    if not username.startswith('gh_'):raise RuntimeError('need gh_username')
    offset=''
    for i in range(n):
        if (cache/'stop').exists() or count()>=read('plan')['limit']:return
        k='page%04d'%i
        d=read(k)
        if not d:
            d=call(c,'page',k,username=username,offset=offset)
            print(k,list(d)[:12],len(d.get('articles',[])),flush=True)
            if not d.get('articles') or d.get('biz_username') not in (None,'',username):raise RuntimeError('invalid list')
            put(k,cleanpage(d))
        if d.get('is_end') or not d.get('next_offset') or offset==d['next_offset']:break
        offset=d['next_offset']
def cleanpage(d):
    return {k:d[k] for k in ('biz_username','is_end','next_offset')}|dict(articles=[{k:a.get(k) for k in ('idx','app_msg_id','url','title','digest','create_time','item_show_type','is_paid')} for a in d['articles']])
def catalogue():
    data={}
    for p in sorted(cache.glob('page*.json')):
        for a in read(p.stem)['articles']:
            u=urlsplit(a['url']);q=parse_qs(u.query)
            if u.hostname!='mp.weixin.qq.com' or q.get('__biz',[''])[0]!='MzU5MTA1NTc4Mg==':continue
            key=str(a['app_msg_id'])+'_'+str(a['idx'])
            if not re.fullmatch(r'\d+_\d+',key):continue
            data[key]=a|dict(url='https://mp.weixin.qq.com/s?'+('&'.join(k+'='+q[k][0] for k in ('__biz','mid','idx','sn') if k in q)))
    return data
def priority(t):
    if re.search('招募|自荐|广告|手游|问剑|^视频|仙凡|赛季服|新区服战|同行服|[19]09排位|129排位',t):return 0
    if re.search('^每日一图|^逆天机制|神武幻想|商人|宠物积分',t):return 0
    if re.search('回怒|气血|法防|产怒|流光|治疗量|奶量|药抗|酒抗|受击|枯木|复活|复生|降怒|愤怒卦|灵印|怒气|喝酒|涅槃|控怒|九转|起死|减怒|加怒|怒意|隐身.*克|卡速|断魂|药格|药品限制|怒上限|宠物数量|血上限|复盘|护法|服战战报|门派报告|阵法分析',t):return 120
    if re.search('非主流打造|子女.*提升|孩子.*(提升|普陀|盘丝|灵月|清盾)|神武百问.*(战斗|特技)|天眼|阵技|伤害测试|测试服数据|特技.*分析|^研究所.*(魔法|封印|星爆|驱散|层数|断魂|回合|药|特殊|特技|盾|怒|伤害|回血|气血|孩子|法连|护符|普陀|灵月|五庄|天宫|魔王|无量|治疗|地府|战斗|偷袭|封系|隐身)',t):return 105
    if re.search('—(99|109|129|115|119|89|65|90|95|120|70|80|125|85)\D',t):return 0
    for score,pat in [(100,'愤怒|气血|怒气|回怒|加怒|减怒|控怒|腰带|伤害公式|复活|复起|九转|还魂|回春|慈航|绵里|天地护法|药品|喝酒|药格|拉人|复生|血量|治疗量|法术反制|酒抗|生命上限'),(94,'服战战报|决赛回顾|PK技巧|服战分析|排位分析|战术分析|指挥教学|服战复盘|打法分析|机制|实测|门派报告|关键词.*(宠物|孩子|子女|特技|PK|战斗)|速度公式'),(88,'研究所.*(灵月|普陀|五庄|天宫|魔王|驱散|封印|速度|星穹|回合|伤害|技能|减伤|孩子|阵法|龙宫|无名|特技|效果|无量|地府|免疫|反制|回血)|孩子.*(清盾|卡速)|点杀|卡速|尾速|守尸|抢速|开局|控场|龟速|配速'),(74,'^神武百问|^百问|流派分析|150[级]?(PT|WZ|LY|MW|TG|WL|DF|WM|GG|LG|FC)|攻略.*(PK|辅助|封系|输出)|^战报|服战.*(阵容|夺冠|冠军|战术)')]:
        if re.search(pat,t,re.I):return score
    return 0
def log(*a):
    with lock:
        with (cache/'progress.log').open('a',encoding='utf8') as f:print(datetime.datetime.now().strftime('%H:%M:%S'),*a,file=f)
claimed=set()
def worker(secret):
    c=Wechat(secret);fails=0
    while not (cache/'stop').exists() and count()<500:
        cfg=read('plan',{})
        if not cfg or count()>=cfg.get('limit',0):return
        data=catalogue()
        options=sorted([(priority(a['title']),k) for k,a in data.items() if a['item_show_type']==0 and not a['is_paid'] and not (cache/('a'+k+'.json')).exists()],reverse=True)
        with lock:
            pair=next(((v,k) for v,k in options if k not in claimed and v>=cfg.get('min',88)),None)
            if pair:claimed.add(pair[1])
        if not pair:
            if done.is_set():return
            time.sleep(2);continue
        v,key=pair
        try:
            x=body(c,data[key]['url'],key)
            log(key,x.get('title'),len(x.get('content_text') or ''));fails=0
        except Exception as e:
            log(key,type(e).__name__,str(e)[:155]);fails+=1
            if fails>=3 or re.search('429|余额|budget|403|401',str(e)):return
            time.sleep(3)
        time.sleep(.5)
done=threading.Event()
if __name__=='__main__':
    import concurrent.futures
    secret=auth()
    c=Wechat(secret)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        jobs=[pool.submit(worker,secret) for _ in range(3)]
        try:
            for z in range(3):
                try:pages(c,read('plan')['pages']);break
                except Exception as e:
                    log('list',type(e).__name__,str(e)[:155])
                    if re.search('429|余额|budget|403|401',str(e)):break
                    time.sleep(4)
        finally:done.set()
        for job in jobs:job.result()
    print(count(),'calls')
