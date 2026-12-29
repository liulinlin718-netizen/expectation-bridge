# What should happen before work starts?

The user should know what the agent plans to deliver, why it may take that long, and where an unanswered choice could change the work. The plugin adds one decision to normal planning. It does not run a second planner or require approval for a clear task.

| Request | First visible response | Next action |
| --- | --- | --- |
| “Plan a two-day trip to Yueyang and Changsha.” | “Do you mean two days in total or two in each city?” | Wait for the answer before choosing a route. |
| “Fix sign-in and test both password cases.” | State the fix, checks, rough range and basis. | Proceed with the original plan. |
| “Investigate why payments fail.” | Name the uncertainty and first diagnostic check. | Investigate and give an estimate when justified. |
| “Show me a preview first.” | Explain which part is ready to preview. | Preserve agreed implementation and checks unless the user changes scope. |
| “That was fast. Did you actually test it?” | Show evidence against the agreed standard. | Complete any missed work. Avoid extra waiting for appearance. |

## State and timing

- With no recording request, a single explicit call can align verbally. For ongoing tracking, enable this chat explicitly. New chats and forks have independent state.
- A meaningful tracked task starts with one compact JSON plan. A normal start can both enable tracking and return the first briefing. Use the returned estimate in a visible message before long research, editing or broad tests.
- When someone enables tracking with an ambiguous task, ask first and record the question while waiting. A resolved start follows that revision. No waiting period or speculative budget trains the next estimate.
- A fresh remaining range is anchored to execution time when issued. Pausing, changing scope or losing observation invalidates the previous countdown. At normal milestones revise a likely overrun early. When the range expires, hide the old countdown and ask for an updated estimate. Retain the original estimate.
- Stage progress is based on recorded steps. Only explicit verified completion makes a task complete. A stop signal records uncertainty. Interruptions pause a matching task. Failed and cancelled work is closed separately.
- Finish records evidence for that task. Optional statistics can affect a future first estimate. No end-of-task time report is required.

## Evidence limits

The controller records the agent's assertion that it estimated before work and that timing was complete. It cannot prove the order of messages or observe unreported pauses. A matching hook indicates receipt of an event. It does not guarantee that a model will follow an instruction or that the next message will contain that event.

See the [command reference](../skills/expectation-bridge/references/commands.md) and [learning criteria](../skills/expectation-bridge/references/calibration.md).
