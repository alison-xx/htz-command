"""本机快照、后台任务恢复与回合时效。无界面或游戏依赖。"""
import json
import os
from pathlib import Path
import threading
import time
from datetime import datetime


def decode(raw):
    obj = json.loads(raw)
    if not isinstance(obj, dict) or not isinstance(obj.get('rd'), int) or not 1 <= obj['rd'] <= 999:
        raise ValueError('回合异常')
    datetime.fromisoformat(obj['created'])
    if 'rate' not in obj or 'same' not in obj:
        raise ValueError('缺少账本配置')
    if 'schools' in obj and (not isinstance(obj['schools'],list) or len(obj['schools'])!=5):
        raise ValueError('阵容不完整')
    for team in (obj, obj.get('ours', obj)):
        if not isinstance(team, dict) or len(team['names']) != 5 or not isinstance(team['events'], list):
            raise ValueError('站位异常')
        for e in team['events']:
            if not (0 <= e['i'] < 5 and e['r'] >= 1 and isinstance(e['k'], str)):
                raise ValueError('动作异常')
    return obj


def atomic(path, data):
    tmp = path.with_suffix(path.suffix+'.tmp')
    with tmp.open('wb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)


class Journal:
    """每次只提交最新完整快照。写盘失败保留上次文件，在后台重试。"""
    def __init__(self, path):
        self.path = Path(path)
        self.backup = self.path.with_suffix('.backup.json')
        self.wake = threading.Event()
        self.lock = threading.Lock()
        self.pending = self.saved = None
        self.failure = self.notice = ''
        self.thread = None
        self.stop = False
        self.commits = 0
        self.last_ok = 0

    def load(self, factory):
        for path in (self.path, self.backup):
            try:
                raw = path.read_bytes()
                value = decode(raw)
                if path == self.backup:
                    self.notice = '已从备份恢复'
                return value
            except FileNotFoundError:
                continue
            except OSError:
                # 外部进程独占时不得把未读出的主存档覆盖为空账。
                if path == self.path and self.backup.exists():
                    self.notice='主存档被占用'
                    continue
                raise
            except (ValueError, KeyError, TypeError, AttributeError, IndexError):
                # 损坏原件先留档，不能由空账静默覆盖。
                path.rename(path.with_name(f'异常-{time.time_ns()}-{path.name}'))
                self.notice = '存档异常，原件已保留'
        return factory()

    def submit(self, state):
        raw = json.dumps(state, ensure_ascii=False, separators=(',', ':')).encode()
        with self.lock:
            if self.pending == raw or (self.pending is None and raw == self.saved):
                return
            self.pending = raw
            if self.thread is None:
                self.thread = threading.Thread(target=self._run, daemon=True, name='存档写入')
                self.thread.start()
            self.wake.set()

    def _run(self):
        delay = .05
        while True:
            self.wake.wait()
            self.wake.clear()
            with self.lock:
                data = self.pending
            if data is not None:
                try:
                    atomic(self.path, data)
                    atomic(self.backup, data)
                except OSError as exc:
                    self.failure = str(exc)
                    if self.stop:return
                    time.sleep(delay)
                    delay = min(2, delay*2)
                    self.wake.set()
                    continue
                with self.lock:
                    if data == self.pending:self.pending = None
                    self.saved = data
                    self.failure = ''
                    self.last_ok = time.monotonic()
                    self.commits += 1
                delay = .05
            if self.stop and self.pending is None:return

    def flush(self, seconds=2.5):
        deadline = time.monotonic()+seconds
        while self.pending is not None and time.monotonic()<deadline:
            time.sleep(.015)
        return self.pending is None

    def close(self):
        self.stop = True
        self.wake.set()
        if self.thread:self.thread.join(2.5)


class Supervisor:
    def __init__(self, alive, on_error):
        self.alive, self.on_error = alive, on_error
        self.failures = {}
        self.workers = {}

    def launch(self, name, job):
        def loop():
            attempt = 0
            while self.alive():
                start = time.monotonic()
                try:
                    job()
                except Exception:
                    self.on_error()
                if not self.alive():return
                attempt = 1 if time.monotonic()-start > 60 else attempt+1
                self.failures[name] = self.failures.get(name, 0)+1
                time.sleep(min(30, 2**min(5, attempt)))
        worker = threading.Thread(target=loop, daemon=True, name=name)
        self.workers[name] = worker
        worker.start()


def can_announce(s, age, following, active):
    return (active and following and 'schools' in s and age < 6
            and not s.get('partial') and not s.get('logGap')
            and (s['rd']==1 or s.get('reportRound',0)>=s['rd']-1))


def fresh_voice(item, session, rd, now):
    return item[0]==session and item[1]==rd and 0<=now-item[2]<4
