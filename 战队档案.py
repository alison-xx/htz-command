from 有树全片 import *
from html import escape as esc
from pathlib import Path
from 逐局画面 import aggregate
note=json.loads((ROOT/'双队笔记.json').read_text('utf-8-sig'))
pool=videos()
def link(b,t=0,p=1):
 return f'https://www.bilibili.com/video/{b}/?p={p}&t={int(t)}'
def section(title,sub,body):
 return f'<details><summary>{esc(title)} <small>{esc(sub)}</small></summary>{body}</details>'
def review_window(terms,readings):
 # 转写为24秒切块，严禁按其回填行动人或伤害归属。
 if re.search('法术反制|法反|魔反',terms):return '法系先查反制目标，封系盯施法者，物理另留补刀。'
 if re.search('拉起|卡拉|复活|尾拉|九转|守尸',terms):return '谁先拉，谁接血？看封印和尾速伤害有没有让复起位失去出手。'
 if re.search('愤怒|喝酒|笑里|减怒|罗汉|天地护法',terms):return '查施法位前后怒条，区分喝酒、减怒、耗怒和倒地，再看下一手能否接防。'
 if re.search('点杀|补刀|集火|琉璃',terms):return '核主攻能否出手，目标有无保护，以及第二输出能否赶在回血前补刀。'
 if re.search('清宠|清宝宝|盾宠|出宠|换宠|断宠',terms):return '对照双方补宠人数，留意谁因召唤失去保护，下一轮能否转人。'
 if re.search('抢速|一速|加速|减速',terms):return '核实本轮双方先后手，变速后重新安排拉人和补刀。'
 if any(len(x)>1 for x in readings):return '同一位置出现多次稳定读数，先回看片段排除多段受击及施法。'
 return '缺少可归因的动作，保留时间点。'
