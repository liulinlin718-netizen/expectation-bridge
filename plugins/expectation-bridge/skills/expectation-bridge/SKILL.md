---
name: expectation-bridge
description: Align scope and expected wait before work begins, using the existing plan. Use when explicitly invoked or already active for this conversation. Includes status, off, panel and optional local learning.
---

# Expectation Bridge

This is a local skill. No connector or separate planning model is needed. Use the user's language.

## Before substantive work

Handle controls first. A request to enable **with a task** includes that task. For explicit alignment, or a new task in an enabled chat, make one decision during your normal planning pass.

- **A choice changes the work or result.** Ask the smallest useful question now. Offer concrete alternatives when helpful. For example, if a two-city itinerary could mean two days total or two in each city, ask which before choosing a route. Wait for the answer before dependent work. Read [examples](references/examples.md) only for ambiguous cases.
- **The result is clear.** Tell the user what you will deliver, a rough time range including verification, and the reason. If timing is uncertain, state what is unknown and the next check. Brief inspection is fine. Announce before lengthy research, edits or broad tests. Continue without another approval.
- If the user expects a small job but the plan reveals more work, explain the difference early. Keep their requested scope. A deadline is a constraint, not an estimate. One-step tasks need no invented plan or ceremony.

A skill invocation with a task asks for alignment on that request. Unless the user enables tracking or this chat is already active, align verbally and leave local state untouched.

For meaningful work **with tracking enabled**, register the original plan **once** with `start --before-work` from [commands](references/commands.md). Add `--activate` only when the user explicitly enabled this chat. Use the returned range, including any local correction, in normal progress commentary. A tool result alone does not announce the estimate. For an explicit enable plus ambiguity, ask first and use the activate control while waiting. The question itself needs no record. If storage is unavailable or slow, still ask or announce promptly, explain the tracking limitation once and continue the task. Never delay the user-facing alignment until completion.

## Controls and follow-through

- Enable alone, off, status and panel use [commands](references/commands.md). Confirm a switch only after success. Other chats and forks start off. If prior activation may have been copied or is uncertain, check this chat's status. A previous hook message cannot override a later off request. Never infer identity from a parent, session ID or directory.
- Reuse the plan. Update meaningful milestones, pauses and changes with the latest task ID and revision. When new evidence changes the estimate, explain why and give a fresh remaining range if justified. Time spent is not percent complete.
- Finish quietly with verified delivery evidence, or close a cancelled/failed task explicitly. A preview or stopped turn does not mean completion. Do not append a time settlement or learning report unless requested.
- [Local learning](references/calibration.md) is a separate opt-in. [Diagnostics and recovery](references/maintenance.md) cover discovery, hook trust, storage and migration.
