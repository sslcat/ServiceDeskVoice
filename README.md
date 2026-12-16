# Service Desk Voice

An independent, local demonstration of a synthetic dealership service desk. A typed customer turn is routed to an hours response, a simulated handoff request or a clarifying question. The browser offers text-to-speech playback where supported. Intent recognition is deterministic. There is no live phone, CRM, model provider or messaging connection.

Run `node --test app.test.mjs` with Node 24, then `node app.mjs` and open http://127.0.0.1:5186. Use synthetic examples only. The Node HTTP endpoint validates input and writes the event ID, intent and reply to SQLite. It does not store raw customer text. The client keeps the event ID on retry so one request creates one row. Tests cover routing, repeated delivery, persistence across database reopening, HTTP errors and history. A real CRM adapter would need consent, authentication, retention and handoff ownership rules.

For an interview, trace a retry after an unknown response: the same event ID returns its persisted result before any new action. Explain where a model could replace intent classification and why identifiers and side effects should remain outside the model.

## When the evidence changes

[Relay](examples/resolution_lab/relay/README.md) adds a TypeScript client to the Python service desk experiment. It reconnects after a lost reply, checks whether a ticket’s supporting evidence changed and records one simulated usage unit per accepted proposal. A local Qwen study shows why the model's prediction and the application's recorded action need separate measures.

[![Inspect a recorded change in the local Relay evaluation](examples/resolution_lab/relay/results/report.png)](examples/resolution_lab/relay/README.md)

## GraphQL feedback exercise

Run npm ci, node feedback-demo.mjs ACCESS, and node --test. The isolated exercise uses GraphQL.js to turn a small synthetic dataset into typed queries, enum filters and grouped counts. Queries execute locally. It does not include customer records, an NLP model, a hosted endpoint or a federated schema. The three GraphQL tests cover field selection, validation and aggregation.

Interview walkthrough: trace the variable from the document to the resolver and explain what changes when filtering moves to a database. Compare this query contract with the existing REST turn API.

## Ticket handoff over MCP

[Resolution Lab](examples/resolution_lab/README.md) links a synthetic HTTP handoff to a scoped Python MCP server. Inspect a ticket, retrieve cited guidance, retry a proposal and review its persisted outcome. The walkthrough includes reproducible checks, the raw measurements and a local browser report.

![Resolution Lab running on synthetic tickets](examples/resolution_lab/reports/handoff.png)

## Recovering a dropped post-call response

[Post-call review](examples/call_review/README.md) uses the ElevenLabs Python SDK offline to verify signed synthetic calls. Inspect the worker timeline, follow a retry across a Python queue and the Node desk, and reproduce both local timing runs.

![A retried synthetic conversation on the review screen](examples/call_review/reports/calls.png)

## Batch inference and routing decisions

[RouteBench](examples/route_bench/README.md) compares word-based retrieval and two MiniLM variants. Reproduce the CPU measurements and replay a case where a different group of requests changed the routing decision.

![Synthetic routing measurements and one replay](examples/route_bench/reports/decisions.png)

## When the menu changes a transcript

[Order audit](examples/order_audit/README.md) compares two decodes of each of 144 synthetic speech clips. A store menu helped recover 19 exact orders but lost one corrected order. The browser view makes the regression and the low success rate under strong noise easy to inspect.

![Local comparison of menu context and a cold brew order](examples/order_audit/results/order-audit.png)
