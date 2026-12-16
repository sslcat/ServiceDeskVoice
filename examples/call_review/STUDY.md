# Explaining the post-call exercise

## Start with the failure

A webhook delivers an event over HTTP. If a response disappears, its sender cannot know whether the receiver saved anything. Similarly, a worker might finish the downstream operation and lose its own chance to mark the job complete. A retry is safe only when both boundaries have a plan for duplicates.

I used AI assistance to implement and test this exercise. Before discussing it as my own technical work I should run the walkthrough, predict the state transitions, make one change independently and reproduce the test outcome. The SDK check is offline. I cannot describe this as deploying voice agents or operating production infrastructure.

## Walk one ID through the code

1. In [demo.py](demo.py), find `fixture`, `deliver` and `workload`. Predict 24 valid deliveries, one conflicting request, 13 worker claims and 12 saved turns. Use `demo-001` as the example.
2. In [events.py](events.py), follow the timestamp window and SDK check. HMAC uses a shared secret to authenticate bytes. JSON parsing and reserialization can change whitespace, which changes the signature. A valid signature alone cannot distinguish two copies inside the time window.
3. The receiver validates a limited schema and hashes the accepted conversation before extracting routing tokens. This is a different check. It compares validated content across deliveries. Unmodeled fields and envelope time are ignored. A content digest can still reveal information through guessing, so do not call this anonymization.
4. In [queue_store.py](queue_store.py), `BEGIN IMMEDIATE` reserves the writer position. WAL lets readers see a consistent snapshot. There is still one writer at a time. The state change and its history entry share a transaction. The owner token is a temporary right to finish this attempt.
5. In [api.py](api.py), point to the HTTP call between two short transactions. A receipt is accepted only for the expected event and one of the three route values. Losing the response triggers a retry. A stale owner cannot overwrite the new decision.
6. In [app.mjs](../../app.mjs), show the key lookup and the turn primary key. The synthetic interruption is forced after the first write. The next attempt repeats the HTTP call with the same event key. The desk reuses its saved result.
7. In [board.html](board.html), inspect `GET /runs` and the ordered state history. The first worker's loss is visible even though the outcome is green. Compare a normal call to the expired lease and explain what operations staff might ask next.

## Questions to practice aloud

**Why return a 202 response?** The transaction accepted durable work. The downstream desk has yet to act. A 200 on a repeat only acknowledges the known content. A conflicting update needs separate handling so we cannot silently overwrite the original.

**Is delivery exactly once?** Two attempts can reach the downstream service. The tested outcome is a single recorded desk turn per stable key. An arbitrary external action, such as actually sending a message, would need an equivalent downstream idempotency contract or a reconciliation path.

**What happens after a third timeout?** The job stops. In a real system the operator would inspect the downstream result by event ID before any manual replay. A timeout leaves the side effect ambiguous.

**Why SQLite?** It gives a reproducible file-backed transaction with little setup. Writes serialize and leases rely on local time. Multiple machines would call for shared transactional storage, a common clock and careful selection of eligible rows. Consider database row locks and a bounded worker pool. Establish partition and fairness rules before measuring throughput.

**What do the numbers mean?** Each published run measures 120 sequential local calls after 12 warmups. A p95 of about 22 ms for dispatch includes claim, loopback HTTP and finish. It says nothing about time to first audio, model quality or peak traffic. To test contention vary parallel workers, record queue wait separately and inspect the distribution by stage.

**How is a product issue different from a transport issue?** A customer saying “don't connect me to a human” illustrates a false positive for the keyword route. A replay guard will not fix this. Build a labeled set including negation and ambiguous requests, measure false handoffs and request clarification when uncertain.

## Practical drills

- Run `uv run --frozen python -m unittest -v test_review.QueueTest`. Draw the retry times, predict the result of an exact-deadline finish, then trace the SQL predicate.
- Stop after the first desk write in `workload`. Inspect queue state and desk history before and after reopening the queue. Explain why a single database transaction cannot include the remote HTTP effect.
- Add a signed event whose final customer message is blank. Write one test that establishes which earlier message wins, and another where all messages are empty. Explain the distinction between invalid JSON and invalid conversation shape.
- Add a queue-wait value using history timestamps with a fake clock. Render it without leaking ownership tokens and update the keyboard and narrow-screen browser checks.
- Design an operator reconciliation path for a dead job. Require an audit record and a downstream lookup. Describe two operators retrying at once. Demonstrate with synthetic calls only.

## Sources to read

Review the [webhook format](https://elevenlabs.io/docs/eleven-agents/workflows/post-call-webhooks), [SDK](https://github.com/elevenlabs/elevenlabs-python), [SQLite transactions](https://www.sqlite.org/lang_transaction.html), [WAL](https://www.sqlite.org/wal.html) and [Inngest durable execution practices](https://www.inngest.com/docs/durable-execution/best-practices). Compare the explicit lease in this program with a workflow platform's retried steps. Do not claim a hosted platform integration from that comparison.
