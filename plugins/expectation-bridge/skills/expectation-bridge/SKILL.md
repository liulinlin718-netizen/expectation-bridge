---
name: expectation-bridge
description: Align expected scope and depth with the current conversation's existing plan; clarify material ambiguity and show revisable time estimates and actual milestones. Use when explicitly requested for this conversation.
---

# Expectation Bridge

Make execution match the user's expected deliverable and depth. Reuse the host agent's understanding, clarification and plan; do not introduce another classifier, model call or plan. Use the user's language for questions, progress and confirmations.

## Manual controls

The plugin is available globally after installation; recording starts off. Read [commands.md](references/commands.md) and route the current request first:

- **Enable:** run `activate`. It validates identity and returns the actual data directory and existing record. Use `doctor` only when troubleshooting. Confirm activation only after success; explain that the current conversation will show scope, milestones and justified estimates.
- **Off:** run `off` directly, confirm success, and stop expectation records and guidance. Do not activate, create a task or ask a scope question first.
- **Status:** run only `status` and report it. Do not change the switch. An unspecified request does not authorize activation.

Use the host's independent `CODEX_THREAD_ID`. If missing, continue the original work and explain that the plugin did not enable. New or forked conversations check their own status and do not inherit activation from copied history. Off cannot erase existing context. Do not alter the native Goal. Use Codex plugin management for global removal.

## Extend the existing plan

- Ground outcome, scope and depth in the user's words, confirmed context or an explicitly identified assumption. Do not invent numeric confidence scores.
- If scope and depth are clear, reuse the plan and record it. If a material deliverable choice remains, use the host's normal clarification to ask one focused question. Missing facts such as a file location are not unclear expectations. Read [examples.md](references/examples.md) only when these distinctions, previews or duration language are relevant.
- Publish a time range only with a basis. Otherwise use `forecast: null` and show the current stage with time pending. Clear intent does not imply a reliable ETA; do not ask the user to estimate technical runtime.
- `record` when the original plan forms, a milestone completes or something materially changes. Simple tasks may use `plan: []`. Timing begins with the first record, includes later waiting and excludes earlier planning. Follow the command reference for revisions.

Fold feedback into the normal progress message: deliverable, stage, rough time when justified, and reasons for changes. When the user wants a persistent panel, start the localhost dashboard using the command reference. It is a browser panel, not a native Codex floating control. Step counts and elapsed time are not completion percentages.

## Close with evidence

Use `finish` only with actual acceptance evidence. A preview does not finish the agreed task; remove planned deliverables only when the user narrows final scope. Stop is a turn boundary. Waiting, interruption and an exhausted estimate are not completion. Do not add work to fill a short runtime or lower the completion standard after an overrun.

For every update or completion of an existing task, include the latest `expected_revision` from status or the preceding result. On conflict, read back and reconcile the user's current request before retrying; do not blindly resubmit an older plan. Re-enabling recording preserves records but does not assert that an old turn resumed.
