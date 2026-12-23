"""只取用户指定 UP 公开投稿目录。与微信共用 500 次保守调用上限。"""
import 有树研读 as m
import json,time,re
from pathlib import Path
m.endpoint='https://mcp.tikhub.io/bilibili/mcp'
uid='68493529'
def videos():
    return {v['bvid']:v for f in sorted(m.cache.glob('bili[0-9]*.json')) for v in m.read(f.stem)['items']}
def lookup():
    c=m.Wechat(m.auth())
    tools={x['name']:x for x in c.rpc('tools/list',{})['tools']}
    tool='bilibili_web_fetch_user_post_videos_v2'
    if tool not in tools:print([k for k in tools if 'post_video' in k]);return
    print(str(tools[tool]['inputSchema'])[:650],flush=True)
    for i in range(1,21):
        key='bili%02d'%i
        if m.read(key):continue
        if m.count()>=440 or m.budget.read_text('utf8').count('"bili",')>=20:break
        with m.budget.open('a',encoding='utf8') as f:f.write(json.dumps(['bili',key,time.time()])+'\n')
        r=c.rpc('tools/call',dict(name=tool,arguments={'uid':uid,'pn':i,'ps':100}))
        t=r['content'][0]['text']
        q=json.loads(t)
        if r.get('isError') or q.get('code',200)!=200: print('error',list(q),str(q.get('message_zh'))[:90]);break
        a=q['data']
        if 'data' in a:a=a['data']
        rows=a.get('archives',[])
        print(i,len(rows),list(a)[:10],list(rows[0])[:22] if rows else None,flush=True)
        if not rows:break
        items=[]
        for row in rows:
            if str(row.get('owner',{}).get('mid',uid))!=uid:raise ValueError('other author')
            if not re.fullmatch('BV[a-zA-Z0-9]{10}',row.get('bvid','')):raise ValueError('bad bvid')
            items.append({k:row.get(k) for k in ('bvid','title','pubdate','duration','videos','aid','cid','desc','stat')})
        m.put(key,dict(items=items,total=a.get('total') or a.get('page',{}).get('count')))
        print(len(videos()),items[0]['title'][:40],flush=True)
        if len(rows)<100:break
        time.sleep(.85)
if __name__=='__main__':lookup()
