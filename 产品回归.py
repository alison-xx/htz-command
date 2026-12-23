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

    def battle(self, rd, gap=None):
        """双方阵容齐全、每轮双方都有出手和受击。缺轮的正文完全没有读到。"""
        from 自动战术 import seed
        roster=['魔王','五庄','灵月','普陀','龙宫']
        teams=[]
        for side in '敌我':
            t=initial()
            t.update(rd=rd,schools=roster[:],names=roster[:],autoEst=True,start=1,actors={str(i):side+f'方{i}号' for i in range(5)})
            t['events']=list(seed(roster,1))
            for r in range(1,rd):
                if r==gap:continue
                for i in range(5):
                    t['events']+=[dict(r=r,i=i,k='本人行动',label='出手',ts=r*60+i,note='战况自动'),
                                  dict(r=r,i=i,k='伤害',v='300',ts=r*60+i+.5,note='战况自动')]
            teams.append(t)
        s,s['ours']=teams[0],teams[1]
        s.update(reportRound=rd-1,partial=False)
        if gap:s.update(missingRounds=[gap],logGap=gap)
        return s

    def test_gap_is_local(self):
        from 分位指挥 import assignments
        from 面板估算 import infer
        goal=lambda s:assignments(s,ledger(s)[0])['goal']
        for rd in (4,5,10):
            s=self.battle(rd,3)
            # 紧接着的一轮仍不派定点目标，之后恢复。
            self.assertEqual('待核' in goal(s),rd==4,rd)
            self.assertEqual(can_announce(s,1,True,True),rd!=4)
            q=infer(s,0)
            self.assertTrue(q['weak_hp'] and q['weak_rage'])
        self.assertIn('待核',goal(dict(s,partial=True)))
        # 残缺血怒不用于点杀，读到起身实回后该人恢复。
        s['events']+=[dict(r=9,i=0,k='倒地',ts=590),dict(r=9,i=0,k='复活',v='900',ts=591)]
        self.assertFalse(infer(s,0)['weak_hp'])
        self.assertIn('点杀敌1',goal(s))
        self.assertIn('R3有漏报',assignments(s,ledger(s)[0])['why'])

    def test_raised_during_gap(self):
        from 分位指挥 import assignments
        from 面板估算 import infer
        for gap,down in ((3,False),(None,True)):
            s=self.battle(6,gap)
            s['events']=[e for e in s['events'] if e['i'] or e['r']<2]+[dict(r=2,i=0,k='倒地',ts=125),
                dict(r=5,i=0,k='特技',side='敌',label='四灵诀',v='',ts=300,note='战况自动')]
            self.assertEqual(ledger(s)[0][0]['down'],down)
            if gap:
                self.assertEqual(infer(s,0)['rage'],(0,102))  # 怒气未知，再扣四灵诀的下限 48
                self.assertNotIn('起身',assignments(s,ledger(s)[0])['goal'])

    def test_overflow_recovers(self):
        from 战报跟踪 import close_gap
        st=dict(missingRounds=[],overflowRounds=[4,5],logGap=5,actors={'0':'队员甲'},events=[dict(r=5,i=0,k='伤害',v='123',note='战况自动')])
        self.assertTrue(close_gap(st,5,'双标题补尾',[],[],['队员甲受到了123点伤害']))
        self.assertEqual((st['overflowRounds'],st['logGap']),([4],4))
        self.assertTrue(close_gap(st,4,'双标题补尾',[1],[],['正文']))
        self.assertEqual(st['logGap'],0)

    def test_replay_gap(self):
        s=self.battle(8,3);s['overflowRounds']=[6];s['logGap']=6
        got=[(turn_data(s,r)[0]['logGap'],turn_data(s,r)[0]['partial']) for r in (2,3,4,6,7)]
        self.assertEqual(got,[(0,False),(3,True),(3,False),(6,True),(6,False)])

    def test_same_damage_across_pages(self):
        from 自动跟读 import Match
        def hits(*pages):
            m=Match();m.aliases={'队员甲':0,'队员乙':1};out=[]
            for p in pages:out+=m.lines(p,2)[0]
            return [(e['i'],e['v']) for e in out if e['k']=='伤害']
        a,b,c,d='队员甲受到了500点伤害','队员乙受到了300点伤害','队员乙受到了310点伤害','队员乙受到了320点伤害'
        # 前一击滚出屏幕后又有同额受击，要记两次。
        self.assertEqual(hits([a,b,c],[b,c,a]).count((0,'500')),2)
        self.assertEqual(hits([a,b,c],[b,c,a],[c,a,d]).count((0,'500')),2)
        # 同一屏重读、识别标点变化、回翻再滚下来都不重复记。
        self.assertEqual(hits([a,b,c],[a,b,c]).count((0,'500')),1)
        self.assertEqual(hits([a,b,c],[a+'，',b,c]).count((0,'500')),1)
        self.assertEqual(hits([a,b,c],[b,c,d],[a,b,c],[b,c,d]),[(0,'500'),(1,'300'),(1,'310'),(1,'320')])
        # 断页后接不上，维持原来的保守去重。
        self.assertEqual(hits([a,b,c],[d,a]).count((0,'500')),1)
        # 首行被上缘截断仍能接上。
        self.assertEqual(hits([a,b,c,d],[b[3:],c,d,a]).count((0,'500')),2)

    def test_tail_pages(self):
        from 自动跟读 import Match
        from 战报跟踪 import backfill
        a,b,c,d='队员甲受到了500点伤害','队员乙受到了300点伤害','队员乙受到了310点伤害','队员乙受到了320点伤害'
        m,n=Match(),Match();m.aliases={'队员甲':0,'队员乙':1}
        st=dict(events=m.lines([a,b,c],2)[0],ours=dict(events=[]))
        for tail in ([b,c,a],[b,c,a,d],[a,b,c,a,d]):backfill(st,m,n,tail,2,100)
        self.assertEqual([e['v'] for e in st['events']],['500','300','310','500','320'])

    def test_undo_manual_only(self):
        from 运行保障 import Undo
        s=initial();u=Undo()
        mine=dict(r=1,i=0,k='伤害',v='500');auto=dict(mine,note='战况自动')
        s['events']+=[mine];u.add(s,mine);s['events']+=[auto];s['reportRound']=4
        self.assertIs(u.pop(),mine)
        self.assertEqual((s['events'],s['reportRound']),([auto],4))
        self.assertIsNone(u.pop())
        s['names'][2]='魔王';u.add(s,None,names={2:'三号'},rate='',same=False)
        self.assertEqual(u.pop(),{})
        self.assertEqual(s['names'][2],'三号')

    def test_new_battle(self):
        from 运行保障 import BattleGate
        old=['魔王','五庄','灵月','普陀','龙宫'];new=['盘丝','方寸','灵月','普陀','龙宫']
        def run(seen,rd=2,idle=60,restarted=False):
            g=BattleGate();g.wait(0)
            return [g.observe(rd,12,old,seen,idle+n,restarted) for n in range(4)]
        self.assertEqual(run(new),[False,False,True,True])
        self.assertFalse(any(run(old)))            # 12 误读成 2
        self.assertFalse(any(run(['盘丝']+old[1:])))  # 单个门派认错
        self.assertFalse(any(run(['待辨']+new[1:])))
        self.assertFalse(any(run(new,idle=3)))
        self.assertFalse(any(run(new,rd=9)))
        self.assertTrue(run(new,idle=0,restarted=True)[-1])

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
