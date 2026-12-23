"""可在无游戏、无 YY 的环境下运行；全程使用临时存档。"""
import tempfile
import time
import unittest
from unittest.mock import patch
from pathlib import Path
import threading

from 运行保障 import Journal, Supervisor, can_announce, fresh_voice, decode, atomic
from 复盘中心 import turn_data
from 临场视图 import cues, team_text
from 战术账本 import initial, ledger


class Product(unittest.TestCase):
    def test_burst_and_restart(self):
        with tempfile.TemporaryDirectory() as d:
            file=Path(d)/'当前.json'
            j=Journal(file)
            state=initial()
            for r in range(1,101):
                state['rd']=r
                j.submit(state)
            self.assertTrue(j.flush())
            j.close()
            self.assertEqual(decode(file.read_bytes())['rd'],100)
            file.write_bytes(b'{')
            recovered=Journal(file)
            self.assertEqual(recovered.load(initial)['rd'],100)
            self.assertTrue(list(Path(d).glob('异常-*')))
            self.assertIn('恢复',recovered.notice)

    def test_disk_retry(self):
        with tempfile.TemporaryDirectory() as d:
            j=Journal(Path(d)/'当前.json')
            blocked=threading.Event()
            def write(path,raw):
                if not blocked.is_set():
                    blocked.set()
                    raise PermissionError('占用')
                atomic(path,raw)
            with patch('运行保障.atomic',side_effect=write):
                j.submit(initial())
                self.assertTrue(blocked.wait(1))
                j.submit(dict(initial(),rd=9))
                self.assertTrue(j.flush())
                self.assertEqual(j.failure,'')
                self.assertEqual(decode(j.path.read_bytes())['rd'],9)
                j.close()

    def test_voice(self):
        state=dict(initial(),schools=['待辨']*5,rd=4,reportRound=3)
        self.assertTrue(can_announce(state,.5,True,True))
        self.assertFalse(can_announce(state,6,True,True))
        self.assertFalse(can_announce(dict(state,partial=True),1,True,True))
        self.assertFalse(can_announce(dict(state,logGap=3),1,True,True))
        self.assertFalse(fresh_voice((1,4,10,'旧指令'),1,5,11))
        self.assertFalse(fresh_voice((1,4,10,'旧指令'),1,4,14))

    def test_rage_after_action(self):
        from 分位指挥 import current_rage
        s=dict(rd=2,shift={'2':{'0':95}},shiftReadings=[dict(r=2,i=0,rage=95,actor='队员甲',ts=10)],
               ours=dict(actors={'0':'队员甲'},events=[]))
        s['ours']['events'].append(dict(r=2,i=0,k='用药',by='宠甲',ts=11))
        self.assertEqual(current_rage(s,0),95)
        s['ours']['events'].append(dict(r=2,i=0,k='特技',ts=12))
        self.assertIsNone(current_rage(s,0))

    def test_worker_restart(self):
        end=threading.Event();errors=[]
        guard=Supervisor(lambda:not end.is_set(),lambda:errors.append(1))
        def job():
            if not errors:raise RuntimeError()
            end.set()
        guard.launch('测试',job)
        self.assertTrue(end.wait(4))
        self.assertEqual(guard.failures,{'测试':1})

    def test_decisions(self):
        st=initial()
        st.update(rd=2,schools=['五庄','普陀','灵月','鬼谷','魔王'],events=[
            dict(r=1,i=1,k='倒地'),dict(r=2,i=1,k='复活',v='1600')])
        state,enemy,_,_,_=turn_data(st,1)
        self.assertEqual(enemy[1][5],'倒地 · 0')
        self.assertEqual(len(st['events']),2)
        self.assertIn('倒地',cues(state,ledger(state)[0],None,[100]*5)[0][0])
        self.assertIn('低血',cues(state,ledger(state)[0],None,[100,20,100,100,100])[0][0])
        jobs=dict(goal='保人',actions=[dict(title=str(i),act='保护',petType='盾宠',pet='防御') for i in range(5)])
        self.assertEqual(len(team_text(st,jobs,0).splitlines()),2)
        self.assertEqual(len(team_text(st,jobs).splitlines()),6)

    def test_combat_chain(self):
        from 自动战术 import parse
        from 面板估算 import infer
        from 战况识别 import Reader
        t='队员甲受到了2400点伤害，队员甲倒地了，队员乙对队员甲使用了[九转还魂丹]，队员甲恢复了1600点气血，队员甲受到了700点伤害，因此增加了10点愤怒'
        for parts in ([t],Reader.combat_lines(t)):
            st=initial()
            st['events']=[e for part in parts for e in parse(part,{'队员甲':0,'队员乙':1},1)]
            tr=[];q=infer(st,0,trace=tr)
            self.assertEqual((q['hp'],q['rage'],q['down']),((900,900),(10,10),False))
            self.assertEqual([z['event']['k'] for z in tr],['伤害','倒地','复活','伤害','加怒'])
            p,actor=ledger(st)[0][:2]
            self.assertEqual((p['lifeNet'],p['net'],actor['used'][0]),(700,1500,1))

    def test_rise_boundaries(self):
        from 面板估算 import infer
        st=initial()
        def ev(k,v='',**kw):return dict(k=k,v=v,i=0,r=1,**kw)
        st['events']=[ev('复活',riseRage='40'),ev('加怒','12'),ev('回血','800')]
        self.assertEqual(infer(st,0)['rage'],(52,52))
        st['events']=[ev('回血','600',ts=1,note='战况自动'),ev('拉起待核',ts=2)]
        self.assertTrue(ledger(st)[0][0]['pendingRaise'])
        st['events'][0]['note']='飘字双帧估计'
        self.assertEqual(infer(st,0)['hp'],(600,600))
        st['events'].append(ev('校准',values=dict(hp='0')))
        self.assertTrue(ledger(st)[0][0]['down'])
        st['events'].append(ev('校准',values=dict(hp='?',rage='?')))
        self.assertFalse(infer(st,0)['down'])
        self.assertEqual(infer(st,0)['rage'],(0,150))

    def test_report_gap(self):
        from 战报跟踪 import enqueue,close_gap
        from collections import deque
        q=deque(maxlen=2);seq=0
        for sig in [11,22,22,22]:seq=enqueue(q,seq,(1,2,3),None,1,sig)
        self.assertEqual([e[4] for e in q],[11,22])
        st=dict(missingRounds=[2,3],logGap=3,overflowRound=1,actors={'0':'队员甲'},events=[dict(r=3,i=0,k='伤害',v='123',note='战况自动')])
        self.assertFalse(close_gap(st,3,'补尾',[],[],['正文']))
        self.assertFalse(close_gap(st,3,'双标题补尾',[],[],['正文']))
        self.assertTrue(close_gap(st,3,'双标题补尾',[],[],['队员甲受到了123点伤害']))
        self.assertEqual(st['logGap'],2)
        self.assertFalse(close_gap(st,2,'双标题补尾',[],[],['待识别']))

    def test_followup_rescue(self):
        from 分位指挥 import assignments
        st=initial()
        us=initial()
        st.update(rd=3,schools=['魔王']*5,names=['魔王']*5,ours=us)
        us.update(schools=['普陀','灵月','五庄','魔王','龙宫'],events=[
            dict(r=2,k='出宠',i=0,petname='盾宠'),
            dict(r=2,k='复活',v='800',i=3),dict(r=3,k='倒地',i=3)])
        result=assignments(st,ledger(st)[0])
        self.assertIn('尾速',result['goal'])
        self.assertFalse(any(x.get('petDrug')=='九转' for x in result['actions']))
        us['events']=us['events'][:1]+us['events'][2:]+[dict(r=3,i=i,k='本人行动') for i in (0,1)]
        result=assignments(st,ledger(st)[0])
        self.assertIn('我1宠',result['goal'])
        self.assertEqual(result['actions'][0]['petTarget'],3)

    def test_archives(self):
        files=list(Path('对局').glob('20*-*.json'))
        if not files:self.skipTest('本机没有历史战报')
        total=0
        for path in files:
            source=decode(path.read_bytes())
            for r in range(source.get('start',1),source['rd']+1):
                s,enemy,calls,derived,events=turn_data(source,r)
                self.assertTrue(all(e['r']<=r for e in s['events']))
                self.assertTrue(all(row[1]-row[2]==row[3] for row in enemy))
                if calls:self.assertEqual(len(calls['actions']),5)
                total+=1
        print('逐轮复盘',len(files),'场',total,'轮')


if __name__=='__main__':unittest.main()
