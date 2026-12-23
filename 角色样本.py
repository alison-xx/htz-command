"""按本机已核对的公开面板取样。图片与完整商品信息不进入模型。"""
from collections import defaultdict
from pathlib import Path
import csv
ROOT=Path(__file__).resolve().parent
def load_panels():
    groups=defaultdict(list)
    seen=set()
    for path in [ROOT/'对局/双场复盘/人物面板.csv',ROOT/'面板样本.csv']:
        if not path.exists():continue
        with path.open(encoding='utf-8-sig') as f:
            for row in csv.DictReader(f):
                if '画面等级或对象' in row and row['画面等级或对象']!='150':continue
                key=row['公开编号'];role=row.get('门派或面板倾向') or row.get('门派或流派估计')
                if key in seen or not role:continue
                hp=int(row.get('气血上限') or row.get('图示气血'))
                if 4000<=hp<=20000:
                    groups[role].append(hp);seen.add(key)
    # 未分流派者保留各方向，不将同门派全当作同一加点。
    for base,parts in [('五庄',('力五庄','封五庄')),('天宫',('高速天宫','力天宫','魔天宫')),('灵月',('高速灵月',)),('方寸',('高速方寸',))]:
        groups[base]=list(groups[base])+[v for p in parts for v in groups[p]]
    return dict(groups)
SAMPLES=load_panels()
MIXED={'五庄','天宫','天魔'}
def bounds(role):
    nums=SAMPLES.get(role,[])
    if len(nums)>=3:return min(nums),max(nums)
    if role in ('盘丝','普陀','地府','无量','灵月','佛门','封五庄','高速天宫'):return 8000,17000
    if role in ('魔王','龙宫','万兽','天策','无名','力天宫','魔天宫','力五庄'):return 6000,13000
    return 6000,17000
