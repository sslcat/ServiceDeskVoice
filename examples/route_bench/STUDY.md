# RouteBench study and interview guide

## What I should be able to explain

A person writes a short message. The router compares it with three examples per queue. It suggests the closest queue only when that match beats a minimum score and is far enough ahead of the next queue. Otherwise it defers to a person. A suggestion never changes an account or acts on an order.

Codex assisted with source code, examples, measurement, debugging and documentation. My first task is to run one case through the system and change it without assistance. This is a CPU embedding experiment on invented inputs. I should claim personal expertise only for work I can reproduce and explain.

## Read the implementation in this order

1. [Protocol](protocol.md) and [dataset](cases.json). Identify the 24 anchors, the 22 examples used to select thresholds and the 60 held-out messages. Explain why picking a new threshold after reading the evaluation errors would require a fresh set. The four-to-one cost ratio is hypothetical.
2. [Artifact loading](weights.py). A model ID and revision name the upstream artifact. The SHA-256 value checks that the downloaded bytes equal the reviewed bytes. The loader never runs model repository code. Keep local weights out of the commit.
3. [Encoder](engine.py). TF-IDF counts anchor vocabulary with smaller weight for common terms. MiniLM returns one 384-dimensional vector per token. For a batch of size B padded to T positions, the hidden-state shape is B by T by 384. Multiply by the attention mask expanded to B by T by 1, sum real positions, divide by the number of valid tokens and L2-normalize. For two unit vectors the dot product is cosine similarity. It is a ranking score, not a calibrated probability.
4. [Router](engine.py). For each label take the strongest of three anchor matches. Compare the best two **distinct labels**. A tie always goes to review. The rule evaluates 85 parameter pairs using the calibration examples. Work one example by hand, including how a wrong automatic route differs from a rejected but routable message.
5. [Local service simulation](runtime.py). A client allocates a future, enqueues an input and waits for its result. The worker tries to take up to eight items, starting its collection budget at the first item's arrival. One thread executes tokenization, inference and scoring. ONNX uses two intra-op threads. Each result resolves the corresponding future. The event loop can still accept work. Queue exhaustion raises QueueFull. A slow client or a failing model needs an explicit operational policy outside this lab.
6. [Measurements](study.py). Compare one input at a time to eight independent clients. This is closed-loop because each client waits for its own answer before sending again. End-to-end latency includes queueing, batch formation, service and delivery back to the awaiting task. The sample counts are per request. Do not sum the batch execution time for each member to estimate total compute.
7. [Checks](verify.py) and [replay](replay.py). Recalculate p95 from raw timings. Load a mismatched index, compare its original group with a single request and a batch of duplicates, then run the same probe in FP32. The repeat comparison uses the same synthetic cases. It measures sensitivity to execution settings rather than independent external validation.

## Three questions an engineer or hiring manager might ask

**Would you ship INT8?**

I would ask what matters most for the queue and who bears the cost of a bad referral. The model file is about 74.5% smaller. At one concurrent client with batching disabled the first run saw 208.05 requests/s versus 167.77 for FP32. At eight clients with a batch cap of eight the two runs did not establish a consistent winner for throughput. The quantized router made eight wrong suggestions versus five on the single-request evaluation. A representative dataset, clearer error budget and a rollout with a review path come first.

**Why would the same text get a different decision?**

For one negated request the INT8 handoff similarity dropped from about 0.454 to 0.441 against a 0.45 threshold. Dynamic quantization may derive ranges from the activations of a batch. Padding length, rounding and numerical execution paths can also change. Six mixed-group differences reproduced and none appeared in the copies-only control. That establishes sensitivity, without proving which operator caused it. A controlled follow-up would fix sequence length, vary only the neighbors and compare intermediate numeric ranges.

**Why did the 1.5 ms batching window lead to waits over 10 ms?**

A timeout is only a requested wake-up deadline. Time in the queue also includes earlier work, event-loop scheduling, thread dispatch and clock granularity. The first INT8 one-client batch-cap-eight run had a queue p95 of about 13 ms. Compare a no-inference stub, profile scheduled versus actual wake times and vary concurrency before assigning blame. A low-volume path could skip batching or use a measured adaptive rule.

## Hands-on drills

- Run `uv run --frozen python verify.py`. Compute nearest-rank p95 for 120 observations by selecting index 113 after sorting. Compare the wait and total distributions. Explain why p95 values of stages cannot simply be added.
- Break padding in a throwaway copy. Run `python -m unittest test_router.Live` with the project environment active and trace the shape and normalization differences. Restore the mask and check that the float model approximately preserves an input across a mixed batch.
- Write a new worker test with a slow fake encoder and a small capacity. Distinguish requests waiting in the queue from items already inside the encoder. Decide which error should be retryable. Demonstrate cancellation before dispatch and explain limitations after native computation starts.
- Propose an alternate evaluation using explicit negation and multi-intent messages. Freeze new examples in a separate file before tuning, report per-class coverage, and keep historical results unchanged.
- Add a deadline-aware routing policy as an experiment and plot throughput, p95 and wrong routes together. Ask when a rejected request should go to human review. Verify the conclusion under bursty open-loop arrivals.
- Compare an embedding encoder batch to continuous autoregressive decoding. Embeddings have no growing token cache or decode loop. This project provides no evidence of continuous LLM batching, multi-GPU work or GPU serving.

## Official references

Read the [sentence-transformers model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), [ONNX Runtime quantization guidance](https://onnxruntime.ai/docs/performance/model-optimizations/quantization.html), [thread settings](https://onnxruntime.ai/docs/performance/tune-performance/threading.html) and [async queue behavior](https://docs.python.org/3.12/library/asyncio-queue.html). Compare the small worker with the [Triton batch scheduler](https://docs.nvidia.com/deeplearning/triton-inference-server/user-guide/docs/user_guide/batcher.html). Triton was not used in these runs.
