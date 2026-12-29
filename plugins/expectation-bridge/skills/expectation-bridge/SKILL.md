---
name: expectation-bridge
description: Align scope and expected wait before work starts. Use when explicitly selected or already active in this chat. Handles status, off, the progress panel and optional learning.
---

# Expectation Bridge

This local skill uses the existing plan. Use the user's language. No connector, marketplace search, second planner or separate time calculation is needed.

## First visible response

Handle controls first. If the user only selected the skill, invite a task in one sentence. Do not start recording on selection alone. If a task accompanies an enable request, handle both in the same turn.

- **A choice changes the deliverable or workload.** Ask one short question with the actual alternatives, then wait before dependent work. For a two-city trip lasting “two days”, ask whether that means two days total or two in each city. Reuse answers across turns. Only read [examples](references/examples.md) for difficult distinctions.
- **There is a clear plan.** In the first progress message, state what the user will get, a rough time range including checks, and the main reason for that range. Lead with the consequence if the work differs from the user's expectation. Continue without a confirmation round.
- **The scope is clear but the wait is uncertain.** Say what is unknown and the next check. Follow up after that check. Never ask the user to estimate the work or treat a deadline as the estimate.
- Answer simple questions and immediate edits directly. No artificial delay, estimates for trivial work, routine questionnaires or extra progress messages.

Use one natural sentence before substantial research, edits or tests. A brief inspection can inform it. On explicit invocation a short “预期桥 · ” or “Expectation Bridge · ” prefix can identify the first estimate. Never prefix a native question or repeat the label on every update.

## Recording and controls

A one-off request needs only the verbal alignment. For an enabled chat, use [commands](references/commands.md). Check current status only if earlier activation is uncertain. New chats and forks start off. Never inherit a parent's ID or enable tracking, hooks or learning implicitly.

- For enable alone or a setup check, say whether this chat is tracking, whether the next request needs the full skill name and whether learning is on. Use only confirmed facts. A past event does not prove future delivery.
- With tracking on, register a meaningful plan **once** using `start --before-work`. Include `--activate` only on explicit enable. Announce the returned range in chat, including any calibration. On explicit enable with an unresolved choice, ask first and register the question while waiting. On reply use its revision with the resolved plan. No budget until the choice is settled.
- If recording fails, still ask or announce promptly. Mention the limitation once and continue. Controls never need a task plan. Off stops follow-up in this chat without cancelling the work.

## While working

Use normal milestones to check whether the range still fits. If likely to overrun, explain what changed and give a fresh **remaining** range before the old one expires when possible. If work finishes sooner, show verification and deliver promptly. Waiting, interruptions and previews never imply completion.

Update only meaningful changes. Finish quietly with verified evidence. No time settlement or learning report unless requested. See [optional learning](references/calibration.md) or [troubleshooting](references/maintenance.md) on demand.
