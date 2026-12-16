"""Router, worker, metric and replay invariants, including the downloaded ONNX models."""
import asyncio
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from engine import ROOT, Boundary, Encoder, Router, cases, normalized, pooled, select, summarize, validate
from runtime import Worker
from study import stats
from weights import matches


class Contracts(unittest.TestCase):
    def test_frozen_protocol(self):
        self.assertEqual(sha256((ROOT/'cases.json').read_bytes()).hexdigest(),
                         '90db668844d5343f447e4de0541db29eea5796474b3f32d9d68d4d548a1332cb')
        self.assertEqual(sha256((ROOT/'protocol.md').read_bytes()).hexdigest(),
                         'e245dc97f305beb0fe8ed19bcda765c8ec690240cc32c5c098da8e501000db28')

    def test_counts(self):
        d = cases()
        self.assertEqual(list(map(len,d['anchors'].values())), [3]*8)
        self.assertEqual([len(d[s]) for s in ['calibration','evaluation']], [22,60])
        self.assertEqual(sum(r['label']=='review' for r in d['evaluation']),12)

    def test_overlap(self):
        data = cases()
        data['evaluation'][0]['text'] = data['calibration'][0]['text'].upper()
        with patch('engine.json.loads',return_value=data):
            with self.assertRaisesRegex(ValueError,'Overlapping'):
                cases()

    def test_validate(self):
        for line in ('   ',None,19,'x'*513):
            with self.assertRaises(ValueError):
                validate(line)
        self.assertIsNone(validate('a'*512))

    def test_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'safe.txt'
            spec=('test',3,sha256(b'abc').hexdigest())
            self.assertFalse(matches(p,spec))
            p.write_bytes(b'abc')
            self.assertTrue(matches(p,spec))
            p.write_bytes(b'abd')
            self.assertFalse(matches(p,spec))

    def test_mask(self):
        hidden=np.array([[[4,0],[0,3],[100,200]]], dtype=np.float32)
        np.testing.assert_allclose(pooled(hidden,np.array([[1,1,0]])), [[.8,.6]],atol=1e-6)
        with self.assertRaises(ValueError):
            pooled(hidden,np.array([[1,0]]))

    def test_zero(self):
        arr = np.zeros((2,3))
        np.testing.assert_array_equal(normalized(arr),arr)

    def test_ties(self):
        for score, margin in [(0,.1),(.4,0),(.3,.02)]:
            self.assertEqual(Boundary(.3,.05).decide(dict(top='hours',score=score,margin=margin)),'review')
        self.assertEqual(Boundary(.3,.05).decide(dict(top='hours',score=.3,margin=.05)),'hours')

    def test_cost(self):
        stats_ = summarize(['hours','review','hours','review'],['hours','review','review','billing'])
        self.assertEqual((stats_['cost'],stats_['proposals'],stats_['correct']),(5,2,2))
        with self.assertRaises(ValueError):
            summarize(['hours'],[])

    def test_threshold_tie_breaker(self):
        cut, info = select([dict(top='hours',score=.9,margin=.3)],['hours'])
        self.assertEqual(cut,Boundary(.8,.15))
        self.assertEqual(info['cost'],0)

    def test_evaluation_isolation(self):
        d = cases()
        a = Router('lexical',d)
        d['evaluation']=[]
        b = Router('lexical',d)
        self.assertEqual(a.boundary,b.boundary)
        self.assertEqual(a(['completelynotaword'])[0]['decision'],'review')

    def test_nearest_rank(self):
        self.assertEqual(stats(list(range(120,0,-1))),dict(p50=60,p95=114,p99=119))


class Live(unittest.TestCase):
    def test_float_batch_padding(self):
        model=Encoder('fp32')
        a='Call a human'
        alone=model([a])
        together=model([a,'Tell me the opening time for the office this upcoming Friday morning'])
        self.assertEqual(together.shape,(2,384))
        np.testing.assert_allclose(alone[0],together[0],rtol=1e-4,atol=2e-5)
        np.testing.assert_allclose(np.linalg.norm(together,axis=1),[1,1],atol=1e-5)

    def test_quant_and_length_limit(self):
        model=Encoder('int8')
        self.assertEqual(model(['Check my return']).shape,(1,384))
        with self.assertRaises(ValueError):
            model(['!'*380])

    def test_anchor_self_match(self):
        data=cases()
        for variant in ('fp32','int8'):
            model=Router(variant,data)
            for k, prompts in data['anchors'].items():
                sample=model([prompts[0]])[0]
                self.assertEqual(sample['top'],k)
                self.assertGreater(sample['score'],.8)


class Batches(unittest.IsolatedAsyncioTestCase):
    async def test_boundaries(self):
        for size,wait,capacity in [(0,0,1),(5,1,4),(4,-2,4)]:
            with self.assertRaises(ValueError):
                Worker(list,size,wait,capacity)
        w=Worker(list,1,0)
        with self.assertRaises(RuntimeError):
            await w.route('outside')
        async with w:
            self.assertEqual((await w.route('hello'))['prediction'],'hello')
        with self.assertRaises(RuntimeError):
            await w.route('closed')

    async def test_batch_alignment(self):
        async with Worker(list,4,10) as w:
            items=list('abcdefghi')
            out=await asyncio.gather(*(w.route(i) for i in items))
            self.assertEqual([r['prediction'] for r in out],items)
            self.assertEqual([r['size'] for r in out],[4]*8+[1])

    async def test_partial_timeout_and_cancel(self):
        async with Worker(list,8,4) as w:
            task=asyncio.create_task(w.route('canceled'))
            await asyncio.sleep(0)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            r=await asyncio.wait_for(w.route('alive'),1)
            self.assertEqual(r['size'],1)

    async def test_overload(self):
        async with Worker(list,1,0,1) as w:
            out=await asyncio.gather(w.route('one'),w.route('two'),return_exceptions=True)
            self.assertIsInstance(out[1],asyncio.QueueFull)
            self.assertEqual(out[0]['prediction'],'one')

    async def test_bad_batch_shape(self):
        async with Worker(lambda _:[],2,0) as w:
            with self.assertRaisesRegex(RuntimeError,'wrong item count'):
                await w.route('a')

    async def test_isolated_input_failure(self):
        def model(lines):
            if 'bad' in lines:
                raise ValueError('rejected')
            return lines
        async with Worker(model,3,10) as w:
            out=await asyncio.gather(*(w.route(x) for x in ['a','bad','b']),return_exceptions=True)
            self.assertIsInstance(out[1],ValueError)
            self.assertEqual([out[0]['prediction'],out[2]['prediction']],['a','b'])

    async def test_recovery(self):
        def model(lines):
            if 'bad' in lines:
                raise ArithmeticError()
            return lines
        async with Worker(model,2,2) as w:
            with self.assertRaises(RuntimeError):
                await w.route('bad')
            self.assertEqual((await w.route('good'))['prediction'],'good')


if __name__=='__main__':
    unittest.main()
