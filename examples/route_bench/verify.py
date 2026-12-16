"""Recompute report fields from the measured requests, without inference."""
from collections import Counter
from hashlib import sha256
import json

from engine import ROOT, Boundary, cases, summarize
from study import stats
from weights import FILES, REVISION


def verify(path):
    r = json.loads(path.read_text(encoding='utf8'))
    assert r['revision'] == REVISION
    assert r['dataset'] == sha256((ROOT/'cases.json').read_bytes()).hexdigest()
    assert r['protocol'] == sha256((ROOT/'protocol.md').read_bytes()).hexdigest()
    data = cases()['evaluation']
    checked = 0
    for name, result in r['quality'].items():
        rows = result['predictions']
        assert [{k:p[k] for k in ('id','label','text')} for p in rows] == data
        cut = Boundary(**result['boundary'])
        assert all(cut.decide(p) == p['decision'] for p in rows)
        assert summarize([x['label'] for x in data],[x['decision'] for x in rows]) == result['evaluation']
        if name == 'lexical':
            continue
        assert result['file_bytes'] == FILES[name][1]
        reference = {x['id']:x for x in rows}
        assert {(x['limit'],x['concurrency']) for x in r['service'][name]} == {(1,1),(1,8),(8,1),(8,8)}
        for profile in r['service'][name]:
            trace = profile['trace']
            assert len(trace)==120 and profile['requests']==120
            assert [x['index'] for x in trace]==list(range(120))
            assert Counter(x['id'] for x in trace)=={i:2 for i in reference}
            assert all(reference[x['id']]['label']==x['label'] for x in trace)
            assert summarize([x['label'] for x in trace],[x['route'] for x in trace]) == profile['decisions']
            drift = [x['index'] for x in trace if reference[x['id']]['decision']!=x['route']]
            assert drift == profile['changed_from_single']
            sizes = Counter(x['batch'] for x in trace)
            assert all(sizes[x['batch']]==x['size']<=profile['limit'] for x in trace)
            assert {str(k):n for k,n in Counter(sizes.values()).items()}==profile['batches']
            assert round(120/profile['seconds'],2)==profile['requests_per_second']
            for field in ('latency_ms','wait_ms'):
                assert stats([x[field] for x in trace])==profile[field]
            checked += len(trace)
    print(path.name,'verified',checked,'timed calls and',len(data)*3,'single predictions')
    return r


def main():
    first,second=[verify(ROOT/'reports'/file) for file in ('run.json','repeat.json')]
    assert not first['reverse'] and second['reverse']
    for name in first['quality']:
        assert first['quality'][name]['evaluation']==second['quality'][name]['evaluation']
    probe=json.loads((ROOT/'reports/probe.json').read_text(encoding='utf8'))
    measurements=first['service']['int8'][-1]
    for name,entries in probe.items():
        assert [x['index'] for x in entries]==measurements['changed_from_single']
        for x in entries:
            i=x['index']
            group=measurements['trace'][i]['batch']
            assert x['neighbors']==[r['id'] for r in measurements['trace'] if r['batch']==group]
            assert x['id']==measurements['trace'][i]['id']
            if name=='int8':
                assert x['together']['decision']==measurements['trace'][i]['route']
    print('Replay group identity checked against the first trace.')


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions to verify reports')
    main()
