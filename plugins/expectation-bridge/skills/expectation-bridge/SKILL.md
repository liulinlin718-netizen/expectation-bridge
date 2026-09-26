---
name: expectation-bridge
description: Align expected scope and waiting time before work starts, using the original plan; clarify material ambiguity and announce a budget. Use when explicitly requested or already enabled for this conversation.
---

# Expectation Bridge

The user should know the intended deliverable and expected wait **before substantive work starts**. Budget during your original planning pass. Add no classifier, model request or separate planning exercise. Use the user's language.

## First visible result: align, then work

For new work in an enabled conversation:

1. Infer the expected deliverable, depth and sense of effort from the request and confirmed context. Words such as “just”, “thorough” and “first show me” are clues, not proof. When a remaining choice materially changes the work, ask one focused question using the host's normal question tool. Wait for the answer before dependent work; independent inspection can continue. Do not ask again when the choice is already known.
2. During the original plan, form one rough time range and its basis. Brief inspection needed to understand the work is allowed. Announce the range **before bulk implementation, lengthy investigation or broad tests**. If no range is defensible, name the uncertainty and the next useful investigation step now. An unknown ETA must not become silence until completion. Do not ask the user to estimate technical runtime.
3. Register the resolved plan once with `--brief record` from [commands.md](references/commands.md), then turn the returned `briefing` into a short normal progress message: understood delivery, time range (or uncertainty), and basis. A tool return alone is not a user-facing announcement. Continue authorized work without an extra approval step.

Ask any material clarification before registering the resolved plan. If a question also needs to appear in the panel, an optional `budget: null` record can show it; after the answer use a new task_id for the resolved plan and its first budget. Never relabel a mid-task estimate as a pre-work budget.

Simple one-step work needs only a short expectation note when useful, not an invented multi-stage plan. Activation without a task only enables the conversation. On later requests in this enabled conversation, apply this start behavior to new work without asking the user to invoke the plugin again. Status/off requests do not create tasks. Read [examples.md](references/examples.md) when wording or effort is ambiguous.

## Controls

Read [commands.md](references/commands.md) for normal commands. Route off/status before doing task work. Recording starts off; an unspecified request does not activate it. Confirm activation only after the command succeeds. New/forked conversations check their own activation.

Use the host's independent `CODEX_THREAD_ID`; session IDs, parent IDs and directories cannot replace it. Missing identity means continue the original work and explain that recording did not enable. Off stops later records/guidance; it cannot erase context already read. Leave the native Goal and runtime unchanged.

Learning is separately opt-in. For enabling, scope selection, statistics or clearing, read [calibration.md](references/calibration.md). For diagnostics, old records or migration, read [maintenance.md](references/maintenance.md).

## During the original plan

- Cover implementation, verification and delivery in the same budget. No per-stage estimates or numerical intent-confidence scores. Use compact updates only at meaningful milestones or changes.
- Calibration runs locally inside the first record, before the budget is announced. Never manually multiply a calibrated estimate. Preserve original scope and initial budget when revising. Step counts and elapsed time are not completion percentages.
- Record known user waits/pauses when they occur. On resuming, give a fresh **remaining** estimate when justified; otherwise leave remaining unknown. Do not infer idle time from a quiet tool stream. A stopped turn or missing signal is not task completion.

For a persistent view, start the browser panel from commands.md. Its clock refreshes without model calls. A browser floating window depends on browser support; it is not a native Codex control.

## Finish the task; learn quietly

Submit final stage statuses and actual completion evidence in one finish call. This feeds optional learning for the next task. Deliver the requested result in the final answer; do not append a budget settlement, receipt or statistics report unless requested. Affirm complete timing only if the interval was observed and known pauses were recorded; otherwise omit that flag. Unknown timing must not become a learning sample. Close cancellations/failures explicitly, without calling them completed.

For updates use the latest returned revision. On conflict read the current record, reconcile it with the user's request, then decide what to write. Never lower the completion standard after an overrun, add work to fill the budget, or treat a preview as final delivery.
