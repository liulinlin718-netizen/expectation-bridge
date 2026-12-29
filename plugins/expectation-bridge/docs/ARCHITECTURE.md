# Architecture

The plugin leaves Codex's runtime, scheduler and task planner unchanged. The skill supplies a small interaction policy. Python handles storage, time arithmetic and optional statistics. There are no hosted plugin services or additional model calls.

```mermaid
flowchart TD
    A[User request] --> B[Existing Codex planning pass]
    B --> C{Choice affects delivery?}
    C -->|Yes| D[Ask one focused question]
    D -->|User answer| B
    C -->|No| E[Deliverable and justified range or uncertainty]
    E -->|Single use| F[Visible briefing before execution]
    E -->|Tracked| G[Record plan and return briefing]
    H[(Optional local statistics)] -->|Prior comparable outcomes| G
    G --> F
    F --> I[Work and verification]
    I -->|Material updates if tracked| J[(Thread record)]
    G --> J
    J --> K[Read-only panel]
    I -->|Confirmed outcome if opted in| H
```

## Module boundaries

| File | Responsibility |
| --- | --- |
| [SKILL.md](../skills/expectation-bridge/SKILL.md) | Decide when to ask or announce. Load examples and command details only when relevant. |
| [expectation.py](../scripts/expectation.py) | CLI routing, explicit identity, hook input and bounded acknowledgements. |
| [plan_input.py](../scripts/plan_input.py) | Translate a small plan or a change into a versioned record. |
| [record_model.py](../scripts/record_model.py) | Validate identity, task shape and stored records. |
| [bridge_core.py](../scripts/bridge_core.py) | Serialize thread writes, bind turns and apply lifecycle transitions. |
| [budget.py](../scripts/budget.py) | Immutable initial estimates, remaining-range anchors and clocks. |
| [projections.py](../scripts/projections.py) | Produce concise chat responses, full status and reduced panel data. |
| [calibration.py](../scripts/calibration.py) | Local, opt-in prediction and chronological evaluation. |
| [record_storage.py](../scripts/record_storage.py) | Inspect storage and explicitly migrate records. |
| [host.py](../scripts/host.py) | Diagnose native plugin, skill and hook discovery on demand. |
| [dashboard.py](../scripts/dashboard.py) | Serve one read-only thread on loopback. The demo mounts synthetic examples in the same renderer. |

## Consistency

A thread ID maps to a SHA-256 filename under the selected local record root. The file includes the independent ID for validation. Writers use a short per-thread lock, compare task ID and revision, then replace a flushed temporary file. A stale client must read the latest state and reconcile. An unfinished task cannot be replaced by a compact start. A post-clarification start carries the previous revision.

The record retains the current task, up to 20 past tasks and 100 events. A task retains its first and most recent revisions, up to 100 in total. The 2 MiB limit evicts oldest archived tasks before rejecting an oversize current record. History is a convenience for diagnosis, not a durable audit log.

Automatic events carry no raw prompts into storage. A new prompt can bind a turn and a model, an update-plan event can remind the agent to align material changes, and a matching stop or interruption can invalidate time tracking. No callback issues tool-approval decisions. Hook errors return silently. Explicit CLI errors remain visible.

## Learning and time

The original range and the range shown to the user are frozen separately. Remaining estimates use a running-time anchor. A reliable finished duration, unchanged scope, known model and pre-work estimate are required for calibration. The cohort also includes category, verification level and timing basis. A rolling sample window gives the newer workload more influence. See [the learning reference](../skills/expectation-bridge/references/calibration.md).

A task write is authoritative. Statistics are a separate SQLite projection keyed by a prediction ID. A retry updates an unfinished row in place. A clear increments the scope generation to reject old completions. If SQLite is temporarily unavailable, status or the next start can retry the current result. No daemon is needed.
