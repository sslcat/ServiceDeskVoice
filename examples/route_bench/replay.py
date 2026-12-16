"""Post-hoc replay of batch-sensitive calls. Does not change thresholds or benchmark."""
import json
from engine import ROOT, Router, cases


def replay():
    report = json.loads((ROOT/'reports/run.json').read_text(encoding='utf8'))
    profile = next(m for m in report['service']['int8'] if m['limit']==8 and m['concurrency']==8)
    data = cases()
    texts = {x['id']:x['text'] for x in data['evaluation']}
    samples = profile['trace']
    variants = {}
    for name in ['fp32','int8']:
        model = Router(name, data)
        rows = []
        for idx in profile['changed_from_single']:
            sample = samples[idx]
            related = [r for r in samples if r['batch']==sample['batch']]
            pos = related.index(sample)
            prompt = texts[sample['id']]
            batch = [texts[s['id']] for s in related]
            alone = model([prompt])[0]
            together = model(batch)[pos]
            identical = model([prompt]*len(batch))[pos]
            rows.append(dict(index=idx,id=sample['id'],label=sample['label'],text=prompt,
                             neighbors=[r['id'] for r in related], alone=alone, together=together,
                             identical=identical))
        variants[name] = rows
        print(name, len(rows), 'checks, original group vs single changed',
              sum(r['alone']['decision']!=r['together']['decision'] for r in rows),
              'repeat-only vs single changed',
              sum(r['alone']['decision']!=r['identical']['decision'] for r in rows))
    return variants


if __name__=='__main__':
    doc = replay()
    out = ROOT/'reports/local/probe.json'
    out.parent.mkdir(exist_ok=True,parents=True)
    out.write_text(json.dumps(doc,indent=1,ensure_ascii=False)+'\n',encoding='utf8',newline='\n')
