"""12月22日两场固定回归资料。只读原账，线上使用通用规则。"""
from pathlib import Path
import csv,json
from 战术账本 import ledger,fmt,ordered_events
from 面板估算 import panel_estimate,infer
from 自动战术 import plan
root=Path('对局/双场复盘')
def original(n):
    return json.loads((root/'原账'/('第'+'一二'[n-1]+'场.json')).read_text(encoding='utf8'))
def reviewed(n):
    s=original(n)
    keep=[];amb=[]
    for e in s['events']:
        if n==1 and e['k']=='用药' and e.get('by')=='鹿力' and 18<=e['r']<=20:
            amb.append(dict(r=e['r'],by='鹿力',drug=e['drug'],line='R18 双方换宠，R19–20 多只同名。原归 2 号，暂缓。'))
        else:keep.append(e)
    if n==2:
        # 23:43:35 先有翼龙回血，随后 Cute 召唤鹿力。R18 敌方首行是本机2号。
        keep.append(dict(r=18,i=1,k='用药',drug='血还丹',by='仙兽翼龙',note='录像战况与23:43:35战报交叉推定'))
        keep.append(dict(r=24,i=4,k='用药',drug='血还丹',by='鹿力',note='R23末至R24仅5号见鹿力，23:53:20战报，推定'))
        for r,name,target in [(21,'还灵散','1号'),(23,'还灵散','5号')]:
            amb.append(dict(r=r,drug=name,by='鹿力',line='给'+target+'，多只同名，暂缓扣格'))
    s['events']=sorted(keep,key=lambda e:e['r'])
    s['unassignedMeds']=amb
    return s

def per_round(n,s,r):
    part=dict(s,rd=r,events=[e for e in s['events'] if e['r']<=r])
    if n==2:
        part['logGap']=min(19,r)
        part['partial']=r<=19 or r==26
    rows,forms=ledger(part)
    table=[]
    for i,p in enumerate(rows):
        blood,anger=panel_estimate(part,i,p)
        q=infer(part,i)
        hit,heal=p['rounds'].get(r,('—','—'))
        entries=[e for e in ordered_events(part) if e['r']==r and e['i']==i]
        skills='、'.join(e.get('label','') for e in entries if e['k']=='特技' and e.get('side','敌')=='敌')
        table.append([str(i+1)+' '+s['names'][i],hit,heal,p['turn'] if r in p['rounds'] else '—',p['net'] if p['received'] else '—',blood,anger,'≤'+fmt(p['med']),fmt(p['pet'])+'/7',fmt(p['kid'])+'/1',skills or '—',q['source']+' · '+q['basis']])
    extra=[f"{e['i']+1}号 {e.get('by') or '本人'}用{e['drug']}" for e in part['events'] if e['k']=='用药' and e['r']==r]
    extra.extend(q['by']+'用'+q['drug']+'（暂缓扣格）' for q in s['unassignedMeds'] if q['r']==r)
    return dict(rows=table,meds=extra,old=s.get('calls',{}).get(str(r),'未留口令'),tip=plan(part,rows,forms),yy=s.get('yyRounds',{}).get(str(r),[])[:4])
def generate():
    data=[]
    with (root/'逐轮明细.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow('场次 回合 号位 本轮受伤 本轮实回 本轮净扣 累计净扣 估血 估怒 未占药格上限 宝宝 孩子 当轮技能 依据'.split())
        for n in (1,2):
            s=reviewed(n)
            photos=json.loads((root/('录像'+str(n))/'索引.json').read_text(encoding='utf8'))
            rounds=[]
            for r in range(1,s['rd']+1):
                rec=per_round(n,s,r)
                rec['pics']=[p['file'] for p in photos if p['r']==r]
                assert rec['pics'],(n,r)
                for row in rec['rows']:w.writerow([n,r]+row)
                rounds.append(rec)
            data.append(rounds)
            (root/f'复核账{n}.json').write_text(json.dumps(s,ensure_ascii=False,indent=1),encoding='utf8')
            print(n,len(rounds),len(photos),sum(e['k']=='用药' for e in s['events']),len(s['unassignedMeds']))
    template=Path('双场复盘模板.html').read_text(encoding='utf-8-sig')
    (root/'复盘.html').write_text(template.replace('__DATA__',json.dumps(data,ensure_ascii=False).replace('<',r'\u003c')),encoding='utf8')
if __name__=='__main__':generate()
