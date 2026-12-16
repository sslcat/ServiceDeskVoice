# Running a service desk pilot with two teams

I wanted to give a second implementation team a way to reproduce a first team's demo and catch configuration mistakes before any routing decision. Both teams call their first ticket T-10. Both reference E-17. One needs a headset, the other needs help with travel. Reusing the first team's queue map would produce a plausible but wrong result.

![Measured rollout showing distinct device and article IDs, one approved queue, one decline and a configuration mismatch holding both proposals](reports/partner.png)

This is an independent local exercise with synthetic fixtures. Codex assisted with code, automation, the comparison report and documentation. The run uses the MCP Python SDK. There is no hosted workspace, commercial tenant, live model or real approval identity.

## Run the workshop

Use Python 3.12 with SQLite FTS5, uv and Node 24. From `examples/resolution_lab` run each command separately.

```sh
uv sync --locked --python 3.12
uv run --locked python -m unittest -v
uv run --locked python partner.py --output reports/local/pass.json
uv run --locked python partner.py --plan partner_mismatch.json --output reports/local/blocked.json
```

The last command deliberately exits with code 2. Each run logs two expected denials for T-12, a ticket neither operator owns. Review the output after both runs.

```sh
uv run --locked python partner_report.py reports/local/pass.json reports/local/blocked.json --html reports/local/partner.html
```

Open the HTML in a browser. The sample [first run](reports/partner_pass.json) and [mismatch run](reports/partner_blocked.json) include the SHA-256 of each input after normalizing line endings. Each run uses a fresh disposable database. The temporary files hold only invented data.

## What to agree before the pilot

| Owner | Ask during discovery | Demonstrate |
| --- | --- | --- |
| Support lead | Who owns this ticket and which queue can accept it? | A ticket assigned elsewhere is unavailable. Each workspace has its own device and article. |
| Implementer | Which identifiers are unique only inside this organization? | Open the two plans side by side and trace the same event key through two workspaces. |
| Reviewer | What must a person confirm? | Check the evidence, the proposed destination, the assignment and version before allowing an update. |
| Operations | When should the rollout stop? | Alter the west expectation to finance. Confirm that neither team reaches review and neither queue changes. |

## Implementation

```mermaid
flowchart TD
    A[Two expected mappings] --> B[Start a separate local MCP session per operator]
    B --> C[Check tool names, arguments, evidence and assignment]
    C -->|Unexpected mapping| D[Hold both workspaces and verify zero proposals]
    C -->|Both match| E[Propose twice per workspace under the same event ID]
    E --> F[Host simulates one approval and one decline]
    F --> G[Reopen SQLite and verify final queues and audit counts]
```

The preflight in [partner.py](partner.py) checks both operators before making any proposal. Tool names and argument names are pinned. The launch command stays in the host. [server.py](server.py) chooses the operator from a fixture and [desk.py](desk.py) scopes reads, handles repeated events and checks ticket versions. [partner_report.py](partner_report.py) escapes displayed values and reads only the two saved JSON results.

In the first run, two proposals produced four audit rows, one proposal and one outcome per team. The north ticket moved to equipment. The west ticket remained unassigned. The wrong expectation in the second run produced zero proposals and zero audit records. This exercise tests correctness. The [query timings](README.md#what-the-measurement-means) describe a separate workload.

## Hand over the implementation

Have the second team run both cases unaided. Ask them to demonstrate the mismatch and trace the event through a fresh database. A mismatch requires confirming the expected policy with the queue owner before editing the plan. An unexpected tool or process failure requires investigating the error. Neither case should be counted as a successful demonstration. Revert the plan to the last reviewed version and rerun from an empty fixture.

The all-or-nothing check covers initial mapping errors. The two independent reviews are not an atomic distributed transaction. A real integration would need authenticated identities, independent reviewer permissions, change tracking for knowledge articles, durable reconciliation after a partial failure, and monitoring for stale reviews. Removing a local fixture would never undo a real ticket update.

See [the interview walkthrough](PARTNER_STUDY.md) for exercises and limitations.
