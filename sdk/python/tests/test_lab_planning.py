import json, tempfile, unittest
from pathlib import Path
from ai_robot.planning import *

class RobotTests(unittest.TestCase):
    def test_light(self): self.assertEqual(apply(State(),offline('打开蓝灯')).color,'blue')
    def test_multi(self): self.assertEqual(apply(State(),offline('打开红灯，然后向左转，然后显示开心表情')),State('red',30,'happy'))
    def test_order(self): self.assertEqual(apply(State(),offline('打开红灯，然后关灯')).color,'off')
    def test_unknown(self):
        for s in ('不要开灯','打开蓝灯，然后运行Python代码','我想要一盏像天空一样的灯','转到180度'): self.assertEqual(parse_plan(offline(s)),[])
    def test_empty(self): self.assertEqual(apply(State(),encode([])),State())
    def test_range(self):
        for a in (29,151,True,90.0,'90',None):
            with self.assertRaises(ValueError): parse_plan(encode([{'action':'servo','angle':a}]))
    def test_bad_formats(self):
        for s in ('```json\n{}\n```','[]','{}','{"actions":[],"actions":[]}','{"actions":[{"action":"light","color":"red","pin":2}]}','{"actions":[{"action":"exec","code":"print(1)"}]}'):
            with self.assertRaises(ValueError):parse_plan(s)
    def test_max(self):
        with self.assertRaises(ValueError):parse_plan(encode([RULES['打开红灯']]*5))
    def test_atomic(self):
        st=State()
        with self.assertRaises(ValueError):apply(st,encode([RULES['打开红灯'],{'action':'servo','angle':180}]))
        self.assertEqual(st,State())
    def test_prompt(self):
        self.assertIn('天空',prompt('像天空一样的灯'))
        with self.assertRaises(ValueError):prompt(' '*5)
