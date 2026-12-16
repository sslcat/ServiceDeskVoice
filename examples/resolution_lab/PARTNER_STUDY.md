# Partner rehearsal | Study and interview guide

I used Codex to help implement the Python harness, tests, simulated cases and browser report. Before explaining the work, run both plans yourself, change one expected queue and predict every row. Describe your actual contribution.

## Mental model

The plan is an operator's expectation. An MCP session is a local conversation with a tool server. The plan cannot change a ticket or define a command. The harness first compares actual read-only tool results with expected values. Only a clean comparison for both operators permits a proposal. The reviewed ticket update is a separate host operation.

1. Trace `partner.json` through `plan_from`. Check the fixture field names and explain the two required identities.
2. Trace `probe` to `inspect_ticket` in `server.py` and `diagnose` in `desk.py`. Explain why the device join needs both tenant and employee.
3. Trace `propose_twice` to the request key and fingerprint. Both operators reuse trial-1. Replay does not mean the operator authorized a change.
4. Trace `review` back to the stored ticket version. Read the saved reports and explain why four audit rows correspond to only one new queue.
5. Follow the rendering of an unexpected queue in `partner_report.py`. Compare the output of a rehearsal with the checked-in examples.

## Questions and accurate answers

**Why do two reads before proposing anything?** It surfaces an incorrect expectation in either workspace before creating a review task. It adds process startup cost, and a change between the preflight and a proposal is still possible. The server checks ticket state again. An article could change independently.

**What did the experiment establish?** On two fixture configurations, the valid plan produced two distinct proposals, four audit events and one committed queue. A wrong expectation stopped both proposals. The experiment did not test a hosted enterprise rollout, model quality or large-scale latency.

**Where is human approval enforced?** Only the host calls the demo review function. The MCP server doesn't expose that capability. The decision is simulated. A real reviewer would need a separately authenticated identity and an auditable policy decision.

**What if the process fails halfway through?** Replays are scoped by tenant, operator and event. A real implementation should persist workflow state, reconcile external IDs before retry, and mark partial completion explicitly. A fresh demonstration database cannot provide cross-run recovery.

## Practice and advanced follow-up

- Reorder the two mappings. Before running, predict what should change in the report. Confirm the queues still follow profiles.
- Make both decisions declines. Check the request state, audit counts and persisted queues. Add a test for this variation.
- Break a mapping and the tool contract separately. Explain why one yields exit 2 and the other raises an exception.
- Design a process for refreshing a knowledge article while a proposal is pending. Show how an article digest could invalidate a stale review.
- Design a third workspace with a different authentication provider. Describe where an authenticated principal would be translated into a fixed grant. How would you restrict support access and bound tenant concurrency?

Read the official MCP [tool contract](https://modelcontextprotocol.io/specification/2025-11-25/server/tools), [stdio transport](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) and SQLite [transaction rules](https://www.sqlite.org/lang_transaction.html). Practice explaining the two-session read and proposal stages without opening the README.
