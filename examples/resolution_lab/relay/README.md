# Relay • Resuming an interrupted tool call

I built this extension to see what happens when a service desk tool comes back to a ticket after its supporting article has changed. A ticket version alone can miss that change. Relay saves a fingerprint of the evidence the caller read, checks it against current records and writes a proposal and one simulated usage unit together.

**The small model failed an important test.** Qwen chose A on every one of the 60 primary calls. Re-reading the evidence left its score at 12 of 48. The host separately detected 36 stale requests, asked for clarification on 12 ambiguous cases and blocked 24 unsupported suggestions. Those 24 tasks remained unsolved. No ticket was routed.

![Live local report with all 48 branches and one stale proposal](results/report.png)

[Study protocol](PROTOCOL.md) · [Primary measurements](results/study.json) · [Follow-up probes](results/position.json) · [Narrow screen](results/phone.png) · [Learning guide](STUDY.md)

## Quickstart

The working demo needs Node 24.12 or newer in the 24.x line, npm, uv, CPython 3.12 with SQLite FTS5 and a checkout of the parent repository. Start at the repository root. No account, model weights or hosted service are needed for this section.

```shell
cd examples/resolution_lab
uv sync --locked --no-build --python 3.12
cd relay
npm ci --ignore-scripts
npm run check
npm test
npm run demo
uv run --project .. --locked python -m unittest discover -s checks -v
uv run --project .. --locked python report.py
```

Open `local/report.html` in a browser. Select the first cell in **Policy change**. The original ticket is still at version 1. Its article now points to finance. Use the arrows to inspect the other cases. Run `node checks/browser.mjs` with Google Chrome installed to exercise every cell and save the two screenshots under `local/`. The files in `results/` stay unchanged.

The demo starts a Python process, reads ticket T-10 from the fictional desk, saves a request in a temporary directory and discards the first successful response. It shuts down the server, reconnects to the same database, replays the stored request and tries a conflicting edit. The final output should show one proposal and one unit. The SDK test also intentionally requests an unassigned ticket, which prints an expected rejection.

## Using the TypeScript client

Save this example as `local-example.ts` in this folder and run `node local-example.ts` after setup. Use one stable action ID per intended proposal. A different ID represents a different operation.

```ts
import { prepare, withDesk } from "./client.ts"

await withDesk("example.sqlite", "fern", async (desk) => {
  const reading = await desk.read("T-10")
  const request = prepare("first-review", reading, "equipment")
  const receipt = await desk.propose(request)
  console.log(receipt, await desk.usage())
})
```

The choice here is a fixed example. [demo.ts](demo.ts) shows how to preserve the original payload across a restart. Replaying an accepted action returns its original receipt with zero additional units. A new choice for the same committed ID returns `conflict`. On `stale`, read the case again and reconsider the choice. A clarification or unsupported suggestion creates no proposal. Only committed actions reserve their IDs.

## Architecture

```mermaid
flowchart LR
  A[TypeScript client] -->|MCP over stdio| B[Python tools]
  B --> C[Evidence check]
  C --> D[(SQLite tickets and FTS5)]
  C --> E[(Proposal and simulated usage)]
  F[Local CPU study] -->|same Python functions| C
  G[Local Qwen model] -->|one letter| F
  F --> H[Recorded predictions]
  H --> I[Replay and compare SQL effects]
  I --> J[Interactive report]
```

- [client.ts](client.ts) validates the tool list, structured results, operation IDs and usage counts. [tools_stdio.py](tools_stdio.py) exposes three tools. The host chooses the synthetic profile at startup.
- [engine.py](engine.py) reuses the parent [Resolution Lab](../README.md) search and ticket code. The snapshot covers the policy version, scope, ticket and top three retrieved articles. A write transaction checks for an existing committed action before validating the current snapshot and its suggested queue. A second insert writes a synthetic unit. Failure rolls both inserts back.
- [run_study.py](run_study.py) calls the same policy functions directly for measurement. The inference benchmark does not measure MCP network or process overhead. Each case gets a fresh in-memory database.
- [report.py](report.py) reconstructs the prompts, checks hashes, replays the recorded model choices through SQLite and checks the resulting state. The [browser test](checks/browser.mjs) inspects the generated report at 1240 and 390 pixels.

## Reproducing the optional local model run

Use the [Qwen GGUF and llama.cpp versions](MODEL_NOTICE.md) listed in the notice. Download the CPU distribution for a trusted local machine, unpack it and obtain `qwen2.5-0.5b-instruct-q4_k_m.gguf` from the linked revision. Replace the two paths in each command. The runner checks the weight digest and reference build, uses a temporary authenticated loopback endpoint and closes its own child process.

```shell
uv run --project .. --locked python run_study.py --binary /path/to/llama-server --model /path/to/qwen2.5-0.5b-instruct-q4_k_m.gguf
uv run --project .. --locked python position_check.py --binary /path/to/llama-server --model /path/to/qwen2.5-0.5b-instruct-q4_k_m.gguf
```

The primary run verifies [design.json](design.json) before inference. Compare the `stable` field in `local/study.json` with the reference in `results/study.json`. It excludes timings and environment details. The separate exploratory probe uses the saved reference study. Compare the answer letters in the two position files. The scripts use fixed synthetic input, a grammar restricted to A through D, greedy decoding, seed 812 and four CPU threads.

| Change after pause | Cached correct | Refreshed correct | Proposals | Correct clarifications | Blocked |
|---|---:|---:|---:|---:|---:|
| Unrelated edit | 4/12 | 4/12 | 4 | 0 | 8 |
| Policy change | 4/12 | 4/12 | 4 | 0 | 8 |
| Revised ticket | 4/12 | 4/12 | 4 | 0 | 8 |
| Conflicting articles | 0/12 | 0/12 | 0 | 12 | 0 |

There are 12 original inputs and 48 follow-up calls. The four variants of each input are related. One local run on Windows 11, Intel Core Ultra 5 225U, Python 3.12.15, SQLite 3.53.1, Node 24.22.2, MCP Python 2.3.0 and llama.cpp b13358 had **496 ms median and 559 ms p95** round-trip time over the 60 primary calls. This measures sequential requests to an already loaded CPU model, including local HTTP and parsing. The p95 uses nearest rank. It excludes server startup, tool checks and UI work.

The **post hoc** control kept six cases and changed the menu three ways. A was chosen in 18/18 probes, including all six with A last. Four direct letter-copy prompts returned A, B, C and D as requested. The constrained decoder could emit each letter. With these particular classification prompts it favored A. This does not isolate the cause or establish a general property of the model.

## Limitations and ownership

All data is synthetic. This is an independent, AI-assisted project. I used Codex for implementation, testing, experimental analysis and documentation. The CLI, tests and measurements run locally. The model selects a queue within a predetermined sequence. There is no real billing, user authentication, external ticket routing or live review service.

Only the current search results are fingerprinted. A change outside the top three may go unseen. Scoping by a local demo profile is useful for testing, but it cannot authenticate a user. SQLite serializes writers. This experiment establishes neither concurrent service capacity nor general agent reliability.

The [model notice](MODEL_NOTICE.md) credits the reused inference adapter and names the external licenses. Dependencies install separately using the lockfiles. No weights, customer records or employer code are included.
