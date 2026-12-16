"""Run a signed, synthetic call workload over two real loopback HTTP connections."""
import argparse
from collections import Counter
from contextlib import contextmanager
import json
import math
from pathlib import Path
import platform
from importlib.metadata import version
import socket
import subprocess
import tempfile
import threading
import time

import httpx
import uvicorn

from api import application, dispatch
from events import Receiver, fixture, signature
from queue_store import Queue


HERE=Path(__file__).resolve().parent


@contextmanager
def servers(app, desk_path: Path, port=0):
    proc=subprocess.Popen(['node','desk.mjs',str(desk_path.resolve())],cwd=HERE,
                          stdout=subprocess.PIPE,stdin=subprocess.PIPE,text=True)
    backend=None
    try:
        ready=proc.stdout.readline().strip().split()
        if len(ready)!=2 or ready[0]!='desk':
            raise RuntimeError('Start the desk with Node 24 or newer')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',port))
            listen=sock.getsockname()[1]
            config=uvicorn.Config(app,host='127.0.0.1',access_log=False,log_level='warning',lifespan='off')
            backend=uvicorn.Server(config)
            thread=threading.Thread(target=backend.run,kwargs={'sockets':[sock]},daemon=True)
            thread.start()
            for _ in range(200):
                if backend.started: break
                if not thread.is_alive(): raise RuntimeError('Local HTTP startup failed')
                time.sleep(.025)
            else:
                raise TimeoutError('Local HTTP startup timed out')
            try:
                with httpx.Client(base_url=f'http://127.0.0.1:{listen}',trust_env=False,timeout=4) as receiver_client, \
                     httpx.Client(base_url=f'http://127.0.0.1:{int(ready[1])}',trust_env=False,timeout=3) as desk_client:
                    yield receiver_client,desk_client
            finally:
                backend.should_exit=True
                thread.join(7)
                if thread.is_alive():
                    raise TimeoutError('Local server shutdown timed out')
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait(timeout=5)
        proc.stdout.close()


def deliver(client, receiver, raw):
    return client.post('/hooks/post-call',content=raw,
                       headers={'content-type':'application/json',
                                'elevenlabs-signature':signature(raw,receiver.secret)})


CASES=[
    ('Can I talk to a person?', 'handoff'),
    ('What are the opening hours?', 'hours'),
    ('Please help with a quote', 'clarify'),
    ('What time do you close?', 'hours'),
    ('Can a human explain your hours?', 'handoff'),
    ('Is the order ready?', 'clarify'),
    ('Need an agent now, please.', 'handoff'),
    ('Are you open on Friday?', 'hours'),
    ('I have an update', 'clarify'),
    ('Speak to a HUMAN', 'handoff'),
    ('Office hours please!', 'hours'),
    ('Can you clarify?', 'clarify')
]


def workload(queue,receiver,client,desk):
    packets=[]
    for i,(utterance,expected) in enumerate(CASES,1):
        raw=fixture(f'demo-{i:03}',utterance)
        assert deliver(client,receiver,raw).status_code==202
        assert deliver(client,receiver,raw).status_code==200
        packets.append(raw)
    # Simulate interruption after the desk commits one turn but before acknowledgment.
    stale=queue.claim(lease_seconds=.05)
    desk.post('/api/turns',json={'event':stale['id'],'text':stale['tokens']}).raise_for_status()
    time.sleep(.08)
    assert not queue.finish(stale,'handoff')
    reopened=Queue(Path(queue.filename))
    while dispatch(reopened,desk): pass
    rows=client.get('/runs').json()
    seen={row['id']:row['outcome'] for row in rows}
    expected={f'demo-{i:03}':exp for i,(_,exp) in enumerate(CASES,1)}
    assert seen==expected
    assert len(desk.get('/api/turns').json())==len(CASES)
    assert sum(row['attempt'] for row in rows)==len(CASES)+1
    assert deliver(client,receiver,fixture('demo-001','Different input')).status_code==409
    return {'scenarios':len(packets),'repeat_deliveries':len(packets),
            'outcomes':dict(Counter(seen.values())),'turns':rows}


def measure(queue,receiver,client,desk):
    # Separate fresh databases ensure measurements do not alter the example report.
    latencies={'signed_ingest':[],'duplicate':[],'dispatch':[]}
    for i in range(132):
        text,intent=CASES[i%len(CASES)]
        raw=fixture(f'demo-bench-{i}',text)
        start=time.perf_counter_ns()
        response=deliver(client,receiver,raw)
        accepted=time.perf_counter_ns()
        replay=deliver(client,receiver,raw)
        repeated=time.perf_counter_ns()
        ok=dispatch(queue,desk)
        finish=time.perf_counter_ns()
        assert response.status_code==202 and replay.status_code==200 and ok
        if i>=12:
            for name,a,b in [('signed_ingest',start,accepted),('duplicate',accepted,repeated),
                             ('dispatch',repeated,finish)]:
                latencies[name].append((b-a)/1e6)
    turns=desk.get('/api/turns').json()
    assert len(turns)==132 and all(t['intent']==CASES[i%12][1] for i,t in enumerate(turns))
    def summarize(values):
        return {f'p{p}':round(sorted(values)[math.ceil(p/100*len(values))-1],4) for p in (50,95,99)}
    return {'environment':{'os':platform.platform(),'python':platform.python_version(),
                           'node':subprocess.check_output(['node','-v'],text=True).strip(),
                           'packages':{name:version(name) for name in ['elevenlabs','fastapi','uvicorn','httpx']}},
            'method':'12 warmups, then 120 sequential synthetic calls, each sent twice. Local disk SQLite. HTTP loopback. Nearest-rank percentiles, milliseconds.',
            'turns_including_warmup':len(turns),
            'timings_ms':{k:summarize(v) for k,v in latencies.items()},'raw_ms':latencies}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--serve',action='store_true',help='Keep the local review screen available until interrupted')
    parser.add_argument('--bench',action='store_true',help='Run the sequential measurement instead of the walkthrough')
    parser.add_argument('--port',type=int,default=4371)
    opts=parser.parse_args()
    if opts.bench and opts.serve:
        parser.error('Choose a walkthrough or benchmark')
    if not __debug__:
        parser.error('Run with normal Python assertions enabled')
    receiver=Receiver()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            q=Queue(Path(tmp)/'calls.sqlite')
            app=application(receiver,q)
            with servers(app,Path(tmp)/'desk.sqlite', opts.port if opts.serve else 0) as (client,desk):
                data=measure(q,receiver,client,desk) if opts.bench else workload(q,receiver,client,desk)
                out=HERE/'reports/local'/('benchmark.json' if opts.bench else 'demo.json')
                out.parent.mkdir(parents=True,exist_ok=True)
                out.write_text(json.dumps(data,indent=2)+'\n',encoding='utf8')
                print(json.dumps({k:v for k,v in data.items() if k not in ('turns','raw_ms')}),flush=True)
                print('Saved',out.relative_to(HERE),flush=True)
                if opts.serve:
                    print('Review at',str(client.base_url),flush=True)
                    try:
                        while True: time.sleep(.5)
                    except KeyboardInterrupt: pass
    finally:
        receiver.close()


if __name__=='__main__':
    main()