def build():
 rows=[]
 for n,url,tm,players,tactic in sorted(note['比赛'],reverse=True):
  items=[]
  for x in players.split('|'):
   name,role,act=x.split(' ',2)
   items.append(f'<tr><td>{name}</td><td>{role}</td><td>{act}</td></tr>')
  rows.append(section(f'第{n}届 · {tm} 1队',tactic,f'<table>{"".join(items)}</table><a href="https://htz.duoyi.com/news/news_{url}.shtm">核对官网出战名单与战报 ↗</a>'))
 clips=''.join(f'<p><a href="{link(b,t)}">{head} · {t//60:02}:{t%60:02}</a>　{desc}</p>' for b,t,head,desc in note['对照'])
 folders=sorted((CACHE/'场上').glob('BV*.json'),key=lambda f:-f.stat().st_mtime)
 groups=[];cnt=collections.Counter();frames=recognized=0
 regions=[];pending=0;wars=0;gaps=[]
 for b,d in pool.items():
  title=d['title'];g=grade(title)
  if g!='服战':continue
  wars+=1;f=CACHE/(b+'.txt')
  if not f.exists():pending+=1;continue
  text=f.read_text('utf8')
  if '缺音 ' in text:
   gaps.append(esc(title)+' · '+' / '.join(esc(l.split('\t')[-1]) for l in text.splitlines() if '缺音 ' in l))
  labels=[key for key,pat in {'今年勇':'今年[勇永]|金牛勇|经年永','任剑':'[任刃韧]剑','风驰':'风驰','壮志':'壮志','七窍':'七窍','天下无双':'天下无双','超凡':'超凡','三生万物':'三生万物','锦绣':'锦绣','江山':'江山','战无':'战无'}.items() if re.search(pat,title+text[:380])]
  if labels:regions.append(f'<li>{" / ".join(labels)} · <a href="{link(b)}">{esc(title)}</a></li>')
 for f in folders:
  b=f.stem;d=pool[b];g=grade(d['title']);cnt[g]+=1
  src=CACHE/(b+'.txt')
  lines=[l.partition('\t') for l in src.read_text('utf8').splitlines()] if src.exists() else []
  offset=0;body=[];count=0
  for page in json.loads(f.read_text('utf8')):
   page['rounds']=aggregate(page['frames'])
   frames+=len(page['frames']);recognized+=len(page['rounds']);count+=len(page['rounds'])
   for item in page['rounds']:
    t=item['start'];end=item['end'];r=item['r']
    terms=''.join(x for sec,_,x in lines if sec.isdigit() and t-23<=int(sec)-offset<=end)
    hits='、'.join(k for k,pattern in tags.items() if re.search(pattern,terms)) or '待听辨'
    readings=[]
    for j,ls in enumerate(item['怒复读']):
     if ls:readings.append(('左' if j<5 else '右')+str(j%5+1)+' '+' → '.join(f'<a href="{link(b,ts,page["page"])}">{n}</a>' for ts,n in ls))
    decision=review_window(terms,item['怒复读'])
    notes=[desc for source,sec,head,desc in note['对照'] if source==b and t-4<=sec-offset<=end+4]
    if notes:decision='对照笔记 · '+' '.join(notes)

    body.append(f'<tr><td><a href="{link(b,t,page["page"])}">P{page["page"]} R{r} · {int(t)//60:02}:{int(t)%60:02}</a></td><td>{esc(hits)}<small>{decision}</small></td><td>{"　".join(readings) or "—"}</td></tr>')
   offset+=page['duration']
  paired={'BV15ySAzCE5D':'今年勇 × 任剑 · 半决赛','BV1PKss6kEfW':'任剑 × 今年勇 · 年度决赛','BV1u1Usz8ER4':'任剑 × 天下 · 171届','BV1P9dfB2ENn':'任剑 × 风驰 · 163届','BV1BkwMzCEiP':'任剑 × 七窍 · 162届','BV1eYnV6SE1D':'任剑 × 壮志'}.get(b,'')
  groups.append(section((paired+'   ' if paired else '')+d['title'],f'{g} · 复读到 {count} 轮','<table><tr><th>首次抽到</th><th>解说线索与复盘问题</th><th>侧栏怒气候选 · 点数值回看</th></tr>'+''.join(body)+'</table>' if body else '未定位回合，待复核'))
 html='''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>服战 · 逐人档案</title>
<style>body{background:#0b1723;color:#dce9ed;font:16px/1.7 "Microsoft YaHei",sans-serif;margin:3% auto;padding:0 4%;max-width:1100px}h2,a,b{color:#67e2cb}header,details,input{background:#142939;padding:14px 18px;border-radius:9px;margin:8px 0}summary{cursor:pointer;font-weight:bold}small{display:block;color:#b5cbd7;font-weight:400}input{width:100%;box-sizing:border-box;color:white;border:1px solid #426174;position:sticky;top:0;font-size:16px}td,th{padding:7px 12px;border-bottom:1px solid #2a4556;text-align:left}td:first-child{white-space:nowrap;color:#ffcc75}table{width:100%;font-size:14px}a{text-decoration:none}a:hover{text-decoration:underline}li{padding:4px}h1{margin-bottom:0}</style>'''
 html+=f'''<h1>今年勇 × 任剑逍遥</h1><small>{time.strftime("%m-%d %H:%M")} 本地研究 · 服战已转写 {wars-pending}/{wars} · 画面扫描到片尾 {len(groups)} 场，其中排位 {cnt["150排位"]}/127，跨服 {cnt["150跨服"]}/112 · {frames} 帧 · {recognized} 个回合读数</small>
<header><b>今年勇 · {note['当前指挥']['今年勇']}</b>　165 至 167 届可见两种转火条件。逆风先压能继续造成断魂的输出，顺风先拿宠物优势，出现可收掉的血线再转人。168 届另见卡拉反打。<br>
<b>任剑逍遥 · {note['当前指挥']['任剑逍遥']}</b>　162、163、166 届的进攻分别受补宠空档、先手与保护干扰。可借鉴集中行动打突破口，起点杀前逐人复核能否出手，留一个备选清宠目标。<br><small>{note['来源']} 上述是队伍样本。装备、腰带、套装与特技归属未核实的均为未知。门派技能、变身卡、阵技不记入装备特技。</small></header>
<input type=search placeholder="查队伍、昵称、门派、届次、动作或回合" oninput="for(const x of document.querySelectorAll('details,li,#clips p')) x.hidden=!x.textContent.toLowerCase().includes(this.value.trim().toLowerCase())">
<h2>官方首发 · {len(rows)*5} 条出战记录</h2>{''.join(rows)}
<h2>解说与画面对照</h2><div id=clips>{clips}</div>
<h2>实战选择 · 一人一手</h2><header>
<b>今年勇 · 167 届</b>　R9 拿到宠物优势再动五庄。R13 灵月意外掉血，R14 接孤立再收人。对应到指挥席，低血须看当前可信上界，已抬回就转宠。<br>
<b>任剑 · 162 届</b>　R1 首发宠集中压方寸。R3 两人补宠时天策被抢先击倒。对应到指挥席，主攻血低时留一人保护，不能把补刀和保人都交给同一个位置。<br>
<b>任剑 · 171 届</b>　R6、R23 解说提及灵月与反制。对应到指挥席，识别到施法者就提示控人，法系先核保护图标。<br>
<b>两队交手</b>　<a href="https://www.bilibili.com/video/BV15ySAzCE5D/?t=400">半决赛 R6</a> 法防让双法受限。<a href="https://www.bilibili.com/video/BV15ySAzCE5D/?t=655">R10</a> 解说关注保魔天宫出手。<a href="https://www.bilibili.com/video/BV1PKss6kEfW/?t=4600">年度决赛 R53</a> 解说讨论继续清宠能否替代追杀天宫，这是赛后推演。
</header><h2>自动抽样 · 逐回合回看</h2><small>回合号经重复读取，缺帧和误识别仍可能发生。左右从上到下编号，与指挥席号位独立。24 秒转写窗口可能跨回合，关键词只供跳转。复盘问题由规则生成，不代表原队语音或已经执行。橙条与数字交叉筛查后保留重复值，差额可能包含多次动作，未自动用于拟合。</small>{''.join(groups)}
<h2>区服检索 · {len(regions)} 条线索</h2><small>由标题和开场转写生成，含同音字，需回看片头确认参赛身份。</small><ul>{''.join(regions)}</ul>'''
 if gaps:html+='<h2>原片音轨缺口</h2><small>局部没有连续音频，前后分别转写，以下缺口不作战术归因。</small><p>'+'</p><p>'.join(gaps)+'</p>'
 dest=ROOT/'对局'/'实战研究'/'战队档案.html'
 tmp=dest.with_suffix('.'+str(os.getpid())+'.tmp');tmp.write_text(html,'utf8');tmp.replace(dest)
 print(cnt,frames,recognized,wars-pending,len(regions))
if __name__=='__main__':build()
