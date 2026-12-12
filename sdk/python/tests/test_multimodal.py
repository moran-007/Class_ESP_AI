"""Evidence is text; only the explicit local VLM request carries pixels."""
import base64
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
import threading
import unittest

import numpy as np
from PIL import Image
from ai_robot import multimodal as core


class MultimodalTests(unittest.TestCase):
    def test_audio_evidence_and_source_isolation(self):
        model = core.demo_sound_model()
        audio = core.sound.synth('clap',np.random.default_rng(2026))
        result = core.sound_result(audio,model,'合成演示','合成训练')
        self.assertEqual(result['label'],'拍手声')
        with self.assertRaises(ValueError): core.sound_result(audio,model,'真实ESP32麦克风','合成训练')
        evidence = core.evidence(audio=result,transcript='人工说法')
        prompt = core.build_prompt('有什么证据？',evidence)
        self.assertIn('人工说法',prompt)
        self.assertNotIn('images',prompt)
        self.assertIn('固定模板',core.offline_summary(evidence))
        pcm = core.pcm(np.full((48000,2),.5))
        self.assertEqual(len(pcm), 48000*2)
        self.assertEqual(int(np.frombuffer(pcm,dtype='<i2')[0]),16384)

    def test_real_jpeg_and_local_http_response(self):
        payload = core.vlm_payload(np.zeros((480,640,3),dtype=np.uint8),'描述画面','gemma3:4b')
        raw = base64.b64decode(payload['messages'][0]['images'][0],validate=True)
        self.assertEqual(Image.open(io.BytesIO(raw)).size,(640,480))
        received = []
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                received.append((self.path,json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
                data=json.dumps({'done':True,'message':{'content':'合成HTTP回复'}}).encode()
                self.send_response(200); self.end_headers(); self.wfile.write(data)
            def log_message(self,*args): pass
        server=HTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
        try: self.assertEqual(core.local_vlm(payload,server.server_port),'合成HTTP回复')
        finally: server.shutdown(); server.server_close(); thread.join()
        self.assertEqual(received[0][0],'/api/chat')
        self.assertEqual(received[0][1],payload)

    def test_vlm_and_text_boundaries(self):
        frame=np.zeros((20,20,3),dtype=np.uint8)
        for model in ('remote/model','cloud-model','../bad','a\\b'):
            with self.subTest(model=model), self.assertRaises(ValueError): core.vlm_payload(frame,'x',model)
        for port in (True,0,65536,'11434'):
            with self.assertRaises(ValueError): core.local_vlm({},port)
        for question in ('','x'*801,True):
            with self.assertRaises(ValueError): core.build_prompt(question)
        with self.assertRaises(ValueError): core.build_prompt('x',{'raw':float('nan')})
        with self.assertRaises(ValueError): core.local_vlm({'model':'cloud','messages':[]})

    def test_local_http_rejects_redirect_duplicate_json_and_oversized_response(self):
        payload=core.vlm_payload(np.zeros((20,20,3),dtype=np.uint8),'描述','local-vision')
        calls=[]; mode=['redirect']
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                calls.append(self.path)
                self.rfile.read(int(self.headers['Content-Length']))
                if mode[0]=='redirect':
                    self.send_response(302); self.send_header('Location','/must-not-follow'); self.end_headers()
                else:
                    self.send_response(200); self.end_headers()
                    if mode[0]=='duplicate': self.wfile.write(b'{"done":true,"done":true,"message":{"content":"x"}}')
                    else: self.wfile.write(b' '*262145)
            def log_message(self,*args): pass
        server=HTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
        try:
            with self.assertRaises(RuntimeError): core.local_vlm(payload,server.server_port)
            mode[0]='duplicate'
            with self.assertRaises(ValueError): core.local_vlm(payload,server.server_port)
            mode[0]='oversized'
            with self.assertRaises(ValueError): core.local_vlm(payload,server.server_port)
        finally: server.shutdown(); server.server_close(); thread.join()
        self.assertEqual(calls,['/api/chat']*3)


if __name__=='__main__': unittest.main()
