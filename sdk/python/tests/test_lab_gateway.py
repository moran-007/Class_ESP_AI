"""Compatibility adapter checks against a local synthetic gateway only."""
import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ai_robot.lab_gateway import Gateway, GatewayError, Cooldown, retry_seconds


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.posts = []
        self.gets = []
        self.mode = 'ok'
        self.cancelled = False
        self.accepted = threading.Event()
        self.release = threading.Event()
        outer = self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def send_json(self, status, value, headers=None):
                body=json.dumps(value).encode()
                self.send_response(status)
                self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(body)))
                for k,v in (headers or {}).items(): self.send_header(k,v)
                self.end_headers(); self.wfile.write(body)
            def do_POST(self):
                body=self.rfile.read(int(self.headers['Content-Length']))
                outer.posts.append((self.path,self.headers['Content-Type'],body))
                if outer.mode == 'rate':
                    return self.send_json(429,{'error':'rate_limited'},{'Retry-After':'30'})
                if outer.mode == 'quota':
                    return self.send_json(429,{'error':{'code':'insufficient_quota'}},{'Retry-After':'30'})
                if outer.mode == 'block':
                    outer.accepted.set(); outer.release.wait(2)
                self.send_json(202,{'job_id':'a'*32})
            def do_GET(self):
                outer.gets.append(self.path)
                if outer.mode=='block_get':
                    outer.accepted.set(); outer.release.wait(2)
                if outer.mode=='cancel': outer.cancelled=True
                if outer.mode=='invalid':
                    return self.send_json(200,{'job_id':'a'*32,'status':'completed','answer_text':'answer'})
                self.send_json(200,{'job_id':'a'*32,'status':'completed',
                    'answer_text':'answer','recognized_text':'recognized','segment_count':0})
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.limiter=Cooldown(10)
        self.g=Gateway(f'http://127.0.0.1:{self.server.server_port}','class-01','fake-test-token',limiter=self.limiter)

    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join()

    def test_text_uses_one_submission_and_existing_sdk_protocol(self):
        self.assertEqual(self.g.ask('question'),'answer')
        self.assertEqual(self.posts[0][0],'/voice-api/v1/text-dialogue')
        self.assertEqual(json.loads(self.posts[0][2]),{'text':'question'})
        self.assertEqual(self.gets,['/voice-api/v1/jobs/'+'a'*32])
        self.assertEqual(self.g.last_job_id,'a'*32)
        with self.assertRaises(RuntimeError): self.g.ask('again')
        self.assertEqual(len(self.posts),1)

    def test_audio_reuses_dialogue_without_downloading_audio(self):
        pcm=b'\0\0'*32000
        self.assertEqual(self.g.recognize(pcm),'recognized')
        self.assertEqual(self.posts,[('/voice-api/v1/dialogue','audio/L16',pcm)])
        self.assertFalse(any(p.endswith('/audio') for p in self.gets))

    def test_rate_limit_header_is_retained_without_a_second_http_stack(self):
        self.mode='rate'
        with self.assertRaisesRegex(GatewayError,'429'): self.g.ask('question')
        self.assertGreater(self.limiter.until-time.monotonic(),25)
        with self.assertRaises(RuntimeError): self.g.ask('again')
        self.assertEqual(len(self.posts),1)

    def test_quota_has_sdk_error_code(self):
        self.mode='quota'
        with self.assertRaises(GatewayError) as raised: self.g.ask('question')
        self.assertEqual(raised.exception.code,'quota_exhausted')
        self.assertEqual(self.gets,[])

    def test_pre_cancelled_does_not_submit_or_reserve(self):
        with self.assertRaises(RuntimeError): self.g.ask('question',cancel=lambda:True)
        self.assertEqual(self.posts,[])
        self.assertEqual(self.limiter.until,0)

    def test_cancel_after_submission_keeps_id_and_resume_uses_get_only(self):
        self.mode='cancel'
        with self.assertRaises(GatewayError) as raised:
            self.g.ask('question',cancel=lambda:self.cancelled)
        self.assertEqual(raised.exception.code,'cancelled')
        self.assertEqual(raised.exception.job_id,'a'*32)
        self.assertEqual(self.g.last_job_id,'a'*32)
        self.mode='ok'; self.cancelled=False
        self.assertEqual(self.g.resume('a'*32),'answer')
        self.assertEqual(len(self.posts),1)
        self.assertEqual(len(self.gets),2)

    def test_audio_bounds_and_callback_types_are_checked_without_submission(self):
        for pcm in (b'',b'\0'*6399,b'\0'*320002,'data'):
            with self.assertRaises(ValueError): self.g.recognize(pcm)
        with self.assertRaises(ValueError): self.g.ask('question',cancel=None)
        with self.assertRaises(ValueError): self.g.ask('question',progress=None)
        self.assertEqual(self.posts,[])

    def test_retry_seconds_fallback(self):
        self.assertEqual(retry_seconds('30'),30)
        self.assertEqual(retry_seconds('not a date'),60)
        self.assertEqual(retry_seconds('-5'),0)

    def test_shared_limiter_rejects_overlapping_jobs_even_with_zero_interval(self):
        self.mode='block'
        limiter=Cooldown(0)
        first=Gateway(f'http://127.0.0.1:{self.server.server_port}','class-01','fake',limiter=limiter)
        second=Gateway(f'http://127.0.0.1:{self.server.server_port}','class-02','fake',limiter=limiter)
        outcomes=[]
        worker=threading.Thread(target=lambda:outcomes.append(first.ask('one')))
        worker.start()
        self.assertTrue(self.accepted.wait(2))
        try:
            with self.assertRaises(RuntimeError):second.ask('two')
        finally:
            self.release.set(); worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(outcomes,['answer'])
        self.assertEqual(len(self.posts),1)

    def test_invalid_task_snapshot_is_not_accepted_as_a_legacy_response(self):
        self.mode='invalid'
        with self.assertRaises(GatewayError) as raised:self.g.ask('question')
        self.assertEqual(raised.exception.code,'protocol_error')
        self.assertEqual(self.g.last_job_id,'a'*32)

    def test_progress_callback_failure_retains_accepted_task(self):
        def progress(message):
            if '任务号' in message:raise RuntimeError('callback stopped')
        with self.assertRaisesRegex(RuntimeError,'callback stopped'):
            self.g.ask('question',progress=progress)
        self.assertEqual(self.g.last_job_id,'a'*32)
        self.assertEqual(len(self.posts),1)

    def test_cancelled_resume_retains_supplied_task_id(self):
        with self.assertRaises(GatewayError) as raised:
            self.g.resume('b'*32,cancel=lambda:True)
        self.assertEqual(raised.exception.job_id,'b'*32)
        self.assertEqual(self.posts,[])

    def test_rejected_concurrent_resume_cannot_replace_active_task_id(self):
        self.mode='block_get'
        outcomes=[]
        worker=threading.Thread(target=lambda:outcomes.append(self.g.ask('question')))
        worker.start()
        self.assertTrue(self.accepted.wait(2))
        try:
            with self.assertRaises(RuntimeError):self.g.resume('b'*32)
            self.assertEqual(self.g.last_job_id,'a'*32)
        finally:
            self.release.set();worker.join(3)
        self.assertEqual(outcomes,['answer'])
        self.assertEqual(len(self.posts),1)
