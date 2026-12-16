"""Fetch only pinned, public model assets. Reject bytes that differ from the digest."""
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen

MODEL = 'sentence-transformers/all-MiniLM-L6-v2'
REVISION = '1110a243fdf4706b3f48f1d95db1a4f5529b4d41'
FOLDER = Path(__file__).resolve().parent / 'local' / REVISION
FILES = {
    'vocab': ('tokenizer.json', 466247, 'be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037'),
    'fp32': ('onnx/model.onnx', 90405214, '6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452'),
    'int8': ('onnx/model_quint8_avx2.onnx', 23046789, 'b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21'),
}


def matches(path, spec):
    _, size, digest = spec
    if not path.is_file() or path.stat().st_size != size:
        return False
    h = sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest() == digest


def asset(name, fetch=False):
    spec = FILES[name]
    remote, size, _ = spec
    final = FOLDER / Path(remote).name
    if matches(final, spec):
        return final
    if final.exists():
        raise RuntimeError('Unexpected local file for '+remote+'; inspect before changing it.')
    if not fetch:
        raise FileNotFoundError('Run python weights.py first')
    FOLDER.mkdir(exist_ok=True, parents=True)
    request = Request(f'https://huggingface.co/{MODEL}/resolve/{REVISION}/{remote}',
                      headers={'User-Agent': 'RouteBench/1.0'})
    with NamedTemporaryFile(dir=FOLDER, delete=False) as tmp:
        dest = Path(tmp.name)
    try:
        with urlopen(request, timeout=90) as response, dest.open('wb') as out:
            if not response.geturl().startswith('https://'):
                raise RuntimeError('Expected an HTTPS model download')
            remaining = size
            for block in iter(lambda: response.read(1 << 20), b''):
                remaining -= len(block)
                if remaining < 0:
                    raise RuntimeError('Unexpected asset length')
                out.write(block)
        if not matches(dest, spec):
            raise RuntimeError('Unexpected content digest for ' + remote)
        dest.replace(final)
    finally:
        dest.unlink(missing_ok=True)
    return final


if __name__ == '__main__':
    for key, manifest in FILES.items():
        print(asset(key, fetch=True).name, 'verified', manifest[1], manifest[2], flush=True)
