"""A retrieval router with abstention. Nothing here takes customer actions."""
from collections import Counter
from dataclasses import asdict, dataclass
import json
import math
import os
from pathlib import Path
import re

import numpy as np

from weights import asset


ROOT = Path(__file__).resolve().parent
REVIEW = 'review'
os.environ.setdefault('TOKENIZERS_PARALLELISM', 'false')


def cases():
    source = json.loads((ROOT / 'cases.json').read_text(encoding='utf8'))
    labels = list(source['anchors'])
    if [*labels, REVIEW] != source['labels']:
        raise ValueError('Label set disagrees with anchor names')
    parts = [*source['calibration'], *source['evaluation']]
    sentences = [s for seq in source['anchors'].values() for s in seq] + [r['text'] for r in parts]
    if len(set(' '.join(s.lower().split()) for s in sentences)) != len(sentences):
        raise ValueError('Overlapping prompts')
    if len({r['id'] for r in parts}) != len(parts):
        raise ValueError('Overlapping IDs')
    if any(r['label'] not in source['labels'] for r in parts):
        raise ValueError('Unknown label')
    return source


def normalized(values):
    norms = np.linalg.norm(values, axis=1, keepdims=True)
    return values / np.maximum(norms, 1e-9)


def pooled(states, mask):
    if states.ndim != 3 or states.shape[:2] != mask.shape:
        raise ValueError('Unexpected token state or mask shape')
    weights = mask.astype(np.float32)[:, :, None]
    sums = (states * weights).sum(axis=1)
    return normalized(sums / np.maximum(weights.sum(axis=1), 1))


def validate(line):
    if not isinstance(line, str) or not line.strip() or len(line) > 512:
        raise ValueError('Use a nonempty synthetic utterance of up to 512 characters')


class Lexical:
    """Word TF-IDF cosine. Document frequencies use the anchor set only."""
    @staticmethod
    def tokens(sentence):
        return re.findall(r'[a-z0-9]+', sentence.lower())

    def __init__(self, examples):
        df = Counter()
        for line in examples:
            df.update(set(self.tokens(line)))
        self.index = {word: (i, math.log((len(examples)+1)/(count+1)) + 1)
                      for i, (word, count) in enumerate(sorted(df.items()))}

    def __call__(self, lines):
        matrix = np.zeros((len(lines), len(self.index)), dtype=np.float32)
        for i, line in enumerate(lines):
            for word in self.tokens(line):
                if word in self.index:
                    col, weight = self.index[word]
                    matrix[i, col] += weight
        return normalized(matrix)


class Encoder:
    """One local ONNX session, two intra-op threads, no hosted clients."""
    def __init__(self, variant):
        if variant not in ('fp32', 'int8'):
            raise ValueError('Unsupported encoder')
        from tokenizers import Tokenizer
        import onnxruntime as rt
        self.tokenizer = Tokenizer.from_file(str(asset('vocab')))
        # The file has a fixed pad length. Use the length of this batch instead.
        self.tokenizer.no_padding()
        self.tokenizer.no_truncation()
        self.tokenizer.enable_padding(pad_id=0, pad_token='[PAD]')
        options = rt.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        options.execution_mode = rt.ExecutionMode.ORT_SEQUENTIAL
        options.add_session_config_entry('session.intra_op.allow_spinning','0')
        self.session = rt.InferenceSession(str(asset(variant)), options, providers=['CPUExecutionProvider'])

    def __call__(self, lines):
        if not lines:
            raise ValueError('Batch is empty')
        batch = self.tokenizer.encode_batch(lines)
        if any(len(x.ids) > 256 for x in batch):
            raise ValueError('Utterance exceeds the 256-token limit')
        inputs = {name: np.asarray([getattr(x, attr) for x in batch], dtype=np.int64)
                  for name, attr in [('input_ids','ids'), ('token_type_ids','type_ids'),
                                     ('attention_mask','attention_mask')]}
        states, = self.session.run(['last_hidden_state'], inputs)
        return pooled(states, inputs['attention_mask'])


@dataclass(frozen=True)
class Boundary:
    score: float
    lead: float

    def decide(self, best):
        if best['score'] <= 0 or best['margin'] <= 0:
            return REVIEW
        if best['score'] < self.score or best['margin'] < self.lead:
            return REVIEW
        return best['top']


def summarize(truth, predictions):
    if len(truth) != len(predictions) or not truth:
        raise ValueError('Aligned nonempty cases required')
    reviews = predictions.count(REVIEW)
    wrong = sum(pred != REVIEW and pred != gold for pred, gold in zip(predictions, truth))
    deferred = sum(pred == REVIEW and gold != REVIEW for pred, gold in zip(predictions, truth))
    return dict(total=len(truth), correct=len(truth)-wrong-deferred, proposals=len(truth)-reviews,
                reviewed=reviews, wrong_routes=wrong, unnecessary_reviews=deferred, cost=wrong*4 + deferred)


def select(scores, truth):
    trials = []
    for score in range(17):
        for margin in (0., .025, .05, .1, .15):
            cut = Boundary(score / 20, margin)
            stats = summarize(truth, [cut.decide(row) for row in scores])
            trials.append(((stats['cost'], stats['wrong_routes'], stats['reviewed'],
                            -cut.score, -cut.lead), cut, stats))
    _, cut, stats = min(trials, key=lambda trial: trial[0])
    return cut, stats


class Router:
    def __init__(self, variant, source):
        labels = list(source['anchors'])
        flat = [(label, text) for label in labels for text in source['anchors'][label]]
        texts = [text for _,text in flat]
        self.groups = [(key, [i for i,(label,_) in enumerate(flat) if key == label]) for key in labels]
        self.encoder = Lexical(texts) if variant == 'lexical' else Encoder(variant)
        self.examples = self.encoder(texts)
        dev = source['calibration']
        ranks = [self.rank([item['text']])[0] for item in dev]
        self.boundary, self.dev_stats = select(ranks, [item['label'] for item in dev])

    def rank(self, lines):
        for line in lines:
            validate(line)
        similarities = self.encoder(lines) @ self.examples.T
        output = []
        for vector in similarities:
            ranked = sorted(((float(np.max(vector[indices])), name) for name, indices in self.groups),
                            key=lambda pair: (-pair[0], pair[1]))
            (score, top), (second, next_label) = ranked[:2]
            output.append(dict(top=top, score=score, margin=score-second, runner_up=next_label))
        return output

    def __call__(self, lines):
        return [dict(**rank, decision=self.boundary.decide(rank)) for rank in self.rank(lines)]

    def evaluate(self, items):
        rows = []
        for item in items:
            ranked = self([item['text']])[0]
            rows.append({**item, **ranked})
        summary = summarize([i['label'] for i in rows], [i['decision'] for i in rows])
        return dict(boundary=asdict(self.boundary), calibration=self.dev_stats,
                    evaluation=summary, predictions=rows)
