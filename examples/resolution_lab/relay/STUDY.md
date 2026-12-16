# Relay learning and interview guide

## Explain it in a minute

A ticket can look unchanged while the policy behind it changes. A saved tool request needs to answer two questions. Is this a retry of a request already accepted? If it is new, is its evidence still valid? Relay answers those questions before creating a proposal for review. It also checks whether a small local language model makes better choices when fresh evidence is available.

This is an AI-assisted personal demonstration. Codex implemented the extension and ran the measurements. Practice making and testing the changes below yourself before discussing them as personal expertise.

## Read the code in this order

1. [demo.ts](demo.ts) starts two real stdio sessions. Find the file containing the proposed action and identify why resuming uses its original bytes. The CLI deliberately ignores a response and drops the session. It does not simulate every possible crash.
2. [client.ts](client.ts) uses the Model Context Protocol to discover and invoke tools. TypeScript catches mistakes while editing. Zod checks what actually arrives at runtime. Compare a malformed input, a rejected tool call and a valid result whose status is a conflict.
3. [tools_stdio.py](tools_stdio.py) binds a demo profile to the server process. Read [the parent policy](../desk.py) to trace operator scope and FTS5 results. A separate workspace uses the same ticket ID. Explain why the tenant and actor are both in the action key.
4. [engine.py](engine.py) builds a digest of the observed evidence, then checks the original operation before opening a new proposal. The transaction reserves the writer before the read that decides whether to write. The unit row and proposal commit together. An integrity failure must leave neither.
5. [cases.py](cases.py) creates an initial state and four branches. [run_study.py](run_study.py) compares two predictions and queries actual rows to score the host. [report.py](report.py) rebuilds every world from saved observations and verifies the SQL outcomes without running the model again.
6. [position_check.py](position_check.py) is explicitly exploratory. Start by reviewing case 01 in the policy-change row of the report. The issue and article ID remain unchanged. The queue recommendation changed. The model repeated equipment. The host withheld the proposal.

## Technical interview questions

**Why check a receipt before checking for drift?** The original action may already have committed before the caller lost the response. A matching payload should recover the original result, even if the evidence changed later. The receipt describes a historical request. A different choice on that key is a conflict.

**Did the new prompt improve the model?** Both cached and refreshed predictions scored 12/48. Across 60 calls the model always returned A. The program correctly requested clarification in 12 other cases by checking conflicting evidence. Crediting those to the model would double its apparent score.

**Can a blocked operation count as success?** It can satisfy a guard requirement and still leave a task incomplete. There were 24 such cases. Twelve justified proposals each consumed one simulated unit. The replay of each added zero. No queue writes occurred.

**What could explain the letter bias?** Moving A to the end and remapping its meaning did not change the chosen letter in this small challenge. Direct copying showed all four letters were possible. Test a new dataset with balanced answer positions, additional models and unconstrained text before assigning a cause. Preserve the original negative finding.

**What does the latency measure?** A median near 496 ms and p95 near 559 ms on the recorded CPU run describe local sequential requests with one output token. They cannot support claims about distributed throughput, cold starts or end-user turn latency. A follow-up could vary concurrency while tracking queue time separately.

**What changes in a multi-worker deployment?** Consider authenticated identity, immutable policy revisions, an explicit retention period for action keys and a transactional outbox for external effects. A unique constraint alone does not cover a remote side effect. Explain the retry contract of the destination first.

## Debugging and hands-on drills

- Run the SDK example twice against the same file. Predict the second receipt, change the queue for the committed key and explain the conflict. Repeat with a new key. State why assigning fresh keys to retries defeats duplicate protection.
- Read the rollback test in [the Python suite](checks/test_relay.py). Trigger a unit insert failure, inspect both tables and restore the fixture. Compare to the 16 concurrent attempts with the same payload.
- Reproduce the lexical collision in the words “Software license request”. A term shared with the equipment article brings in another queue. The test keeps that failure visible. Try a separate retrieval method and evaluate ambiguity on new cases before accepting it.
- Change the order of a stored response in a disposable test fixture. Confirm that the prompt digest or state check fails. Do not change the frozen study or remove an assertion to accept a mismatch.
- Add a fourth queue and design a revised menu protocol. Decide what stays fixed in the comparison and choose the scoring rule before collecting new data. Explain why four branches per request do not produce 48 independent samples.

For further study, read the [official TypeScript client guide](https://github.com/modelcontextprotocol/typescript-sdk/blob/main/docs/get-started/first-client.md), [Python MCP servers](https://py.sdk.modelcontextprotocol.io/servers/), [SQLite transactions](https://www.sqlite.org/lang_transaction.html), [Node TypeScript support](https://nodejs.org/download/release/latest-v24.x/docs/api/typescript.html) and [Anthropic’s discussion of agent outcomes](https://www.anthropic.com/research/demystifying-evals-for-ai-agents).
