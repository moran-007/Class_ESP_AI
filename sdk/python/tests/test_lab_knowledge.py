import json, tempfile, unittest
from pathlib import Path
from ai_robot.knowledge import *

class KnowledgeTests(unittest.TestCase):
    def test_invalid_collection_and_chunk_options(self):
        for documents in ([],None,'text'):
            with self.assertRaises(ValueError):retrieve(documents,'question')
        for size in (0,-1,True,1.2,12001):
            with self.assertRaises(ValueError):split_document('title','body',size)
    def test_duplicate_normalized_sources_and_memory_json_rejected(self):
        with self.assertRaises(ValueError):retrieve({' title':'one','title':'two'},'one')
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'memory.json';p.write_text('{"name":"first","name":"second"}',encoding='utf-8')
            with self.assertRaises(ValueError):load_memory(p)
    def test_demo_retrieval(self):
        hits=retrieve(DEMO,'科技节在哪里举行？')
        self.assertIn('体育馆',hits[0].chunk.text)
        self.assertIn('举行',hits[0].terms)
    def test_other_queries(self):
        for question,expected in [('机器人比赛每组有几分钟展示时间？','三分钟'),('图书馆最多可以借几本书？','三本书'),('连接舵机之前应该做什么？','断电')]:
            self.assertIn(expected,retrieve(DEMO,question)[0].chunk.text)
    def test_no_match(self):
        self.assertEqual(retrieve(DEMO,'火星上有没有海洋？'),[])
        self.assertEqual(retrieve({},'科技节？'),[])
        self.assertIn('没有检索到',offline_answer([]))
    def test_chunk_and_limit(self):
        self.assertEqual([len(c.text) for c in split_document('长文','甲'*600+'\n\n乙')],[280,280,40,1])
        with self.assertRaises(ValueError):retrieve(DEMO,'题',6)
        with self.assertRaises(ValueError):validate_document('测试','甲'*12001)
    def test_edit(self):
        docs={'校园资料':'科技节举行地点是体育馆。'}
        self.assertIn('体育馆',retrieve(docs,'科技节举行地点')[0].chunk.text)
        docs['校园资料']='科技节举行地点是音乐厅。'
        self.assertIn('音乐厅',retrieve(docs,'科技节举行地点')[0].chunk.text)
    def test_memory_and_prompt(self):
        hits=retrieve(DEMO,'科技节在哪里举行？')
        memory={'机器人名称':'小星'}
        self.assertIn('小星',build_prompt('科技节在哪里举行？',hits,memory))
        self.assertNotIn('小星',build_prompt('科技节在哪里举行？',hits))
        self.assertNotIn('体育馆',plain_prompt('科技节在哪里举行？'))
        self.assertIn('资料不足',build_prompt('火星上有没有海洋？',[]))
        self.assertIn('不是大模型',offline_answer(hits))
    def test_memory_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'memory.json';p.write_text(json.dumps({'机器人名称':'小星'},ensure_ascii=False),encoding='utf-8');self.assertEqual(load_memory(p),{'机器人名称':'小星'})
            p.write_text('{"key":42}',encoding='utf-8')
            with self.assertRaises(ValueError):load_memory(p)
    def test_utf8_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'doc.txt';p.write_text('科技节',encoding='utf-8-sig');self.assertEqual(read_text(p),'科技节')
            with self.assertRaises(ValueError):read_text(p,2)
    def test_citation(self):
        h=retrieve(DEMO,'科技节在哪里举行？')
        self.assertIn('仍需',citation_status('体育馆[S1]',h))
        self.assertIn('不存在',citation_status('体育馆[S99]',h))
        self.assertIn('未检测',citation_status('体育馆',h))
