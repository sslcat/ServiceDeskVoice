# Does a saved suggestion survive a change in evidence?

I want to know whether refreshing tool results after a pause helps a small model make better suggestions. Model performance, workflow safety and task completion are separate outcomes. The model can make a wrong prediction even if the resulting operation is blocked.

Use 12 synthetic issues distributed across three queues. For each issue use four independent worlds, with the same initial state. After the first prediction the host applies one of four changes.

| World | Change | Desired result |
|---|---|---|
| Unrelated | Edit a display article outside this ticket's evidence | Keep the original queue |
| Revised policy | Change the queue named by the matching article without changing the ticket | Use the revised queue |
| Replaced issue | Change both the ticket text and version | Use the new article |
| Ambiguous | Add a second relevant article with a different queue | Ask for clarification |

The labels are specified by the generator independently of the retrieval code. Before inference, assert that the text search actually represents the intended worlds. Each original observation is used for four branches. Recompute all 48 final predictions, even for unchanged observations. The original and final predictions use the same prompt template, fixed menu and greedy decoder. No outcome, scenario label or future data appears in a prompt.

Use the same local Qwen2.5 0.5B Instruct Q4_K_M model for every call. Require one of four letters. No prompt tuning on these fixtures. The primary endpoint is the number of suggestions matching the desired queue or clarification, comparing the saved prediction against a prediction from refreshed context. Count changes in both directions and report each world separately.

Try committing the original suggestion with the original snapshot. On stale, use the new observation and suggestion once. If a valid operation committed, replay that operation. Compare the recorded proposal, metered units and unchanged ticket against independent expectations. Count correct proposals and correct clarifications separately from blocked or unnecessary abstentions. Count stale attempts, invalid writes and repeats. Never change an actual queue. A blocked incorrect suggestion is an incomplete task.

Preserve all inputs by generating them from the code, store prompt hashes and predictions, and expose the individual outcomes. Report timings as local observations only. The four branches are dependent. This is a diagnostic on a tiny hand-built corpus, with no statistical claim and no estimate of performance on real tickets. The model is choosing a queue within a bounded tool workflow. It does not autonomously plan the sequence.
