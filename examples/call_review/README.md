# Post-call review

My question was simple. If a service desk saves a request and the worker crashes before recording the result, will the customer get two follow-ups?

I extended [Service Desk Voice](../../README.md) with a reproducible failure case. The walkthrough sends each of 12 synthetic calls twice, interrupts one worker after the downstream write, and checks that the desk still has only 12 turns. Open the review screen, choose **Retries only**, and compare the two attempts for `demo-001`.

![Call review showing the first lease expiring and a second worker recording the handoff](reports/calls.png)

## Try it locally

Use Node.js 24, [uv](https://docs.astral.sh/uv/), Python 3.12 and a clone of the whole repository. From its root, run the following commands with normal Python assertions enabled.

```sh
cd examples/call_review
uv sync --frozen
uv run --frozen python -m unittest -v
uv run --frozen python demo.py
uv run --frozen python demo.py --serve
```

Visit [the local screen](http://127.0.0.1:4371). Use `--port 4380` if that port is taken. Ctrl+C closes the walkthrough. The Node endpoint listens on an ephemeral loopback port. The example uses two separate temporary SQLite databases and a random signing secret per run. The launcher removes the databases on normal shutdown and writes a summary under `reports/local`. The worker runs as part of the exercise. There is no continuously running polling service.

The optional browser check uses a local Chrome installation and Playwright 1.65.2. With the example running, use a second terminal in this folder.

```sh
npm install --prefix local --no-save --ignore-scripts playwright@1.65.2
NODE_PATH="$PWD/local/node_modules" node browser.cjs
```

For PowerShell, replace the last line with `$env:NODE_PATH = "$PWD\local\node_modules"` followed by `node browser.cjs`. Use a loopback URL as the first argument if the port changed. The check covers the two screen sizes, keyboard interaction, the filter, refresh and a simulated read failure.

## How the request moves

```mermaid
flowchart LR
  A[Synthetic call sender] -->|signed POST| B[FastAPI and ElevenLabs SDK]
  B -->|validate and reduce| C[(SQLite job and history)]
  C -->|lease| D[Python dispatcher]
  D -->|same event key| E[Node desk]
  E --> F[(Unique desk turns)]
  E -->|route| D
  D -->|conditional finish| C
  C -->|GET /runs| G[Review screen]
```

- [events.py](events.py) signs local fixtures and uses the official ElevenLabs Python SDK to verify the original bytes after UTF-8 decoding. It accepts a strict synthetic subset of a post-call transcript, checks turn order and picks the last nonempty customer message. A custom HTTP transport blocks outbound SDK traffic.
- [api.py](api.py) limits the JSON body to 32 KiB. The response follows the SQLite commit. New records return 202, identical redeliveries return 200, and different validated content for the same ID returns 409. Changes to the envelope time alone do not create a conflict.
- [queue_store.py](queue_store.py) records a digest, a small routing vocabulary and durable state changes. It never writes the raw transcript. A short write transaction leases one job. No database lock spans the HTTP call. Claim ownership and expiry both matter when accepting a result.
- [desk.mjs](desk.mjs) runs the [existing Node service](../../app.mjs). That service uses the event ID as its primary key. A replay returns the original decision. A local worker can repeat work, even though this desk records one turn per ID.
- [board.html](board.html) displays up to 100 recent calls. The API withholds the digest, routing tokens and lease owner. The UI renders text nodes, never transcript markup.

A failed desk response schedules another attempt after one second, then two. A third failure leaves a dead job for inspection. An expired lease is reclaimed on the next claim. In a longer-running service a scheduler would have to call the dispatcher again when a delayed job becomes due.

## What the runs established

[The walkthrough](reports/demo.json) produced four handoffs, four office-hour responses and four clarification requests. The test also sent a conflicting payload for a completed call. The 18 Python checks cover signature handling, malformed input, concurrency, restart, stale claims, bounded retries, data minimization and the full two-server exercise. The routing examples are deterministic cases, so they cannot establish speech or model quality.

Run `uv run --frozen python demo.py --bench` twice and keep each output before running again. The checked-in [first run](reports/benchmark.json) and [repeat](reports/repeat.json) include individual samples. Timings are sequential wall-clock milliseconds on a Windows 11 laptop with an Intel Core Ultra 5 225U, about 15 GiB usable RAM, Python 3.12.15 and Node 24.22.2. Each fresh local run used 12 warmups and 120 measured synthetic conversations with immediate repeat delivery. The nearest-rank p95 is sample 114 after sorting 120 times.

| Stage | First p50 | First p95 | Repeat p50 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| Sign, send and accept | 9.28 | 12.15 | 8.78 | 10.50 |
| Repeat delivery | 6.20 | 8.53 | 5.92 | 8.06 |
| Claim, call desk and finish | 16.48 | 21.79 | 15.29 | 18.74 |

The benchmark excludes queue waiting, startup, audio, model inference and internet transit. Local storage and other laptop activity can affect these small samples. They cannot predict hosted performance.

## Boundaries and authorship

I used Codex for the implementation, test generation, execution and documentation of this independent exercise. Everything runs against synthetic fixtures. No hosted ElevenLabs account, customer calls, production keys, Inngest deployment or video calls were used. This is a single-machine demonstration with an intentionally small accepted schema and an unauthenticated local review screen. Keep it on loopback. Fingerprints and route keywords still deserve protection in a real system.

The example references the [ElevenLabs post-call contract](https://elevenlabs.io/docs/eleven-agents/workflows/post-call-webhooks) and [Python SDK](https://github.com/elevenlabs/elevenlabs-python). The [study guide](STUDY.md) covers design choices, breakpoints, practice changes and the limits of the replay test.
