# RouteBench

I wanted to know what a support team could lose by serving a smaller model. Averages hid the most useful result. In the first local run, both versions of MiniLM got 37 of 60 decisions right. One sent five requests to the wrong queue and the other sent eight. When I changed which requests were processed together, six quantized decisions changed, even though the prompts were identical.

This is an AI-assisted extension of [Service Desk Voice](../../README.md). It studies when a routing suggestion should go to a person for review. It leaves the existing desk behavior unchanged. All inputs are invented, decisions stay offline and no account or GPU is required.

![Browser report with measured throughput, errors and the replay of a negated handoff request](reports/decisions.png)

## Inspect the evidence

The report works without installing the model. From the repository root, change into `examples/route_bench`, run `python show.py` with Python 3.12, then open [the local viewer](http://127.0.0.1:4387). Stop it with Ctrl+C. It listens only on loopback and serves the three archived reports and the viewer. Select one client or eight, switch between runs and replay an individual changed decision.

| Encoder | Correct decisions | Wrong queue | Unnecessary review | Cost units |
| --- | ---: | ---: | ---: | ---: |
| Word TF-IDF | 16 | 2 | 42 | 50 |
| FP32 | 37 | 5 | 18 | 38 |
| INT8 | 37 | 8 | 15 | 47 |

A correct decision includes sending an ambiguous request to review. An incorrect automatic route costs four illustrative units. An unnecessary deferral costs one. This was a design assumption. A team would need to estimate actual costs before using this rule. The two neural encoders each selected a score threshold of 0.45 and a minimum lead of 0.05 on the calibration set. The lexical baseline selected 0.60 and 0.15.

The benchmark compares the original FP32 and published QUInt8 AVX2 ONNX files for [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41). The second file is 23,046,789 bytes compared with 90,405,214 bytes, a 74.5% reduction on disk. Memory usage was not measured.

| Model | Clients | Batch cap | First req/s | First p95 ms | Repeat req/s | Repeat p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| FP32 | 1 | 1 | 167.77 | 7.80 | 169.08 | 7.43 |
| FP32 | 1 | 8 | 63.37 | 19.23 | 59.97 | 21.12 |
| FP32 | 8 | 1 | 170.68 | 51.88 | 171.32 | 53.45 |
| FP32 | 8 | 8 | 259.17 | 34.22 | 248.62 | 36.75 |
| INT8 | 1 | 1 | 208.05 | 5.90 | 207.06 | 6.07 |
| INT8 | 1 | 8 | 62.22 | 19.86 | 60.34 | 19.90 |
| INT8 | 8 | 1 | 200.69 | 42.85 | 197.88 | 44.25 |
| INT8 | 8 | 8 | 253.72 | 36.60 | 253.69 | 40.07 |

At eight clients, batching improved observed throughput and p95 for both models in these runs. At one client, waiting for a batch hurt latency. A 1.5 ms collection target is a scheduling request. The actual time until execution can be much longer as the event loop resumes and the worker becomes available. Use the raw wait times to check this.

### The failure worth replaying

The synthetic message *I do not need a person* should go to review. When encoded on its own, the quantized top handoff score was about 0.454. With the original mixed group of eight, it dropped to 0.441 and crossed the decision threshold. The outcome also changed for other queries. All six changed request positions across four distinct prompts reproduced with their original neighbors. Zero changed in batches filled with repeats of the same input. An additional FP32 control showed zero decision changes in those six groups. This comparison is exploratory. Mixed groups also affect padding and numeric ranges, so it does not identify a specific operator as the cause.

I would keep a review path, collect a separate representative validation set and examine high-cost failures before selecting a deployment configuration. This experiment is too small for a production routing recommendation.

## Reproduce the runs

Use uv, Python 3.12 and an x86 CPU with AVX2. The model download needs about 114 MB before virtual environment dependencies. The two model files and tokenizer are pinned by revision, byte length and SHA-256. Model assets are excluded from Git. The loader uses local files, and the explicit download step is the only application code that contacts the model host.

```sh
cd examples/route_bench
uv sync --frozen
uv run --frozen python weights.py
uv run --offline --frozen python -m unittest -v
uv run --offline --frozen python verify.py
uv run --offline --frozen python study.py
uv run --offline --frozen python study.py --reverse
uv run --offline --frozen python replay.py
uv run --offline --frozen python show.py
```

New measurements go to `reports/local`. The viewer and [verification script](verify.py) read the checked-in [first run](reports/run.json), [repeat](reports/repeat.json) and [replay](reports/probe.json). The [replay script](replay.py) uses the changed groups from that original first run to provide a fixed diagnostic. The optional [browser test](browser.cjs) requires Chrome and Playwright 1.65.2. With the viewer running, install Playwright using `npm install --prefix local --no-save --ignore-scripts playwright@1.65.2`. Set `NODE_PATH` to the absolute path of `local/node_modules`, then run `node browser.cjs`.

## Architecture

```mermaid
flowchart LR
  A[24 anchor sentences] --> B[Normalized vectors]
  C[22 calibration examples] --> D[Score and lead cutoffs]
  B --> D
  D --> E[60 held-out cases]
  E --> F[Single request decisions]
  E --> G[Bounded queue]
  G --> H[One CPU worker]
  H --> I[Batch decisions and timings]
  F --> J[Compare by request ID]
  I --> J
  J --> K[Replay and inspect]
```

- [engine.py](engine.py) maps each text to a normalized vector. Word TF-IDF uses only the anchors to compute document frequencies. MiniLM uses masked mean pooling followed by L2 normalization. The highest similarity among the three examples for a label represents that label. A tie or weak lead goes to review.
- [runtime.py](runtime.py) uses a bounded asyncio queue with one inference worker. It offers a short batching window and dispatches CPU work to a thread. Saturated queues refuse new work. A token-limit error is isolated by retrying the affected batch one item at a time. Cancellation before execution drops an abandoned request.
- [study.py](study.py) creates one or eight clients. Each sends another request only when the prior response arrives. Each profile warms up with 12 requests and times 120, with two copies of each held-out case in a seeded shuffle. Latency includes admission, queueing, tokenization, inference and routing. The p95 is item 114 of 120 sorted durations. This measures in-process execution, excluding model load, network and user think time.
- [protocol.md](protocol.md) records the fixed protocol and [cases.json](cases.json) separates anchors, calibration and evaluation. Tests lock both file digests. The labels and test cases share an authoring process and have no independent adjudication. Timing samples also repeat inputs. Neither set supports general claims about real customers.

The published runs used a Windows 11 laptop, Intel Core Ultra 5 225U, 14 logical processors, 14.93 GiB usable memory, Python 3.12.15, ONNX Runtime 1.32.0 and two intra-op CPU threads. The ONNX variants were run in reverse order on the second pass. See the JSON for versions and per-request traces. Tests include real CPU inference, overlength input, cancellation, overload and a model failure. No distributed workload, GPU, cloud deployment, hosted LLM or live customer request was involved.

## Credits and next steps

Codex assisted with the implementation, fixture writing, experiments, analysis, screenshots and documentation. The model repository specifies Apache 2.0. It is downloaded separately from the original source. See the [model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), [ONNX Runtime quantization notes](https://onnxruntime.ai/docs/performance/model-optimizations/quantization.html) and [CPU threading documentation](https://onnxruntime.ai/docs/performance/tune-performance/threading.html). The [interview and learning guide](STUDY.md) includes a walk-through and independent exercises.
