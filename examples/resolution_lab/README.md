# Resolution Lab

A missed handoff is frustrating. A retried handoff that routes the same ticket twice can be worse. I wanted to explore how a service desk could use tool calls to look up an issue and propose a queue while keeping the final decision outside the tools.

The demo sends one invented request through the existing Node service. A Python host links its handoff event to a synthetic ticket, calls three tools over the Model Context Protocol (MCP), retries a proposal, runs a simulated review and reads back the committed state. No model, account, customer data, hosted API or paid service is required. Codex assisted with implementation, tests, measurements and documentation.

![Browser view of the local handoff report with its six stages, fixture checks and timing summary](reports/handoff.png)

The [two-workspace workshop](PARTNER.md) tests what happens when a second team reuses the first team’s ticket identifiers and has a different queue policy. It includes an executable rollout check and a deliberately wrong mapping.

[Relay](relay/README.md) extends this experiment with a TypeScript SDK, evidence checks across restarts and an optional local model comparison. Its tools and database tables are separate from the original three-tool demo.

## Try it

Use Node 24, uv and Python 3.12 with SQLite FTS5. From this directory run

```sh
uv sync --locked --python 3.12
uv run --locked python -m unittest -v
uv run --locked python demo.py --decision approve
uv run --locked python demo.py --decision decline --rounds 2 --output reports/local/decline
```

Open `reports/local/index.html` and `reports/local/decline/index.html` directly in a browser. Expand the raw data to compare the final queue, ticket version and audit rows. Each run uses a new temporary SQLite file and leaves only the report and JSON in the selected output folder. The Node handoff uses built-in modules. To run the parent repository's separate REST and GraphQL tests, run `npm ci` and `npm test` at the repository root.

## One event through the system

```mermaid
flowchart LR
    A[Node REST turn] -->|event and intent| B[Python demo host]
    B -->|stdio| C[MCP server]
    C --> D[Ticket and device lookup]
    C --> E[FTS5 article lookup]
    C --> F[Review proposal]
    D --> G[(SQLite)]
    E --> G
    F --> G
    B -->|after server exits| H[Simulated host review]
    H --> G
    G --> I[Readback and HTML report]
```

1. `handoff.mjs` starts a local Node server on an ephemeral loopback port. Only the event ID and intent cross into the demo host. A fixed fixture maps that event to ticket T-10.
2. `server.py` binds an operator at process startup. The tool schemas have no field for changing the identity. `inspect_ticket` uses both tenant and assignment filters and joins a device on tenant and employee. The fixture deliberately reuses IDs.
3. `find_guidance` quotes bounded tokens, uses English stemming and ranks matching articles with BM25. Title terms receive more weight. The recommendation is withheld if the top matches point to different queues or no article matches.
4. `propose_routing` reloads the ticket and computes the recommendation itself. An event key is scoped to the tenant and agent. Repeating the same operation returns its recorded state. Changing the ticket or version under the same key fails.
5. The host simulates a decision with `--decision`. Approval checks the original version, current assignment and empty queue in one conditional update. Declines and stale requests are terminal. Neither the approve operation nor a generic SQL tool is exposed to MCP.

## What the measurement means

The [recorded run](reports/results.json) used an Intel Core Ultra 5 225U on Windows 11, Node 24.22.2, CPython 3.12.15, SQLite 3.53.1 and Python MCP SDK 2.3.0. All 12 tiny lookup fixtures matched their expected first result or expected absence. They include eight supported queries and four with no matching article.

After one warm-up pass I measured ten fixed-order passes through those twelve queries. The 120 sequential client round trips had a median of 3.53 ms and a 95th percentile of 4.85 ms using nearest rank. The clock covers the client call, stdio transport, Python tool execution, SQLite connection and lookup, and response decoding. Startup and tool discovery took 1,357.3 ms separately. The Node handoff, policy review, network services and LLM inference are outside the timed loop. Raw samples are in the JSON file. Timing varies by machine and load.

## Scope and limitations

- The command-line profile and review flag are trusted fixtures. There is no user login, remote authorization, independent reviewer identity or real ticketing connector. A process with filesystem access can open the database.
- Search is lexical and English-oriented. The fixtures are a regression suite, so they cannot estimate real retrieval quality. Shared FTS statistics can influence ranking across tenants. A strictly isolated service could use separate indexes.
- SQLite serializes writers. A local transaction protects this database only. An external ticketing system needs a separate delivery and reconciliation design.
- The retry test exercises twelve submissions over four workers. Neither this check nor the latency run establishes capacity under production load.

See the [walkthrough and practice guide](STUDY.md) for failure cases, exercises and references.
