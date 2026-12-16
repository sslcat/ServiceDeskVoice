"""Two independent tasks: fixed-set quality and closed-loop online throughput."""
import argparse
import asyncio
from collections import Counter
from hashlib import sha256
from importlib.metadata import version
import json
from math import ceil
import platform
import random
from time import perf_counter_ns

import psutil

from engine import ROOT, Router, cases, summarize
from runtime import Worker
from weights import REVISION, FILES


def stats(seq):
    ordered = sorted(seq)
    return {f'p{p}':round(ordered[ceil(len(seq)*p/100)-1],4) for p in (50,95,99)}


async def traffic(worker, requests, concurrency):
    tickets = iter(enumerate(requests))
    log = []

    async def client():
        for number, item in tickets:
            start = perf_counter_ns()
            response = await worker.route(item['text'])
            duration = (perf_counter_ns()-start)/1e6
            log.append(dict(index=number, id=item['id'], batch=response['batch'],
                            size=response['size'], label=item['label'],
                            route=response['prediction']['decision'],
                            wait_ms=round(response['wait_ms'],6),
                            service_ms=round(response['service_ms'],6),
                            latency_ms=round(duration,6)))

    overall = perf_counter_ns()
    await asyncio.gather(*(client() for _ in range(concurrency)))
    seconds = (perf_counter_ns()-overall)/1e9
    log.sort(key=lambda entry:entry['index'])
    assert len(log)==len(requests)
    return log, seconds


async def measure(router, gold, limit, concurrency):
    requests = list(gold) * 2
    random.Random(20261215).shuffle(requests)
    window = 1.5 if limit>1 else 0
    async with Worker(router, limit, window) as worker:
        await traffic(worker,requests[:12],concurrency)
        rows, t = await traffic(worker,requests,concurrency)
    batch_sizes = Counter(r['batch'] for r in rows)
    assert all(batch_sizes[r['batch']]==r['size']<=limit for r in rows)
    assert [r['id'] for r in rows]==[r['id'] for r in requests]
    drift = [r['index'] for r, expected in zip(rows,requests) if r['route'] != expected['decision']]
    totals = summarize([r['label'] for r in rows], [r['route'] for r in rows])
    return dict(limit=limit, concurrency=concurrency, target_wait_ms=window,
                requests=len(rows), seconds=t, requests_per_second=round(len(rows)/t,2),
                latency_ms=stats([r['latency_ms'] for r in rows]),
                wait_ms=stats([r['wait_ms'] for r in rows]),
                batches=dict(sorted(Counter(batch_sizes.values()).items())),
                changed_from_single=drift, decisions=totals, trace=rows)


def environment():
    cpu = platform.processor()
    if platform.system() == 'Windows':
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
            cpu = winreg.QueryValueEx(key, 'ProcessorNameString')[0].strip()
    return dict(cpu=cpu, logical_cpus=psutil.cpu_count(), memory_gib=round(psutil.virtual_memory().total/2**30,2),
                platform=platform.platform(), python=platform.python_version(), packages={
                    name:version(name) for name in ['numpy','onnxruntime','tokenizers','psutil']},
                executor='CPUExecutionProvider', intra_op_threads=2, inter_op_threads=1,
                workload='12 warmups, 120 requests at fixed client concurrency, sequential profiles. Local in-process.')


async def run(reverse=False):
    report = {'host':environment(), 'revision':REVISION,
              'dataset':sha256((ROOT/'cases.json').read_bytes()).hexdigest(),
              'protocol':sha256((ROOT/'protocol.md').read_bytes()).hexdigest(),
              'reverse':reverse, 'quality':{}, 'service':{}}
    dataset = cases()
    names = ['fp32','int8']
    if reverse:
        names.reverse()
    for name in ['lexical']+names:
        router = Router(name,dataset)
        quality = report['quality'][name] = router.evaluate(dataset['evaluation'])
        print(name,quality['evaluation'],flush=True)
        if name!='lexical':
            report['service'][name] = []
            for concurrency, size in [(1,1),(1,8),(8,1),(8,8)]:
                m = await measure(router,quality['predictions'],size,concurrency)
                report['service'][name].append(m)
                print(' ',concurrency,size,m['requests_per_second'],m['latency_ms']['p95'],
                      'changed',len(m['changed_from_single']),flush=True)
            quality['file_bytes'] = FILES[name][1]
        del router
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--reverse', action='store_true',help='Run INT8 before FP32')
    args=parser.parse_args()
    if not __debug__:
        parser.error('Enable Python assertions to check measurement invariants.')
    dest = ROOT / 'reports' / 'local' / ('repeat.json' if args.reverse else 'run.json')
    dest.parent.mkdir(parents=True,exist_ok=True)
    payload = asyncio.run(run(args.reverse))
    dest.write_text(json.dumps(payload,indent=1,ensure_ascii=False)+'\n',encoding='utf8',newline='\n')
