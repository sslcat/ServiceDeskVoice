# Resolution Lab study guide

## Start with the failure

Picture a support desk that loses the reply after it requests a route change. A retry should recover the old result. It should never silently overwrite a colleague's newer decision. Explain the business consequence first, then walk through one event from the screenshot.

An API is a contract for a caller. MCP gives the client a way to discover tools and their schemas and to call them with structured arguments. Here a deterministic client plays the caller. Standard input and output carry the protocol between local processes. A model could select which tool to call, but the server must decide which data and operations the caller is allowed to access.

## Read the code in this order

| File | Trace one thing by hand |
| --- | --- |
| `../../app.mjs`, `handoff.mjs` | Follow the POST, the event key, the response fields and the loopback server's cleanup. |
| `fixtures.py` | Compare T-10 in two tenants. Draw the composite join to the assigned device. |
| `demo.py` | Locate the fixed event mapping, process launch, list of tools, retry, review and database reopening. |
| `server.py` | Find the trusted identity, structured return types and intentionally narrow policy errors. |
| `desk.py` | Follow the search, hash, unique key, transaction and conditional update. |
| `test_desk.py`, `test_report.py` | Reproduce one authorization denial, one conflicting recommendation, one transaction failure and one rendering check. |
| `report.html` | Compare the rows with raw JSON. Explain why the report escapes HTML delimiters and uses text nodes. |

## Interview questions and defensible answers

**What did this actually connect?** A local Node HTTP application and an MCP client/server pair through a fixture mapping. The ticket store and articles are synthetic. The CLI simulates the review. There is no live ITSM account or LLM in this extension.

**Why can a query produce no routing proposal?** FTS5 ranks token matches. A BM25 score orders the matches, and title matches have a larger weight. A missing or mixed-queue evidence set should trigger clarification. A single weak match can still be wrong. To improve this I would label ambiguous queries, measure incorrect routes and abstentions separately, then calibrate thresholds.

**How do the tools enforce scope?** The host chooses an operator when launching the process. Every ticket read includes tenant, agent and ticket. Matching the employee alone could attach another tenant's device. A missing record and a disallowed record share a bounded error. That is useful defense in depth. A remote system still needs authenticated identity, authorization and an independent reviewer.

**How are retries different from approvals?** A request key identifies an operation. Its payload fingerprint catches reuse with a different ticket or version. A retry of an accepted proposal returns its recorded state. An approval is a later conditional write. If assignment or version changed, the approval becomes stale. The host must read again and use a new event for a genuinely new request.

**What if the audit write fails?** The proposal or decision is in the same transaction as the audit insert. The interruption test forces a failure and checks rollback. The event table records business outcomes and excludes raw turns. It is neither tamper-proof nor a complete security log.

**What do the timings prove?** A local sample of 120 sequential lookups over a tiny synthetic corpus gave p50 3.53 ms and p95 4.85 ms. Sort and choose ranks 60 and 114. Cold startup is separate. There is no claim about inference time, accurate answers in production or concurrent throughput.

**What surprised you?** The initial server used an unparameterized dictionary. The client received no structured result. Declaring concrete response shapes and testing the actual protocol fixed it. A test of the Python function alone would have missed that failure.

## Practice personally

1. Run both decisions. Predict the version and queue before opening the report. Then explain why rerunning the whole script starts from a new fixture.
2. Add an invented ticket for an existing operator. Write an integration test that verifies the device and cited knowledge article. Repeat with the same employee identifier in a different tenant.
3. Add an article with a conflicting queue. Verify the proposal becomes `needs_context`. Explain why fixing the article alone should not change a replayed event.
4. Set a breakpoint after proposal creation. Change the version through a second connection, approve and inspect the stale result. Test how two pending events compete for the same ticket.
5. Change the title weight and add harder query pairs. Inspect rank and coverage. Distinguish exploratory cases from a held-out set before comparing results.
6. Trace a timeout before commit and another after commit. Sketch a transactional outbox and a restartable worker for a remote API with an idempotency key. Explain why the local commit and remote HTTP response cannot share a SQLite transaction.

## Advanced discussion

- How would a tenant-specific index change ranking and resource costs? How would a reindex affect request replay?
- What happens if a recommendation's policy changes between proposal and approval? Consider versioning the article and checking its current status at review time.
- How would you prove review identity, log who authorized the action, and handle an external timeout with an unknown outcome?
- What latency distributions would you measure separately for process start, tool discovery, model time, policy reads, queue contention and remote writes?

Codex assisted with the code and verification. Before presenting this work, implement at least one test and one policy change independently. Explain the parts you personally checked and distinguish design proposals from implemented behavior.

## References

- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
- [SQLite FTS5 and BM25](https://sqlite.org/fts5.html)
- [SQLite transactions](https://sqlite.org/lang_transaction.html)
- [Python SQLite interface](https://docs.python.org/3/library/sqlite3.html)
- [Node HTTP](https://nodejs.org/api/http.html)
