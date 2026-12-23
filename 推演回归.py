"""离线检查，测试使用虚构凭据，不发起计费请求。"""
import json
import unittest
from unittest.mock import patch
from 推演引擎 import Live, GPT, FIELDS, AdviceError, checked, deepseek, parse_reply
from 推演面板 import demo

class AdviceTests(unittest.TestCase):
    def test_round(self):
        a=Live()
        def tick(r,sig,t):
            return a.update((1,2,'test',r),sig,GPT,'自动',demo,t)
        with patch('推演引擎.threading.Thread') as thread:
            tick(1,'a',0);tick(1,'a',1)
            old=a.token
            tick(1,'b',2)
            a.out.put((old,{'goal':'旧局面'},'',1))
            self.assertIsNone(tick(1,'b',3))
            self.assertIsNone(a.result)
            tick(2,'b',4);tick(2,'b',5)
            a.out.put((old,{'goal':'跨轮'},'',1))
            a.out.put((a.token,{'goal':'有效'},'',2))
            self.assertEqual(tick(2,'b',7)['goal'],'有效')
            self.assertIsNone(tick(2,'b',8))
            self.assertEqual(thread.call_count,2)
            tick(3,'c',9);tick(3,'c',10);tick(3,'c',31)
            self.assertFalse(a.running)
            self.assertIsNone(a.result)

    def test_rules(self):
        p=demo()
        a={k:'打敌一／丢九转' for k in FIELDS}
        p['我'][0]['人物']='已动'
        self.assertEqual(checked(a,p)['slot1'],'已动／在场待核')
        with self.assertRaises(AdviceError):checked(dict(a,why='双法'),p)
        p['敌'][0]['状态']='倒地'
        with self.assertRaises(AdviceError):checked(dict(a,goal='集火敌一'),p)
        with self.assertRaises(AdviceError):parse_reply('{}')

    def test_deepseek(self):
        with patch('推演引擎.http.client.HTTPSConnection') as client:
            conn=client.return_value
            res=conn.getresponse.return_value
            res.status=200
            res.read.return_value=json.dumps({'choices':[{'message':{'content':'{}'}}]}).encode()
            self.assertEqual(deepseek('deepseek-flash','示例','test-value',5),'{}')
            client.assert_called_once_with('api.deepseek.com',timeout=5)
            method,url,raw,headers=conn.request.call_args.args
            self.assertEqual((method,url),('POST','/chat/completions'))
            self.assertNotIn('test-value',raw.decode())
            self.assertEqual(json.loads(raw)['response_format'],{'type':'json_object'})
            for code in (401,402,429,500):
                res.status=code
                with self.assertRaises(AdviceError) as err:deepseek('deepseek-v4-pro','示例','test-value',5)
                self.assertNotIn('test-value',str(err.exception))

if __name__=='__main__':unittest.main()
