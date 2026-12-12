import json, tempfile, unittest
from pathlib import Path
from ai_robot.agent import *
from ai_robot.knowledge import DEMO

class CoreTests(unittest.TestCase):
    def test_reply_requires_valid_utf8(self):
        with self.assertRaises(ValueError):parse('{"reply":"\\ud800","actions":[]}')
    def test_unknown_permissions_and_non_finite_json_rejected(self):
        for allowed in ('light', ['exec'], [False]):
            with self.assertRaises(ValueError):parse(render({'reply':'','actions':[]}),allowed)
        with self.assertRaises(ValueError):parse('{"reply":"x","actions":[],"other":NaN}')
    def test_invalid_world_and_question_rejected(self):
        with self.assertRaises(ValueError):build('question',{}, {}, World(adc=True))
        with self.assertRaises(ValueError):local_plan(42,[],False)
    def test_actions(self):
        w,logs=execute(World(),local_plan('打开蓝灯，然后向左转，然后显示开心表情',[],False));self.assertEqual((w.robot.color,w.robot.angle,w.robot.expression),('blue',30,'happy'));self.assertEqual(len(logs),3)
    def test_sensor(self):
        w,logs=execute(World(adc=765),local_plan('读取传感器，然后显示文字：你好',[],False));self.assertIn('765',logs[0]);self.assertEqual(w.display,'你好')
    def test_atomic(self):
        w=World();raw=render({'reply':'test','actions':[{'action':'light','color':'red'},{'action':'servo','angle':180}]})
        with self.assertRaises(ValueError):execute(w,raw)
        self.assertEqual(w.robot.color,'off')
    def test_permission(self):
        with self.assertRaises(ValueError):parse(local_plan('向左转',[],False),('light',))
    def test_malformed(self):
        for raw in ['```json {} ```','{"reply":"a","reply":"b","actions":[]}',render({'reply':'','actions':[{'action':'servo','angle':True}]}),render({'reply':'','actions':[{'action':'exec','code':'print(1)'}]}),render({'reply':'','actions':[{'action':'show_text','text':'x'*41}]})]:
            with self.subTest(raw=raw),self.assertRaises(ValueError):parse(raw)
    def test_unknown(self):self.assertEqual(parse(local_plan('打开蓝灯，然后执行任意代码',[],False))['actions'],[])
    def test_retrieval(self):
        p,h=build('科技节在哪里举行？',DEMO,{},World());self.assertIn('体育馆',h[0].chunk.text);self.assertIn('体育馆',p)
    def test_memory(self):
        p,_=build('你好',DEMO,{'机器人名称':'小星'},World(),use_knowledge=False);self.assertIn('小星',p);self.assertNotIn('体育馆',p)
        p,_=build('你好',DEMO,{},World(),use_knowledge=False);self.assertNotIn('小星',p)
    def test_bounds(self):
        with self.assertRaises(ValueError):parse(render({'reply':'','actions':[{'action':'read_sensor'}]*5}))
    def test_empty(self):self.assertEqual(execute(World(),render({'reply':'资料不足','actions':[]})),(World(),[]))
