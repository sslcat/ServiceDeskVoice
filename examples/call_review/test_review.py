"""Offline contract tests. Only test_pipe starts loopback servers."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import asyncio
import json
from pathlib import Path
import tempfile
import time
import unittest

import httpx

from api import application, dispatch
from demo import servers, workload
from events import Receiver, fixture, signature, route_input
from queue_store import Queue, Conflict


class QueueTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / 'jobs.sqlite'
        self.t = 100.
        self.q = Queue(self.db, lambda: self.t)
        self.key = 'demo-100'

    def put(self, key=None):
        return self.q.enqueue(key or self.key, 'fingerprint', 'hours')

    def test_concurrent_enqueue_and_claim(self):
        with ThreadPoolExecutor(max_workers=6) as pool:
            self.assertEqual(sum(pool.map(lambda _: self.put(), range(12))), 1)
            claims = list(filter(None, pool.map(lambda _: self.q.claim(), range(12))))
        self.assertEqual(len(claims), 1)
        self.assertTrue(self.q.finish(claims[0], 'hours'))
        self.assertFalse(self.put())
        self.assertEqual(len(self.q.report()[0]['events']), 3)

    def test_conflict_before_dispatch(self):
        self.put()
        with self.assertRaises(Conflict):
            self.q.enqueue(self.key, 'replaced', 'hours')

    def test_conditional_finish(self):
        self.put()
        c = self.q.claim()
        self.assertFalse(self.q.finish(dict(c, owner='wrong'), 'hours'))
        self.assertTrue(self.q.finish(c, 'hours'))
        self.assertFalse(self.q.finish(c, 'handoff'))
        self.assertEqual(self.q.report()[0]['outcome'], 'hours')

    def test_outcome_allow_list(self):
        self.put()
        with self.assertRaises(ValueError):
            self.q.finish(self.q.claim(), 'unexpected')

    def test_restart_and_reclaim(self):
        self.put()
        old = self.q.claim()
        new_queue = Queue(self.db, lambda: self.t)
        self.assertIsNone(new_queue.claim())
        self.t += 8
        self.assertFalse(self.q.finish(old, 'hours'))
        new = new_queue.claim()
        self.assertNotEqual(old['owner'], new['owner'])
        self.assertFalse(self.q.finish(old, 'handoff'))
        self.assertTrue(new_queue.finish(new, 'hours'))
        self.assertEqual(self.q.report()[0]['events'][2], ['lease expired', 1])

    def test_dead_lease_does_not_starve_another(self):
        self.put()
        for _ in range(3):
            self.assertTrue(self.q.claim())
            self.t += 9
        self.put('demo-200')
        self.assertEqual(self.q.claim()['id'], 'demo-200')
        self.assertEqual(self.q.report()[-1]['state'], 'dead')

    def test_delayed_retry_and_dead_letter(self):
        self.put()
        for delay in (1, 2, 4):
            self.assertTrue(self.q.finish(self.q.claim()))
            self.t += delay - .01
            self.assertIsNone(self.q.claim())
            self.t += .01
        self.assertIsNone(self.q.claim())
        self.assertEqual(self.q.report()[0]['state'], 'dead')

    def test_downstream_invalid_responses(self):
        self.put()
        for response in [httpx.Response(503), httpx.Response(200, text='broken'),
                         httpx.Response(200, json={'event':'demo-200','intent':'hours'})]:
            with httpx.Client(base_url='http://local', transport=httpx.MockTransport(lambda _: response)) as desk:
                self.assertTrue(dispatch(self.q, desk))
                self.t += 5
        self.assertEqual(self.q.report()[0]['state'], 'dead')
        self.assertIsNone(self.q.report()[0]['outcome'])

    def test_log_is_bounded(self):
        for i in range(101):
            self.put(f'demo-{i}')
        runs = self.q.report()
        self.assertEqual(len(runs), 100)
        self.assertEqual((runs[0]['id'], runs[-1]['id']), ('demo-100','demo-1'))

    def test_route_vocabulary(self):
        self.assertEqual(route_input('HUMAN agent AGENT or person?'), 'human agent person')
        self.assertEqual(route_input('personal openness'), 'unclear')


class HooksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receiver = Receiver()
        cls.addClassCleanup(cls.receiver.close)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name)
        self.q = Queue(self.db / 'queue.sqlite')
        self.app = application(self.receiver, self.q)
        self.raw = fixture('demo-7', 'Hours for orbit-5678?')

    def request(self, method, path, **kwargs):
        async def visit():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                         base_url='http://local') as client:
                return await client.request(method, path, **kwargs)
        return asyncio.run(visit())

    def post(self, raw=None, signed=None, mime='application/json'):
        raw = self.raw if raw is None else raw
        sig = signature(raw,self.receiver.secret) if signed is None else signed
        return self.request('POST', '/hooks/post-call',content=raw,
                                headers={'content-type':mime,'elevenlabs-signature':sig})

    def test_hmac_compares_unmodified_bytes(self):
        sig = signature(self.raw,self.receiver.secret)
        self.assertEqual(self.post(self.raw+b' ',sig).status_code,401)
        self.assertEqual(self.q.report(),[])

    def test_missing_and_malformed(self):
        for sig in ('','t=1234','unknown'):
            self.assertEqual(self.post(signed=sig).status_code,401)

    def test_future_and_expired(self):
        for offset in (-600,600):
            sig = signature(self.raw,self.receiver.secret,int(time.time())+offset)
            self.assertEqual(self.post(signed=sig).status_code,401)

    def test_body_limits(self):
        self.assertEqual(self.post(mime='text/plain').status_code,415)
        self.assertEqual(self.post(b' ' * 32769).status_code,413)
        self.assertEqual(self.post(b'{').status_code,400)
        self.assertEqual(self.post(b'\xff').status_code,400)

    def test_malformed_calls(self):
        for raw in [fixture('demo-7',' '), fixture('other','hours'),
                    fixture('demo-1','x',status='error'), self.raw.replace(b'demo_service',b'elsewhere'),
                    self.raw.replace(b'secs":3', b'secs":9'), self.raw.replace(b'":3',b'":true')]:
            self.assertEqual(self.post(raw).status_code,422)
        self.assertEqual(self.q.report(),[])

    def test_idempotency_ignores_envelope(self):
        self.assertEqual(self.post().status_code,202)
        data = json.loads(self.raw)
        data['event_timestamp'] += 100
        self.assertEqual(self.post(json.dumps(data).encode()).status_code,200)
        self.assertEqual(self.post(fixture('demo-7','another time')).status_code,409)
        self.assertEqual(len(self.q.report()),1)

    def test_minimized_storage_and_views(self):
        self.assertEqual(self.post().status_code,202)
        with closing(self.q.connect()) as db:
            state = ''.join(db.iterdump())
            self.assertNotIn('orbit-5678',state)
        runs = self.request('GET','/runs').text
        for word in ('orbit-5678','owner','digest','tokens'):
            self.assertNotIn(word,runs)
        self.assertEqual(self.q.claim()['tokens'],'hours')

    def test_pipe(self):
        with servers(self.app,self.db / 'desk.sqlite') as (client,desk):
            self.assertEqual(client.get('/').status_code,200)
            report = workload(self.q,self.receiver,client,desk)
            self.assertEqual(report['outcomes'],{'hours':4,'handoff':4,'clarify':4})
            self.assertEqual(report['turns'][-1]['attempt'],2)


if __name__ == '__main__':
    unittest.main()
