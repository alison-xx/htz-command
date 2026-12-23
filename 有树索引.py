"""离线生成本地有树笔记，每次从目录与完整转写重建，不调用付费接口。"""
import csv,datetime,os,json,re,collections
from 有树全片 import cases,videos,folder,extract,grade,jump,rank,CACHE
from 有树研读 import catalogue,read,cache,count,root
def sqlsafe(x):
    return "'"+x if isinstance(x,str) and x.startswith(('-','+','@','=')) else x
def save(name,rows):
    dest=folder/name
    tmp=dest.with_suffix('.'+str(os.getpid())+'.tmp')
    with tmp.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        for row in rows:w.writerow([sqlsafe(x) for x in row])
    try:tmp.replace(dest)
    except PermissionError:tmp.replace(folder/('更新-'+name))
def date(t):return str(datetime.datetime.fromtimestamp(int(t)).date()) if t else ''
rules={'血怒':'愤怒|灵印|怒气|喝酒|气血上限|控怒|治疗量|血量|回春|酒抗|愤怒卦象','复起':'拉起|复活|守尸|起死回生|枯木逢春|涅槃|回魂|慈航','法防':'反制|魔免|魔反|天地护法|罗汉','争速':'尾速|配速|卡速|一速|抢速','点杀':'点杀|补刀|集火|断魂|清宠','资源':'药格|药品|没药|子女|孩子|断宠|隐身宠','战报':'服战战报|决赛回顾|门派报告|战术分析'}
def build():
    rows=[];entries=[];wx=[];stats=collections.Counter()
    data=videos()
    for b,v in sorted(data.items(),key=lambda pair:rank(pair[1])):
        d=extract(b,v);t=v['title'];status='已转写' if d.get('complete') else '转写待核' if d else '待转写'
        tags=collections.defaultdict(list)
        for sec,keys in d.get('clips',[]):
            entries.append([b,t,sec,'、'.join(keys),jump(b,sec)])
            for k in keys:tags[k].append((len(keys),sec))
        links={k:jump(b,max(tags[k])[1]) for k in sorted(tags,key=lambda k:k not in cases)}
        rows.append([grade(t),date(v['pubdate']),t,status,'https://www.bilibili.com/video/'+b+'/',links,round(v['duration']/60),b])
        stats['video']+=int(bool(d.get('complete')))
    cat=catalogue()
    for key,a in cat.items():
        d=read('a'+key,{})
        t=a['title'];body=d.get('content_text') or ''
        article=d.get('_content_type')=='article' and bool(body.strip())
        if article:stats['article']+=1
        status='已取正文' if article else '仅摘要或图像' if d else '仅目录'
        tags={k:'' for k,pat in rules.items() if re.search(pat,t+' '+body)}
        group='服战战报' if re.search('届服战战报',t) else '门派与机制' if re.search('研究所|冷知识|关键词|门派报告|每日一问|技能|机制',t) else '宠物与孩子' if re.search('每日一宠|打书|孩子|子女',t) else '角色' if re.search('名人|潜龙|妹子很酷|大赛风采',t) else '视频推文' if t.startswith('视频') else '其他文章'
        wx.append([group,date(a['create_time']),t,status,a['url'],tags,len(body) if article else 0,key])
    wx.sort(key=lambda z:({'已取正文':0,'仅摘要或图像':1,'仅目录':2}[z[3]],{'服战战报':0,'门派与机制':1}.get(z[0],2)))
    for name,group,unit in [('有树全投稿.csv',rows,'分钟'),('有树公众号.csv',wx,'正文字数')]:
        save(name,[['分类','日期','标题','状态','链接','主题候选',unit,'编号']]+[a[:5]+['、'.join(a[5])]+a[6:] for a in group])
    save('有树片段.csv',[['BV','标题','起始秒','关键词候选','片段入口']]+entries)
    dest=folder/'有树研读.html'
    template=(root/'有树研读模板.html').read_text('utf-8-sig')
    style=(root/'实战笔记模板.html').read_text('utf-8-sig').split('<style>')[1].split('</style>')[0]
    html=template.replace('__STYLE__',style)
    for ref in set(re.findall(r'@(\d{10}_\d+)@',html)):
        d=read('a'+ref,{})
        if not d.get('url'):raise ValueError('找不到引用源 '+ref)
        html=html.replace('@'+ref+'@',d['url'].replace('&','&amp;'))
    metrics=[len(rows),stats['video'],len(entries),len(wx),stats['article'],count()]
    html=html.replace('__DATE__',datetime.datetime.now().strftime('%m-%d %H:%M')).replace('__METRICS__',json.dumps(metrics)).replace('__DATA__',json.dumps([rows,wx],ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c'))
    tmp=dest.with_suffix('.'+str(os.getpid())+'.tmp');tmp.write_text(html,'utf8');tmp.replace(dest)
    print('目录 / 已转写 / 片段 / 推文 / 正文 / 请求',metrics,flush=True)
if __name__=='__main__':build()
