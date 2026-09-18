# Architecture

Expectation Bridge records and displays the host agent's interpretation of a task. It does not execute the task or call a separate model.

```mermaid
flowchart LR
    U[User request] --> A[Existing agent understanding and plan]
    S[Explicitly enabled skill] --> A
    A --> Q[Focused clarification when needed]
    A --> R[Validated expectation record]
    H[Host lifecycle hooks] --> S
    R --> L[Local per-conversation store]
    L --> D[Read-only browser dashboard]
    A --> E[Completion evidence]
    E --> L
```

## Responsibilities

| Component | Responsibility |
|---|---|
| `skills/expectation-bridge/` | Scope/depth interpretation and user interaction using the existing model; examples read only when useful |
| `scripts/expectation.py` | CLI, explicit activation and non-blocking hook handling |
| `scripts/bridge_core.py` | Record validation, revisions, file locks and status projection |
| `scripts/dashboard.py` | Loopback-only authenticated reads for one fixed conversation |
| `web/` | Shared live/demo renderer, bilingual chrome and browser floating view |
| `tools/` | Allowlisted release packaging and developer installation/export helpers |

## Record semantics

An expectation has `outcome`, `scope`, `depth`, supporting `evidence` and any `unresolved` choice. An unclear expectation requires a focused question with concrete alternatives. This is structural validation; the model judges meaning.

`plan` refers to the original agent's milestones. `forecast` is either a justified minimum/maximum total duration or `null`. A known task with unknown duration can proceed without another scope question. Time starts at first registration and includes later waiting.

Updates carry a task ID, revision and reason. Stale optimistic revisions are rejected. Completed records are immutable; follow-up work gets a new task ID. Explicit completion requires the effective plan to be complete and supporting evidence to be provided.

## Conversation identity and hooks

The CLI uses the host's independent `CODEX_THREAD_ID`. Hook payload identity must not conflict with the environment. Shared session IDs and working directories are not identity fallbacks. Manual `--thread` is for isolated tests and standalone use.

Inactive or unidentified hooks return no guidance. Active hooks reference the skill and only synchronize material changes. Stop means the turn ended, not the task finished. Missing reliable turn identity does not justify guessing which task was interrupted.

State filenames hash the conversation ID. Existing reads and writes share a bounded file lock, and writes use atomic replacement. Lock contention or hook errors cannot block the harness. This is an application-level routing boundary, not a security sandbox or a promise that copied conversation history has no influence.

## Data and demo

Data lives in `--data-dir`, an absolute `EXPECTATION_BRIDGE_DATA`, or `~/.expectation-bridge` by default (since 0.3.1). The default is independent of temporary storage, plugin versions and Codex profiles. Hook and CLI configuration must use the same data location. Explicit migration copies validated records from the previous temporary location or a backup, preserves source files, and never overwrites a different destination record. Preview does not change records; partial copies can be retried. Turn bindings are cleared so restored records are not evidence of a live turn.

The live panel exposes reads only. It uses bearer-token authentication, fixed-conversation routing and local Host/Origin checks. The demo uses a browser-local scripted provider; it is not evidence of semantic accuracy or real host event delivery.

UI language changes labels and sample data. It does not translate or rewrite a real task's recorded content.
