# Pre-work expectation alignment

The primary outcome is a user who understands the intended delivery and expected wait before substantive execution. A completion report cannot replace that moment. Runtime speed and the agreed completion standard remain unchanged.

## Interaction contract

1. Explicit activation enables this conversation. For each new task, the same agent uses its normal understanding and original plan.
2. A material scope/depth ambiguity produces one focused question. Independent inspection may proceed; work depending on the answer waits. Clear scope with uncertain runtime produces an explanation of uncertainty, not a question asking the user to estimate the work.
3. During original planning, the agent supplies a rough range or an unknown estimate. Brief inspection is allowed before this point. The announcement precedes bulk implementation, lengthy investigation and broad tests.
4. `--brief record` saves the existing plan and returns the delivery, time range, basis and learning source in one call. The agent conveys that result through normal commentary. Saving it is not proof that a user saw it.
5. Meaningful changes update the same agreement. Final delivery addresses the original task. A single finish call supplies optional learning feedback; there is no mandatory settlement interaction.

No second planner, model request, polling agent, native runtime patch or tool-blocking gate is involved. The startup instruction is a plugin skill; trusted host hooks reinforce it. Their output is guidance, not an execution barrier. [Official hook interface](https://learn.chatgpt.com/docs/hooks).

## Implementation

- The prompt hook describes the pre-work behavior and points to the installed skill path. The plan hook can also run before a task record exists; this repairs the skipped-first-plan case.
- Off/status routing stays first. Other conversations start disabled. A new prompt for an ongoing task does not imply a new estimate or a new scope.
- `--brief` returns a small presentation payload without revision history. Clarification returns `action: ask`; a resolved expectation returns `action: announce`, including `time_range: null` when uncertain. Disabled and terminal tasks return no briefing.
- Explicit clarification records pause the execution clock. Prefer asking normally before registering the resolved plan. If a panel question was recorded first, the resolved plan gets a fresh task ID and a pre-work budget; the preliminary record remains excluded from learning.
- The dashboard places the budget before the plan stages. The demo explicitly separates the initial announcement from simulated execution. Its start button is only a demonstration control, not a new approval requirement for real tasks.

## Learning contract

`estimate_timing` is `before_work`, `after_work_started` or `unknown` (default), immutable for a task. It is the agent's declaration, not independent verification of message/tool ordering. Only declared pre-work estimates, a known model, unchanged scope and complete observed execution time are eligible.

The first record reads bounded comparable history, calculates a candidate and returns the shown range **before the current outcome exists**. At least 8 past usable samples start observation; at least 10 prospective comparisons must improve median error without reducing interval coverage or worsening interval score before a correction applies. Later deterioration returns to observation. A record at completion never retroactively improves its original estimate.

Learning is separately opt-in for conversation, project or machine scope. Store at most 500 records and use up to 50 compatible outcomes. Known waits are excluded from execution duration. Late estimates, unknown estimate origin, missing models/timing, changed scope, cancellations and failures have visible exclusion reasons. Real overruns remain valid observations.

Old samples without pre-work provenance remain stored but do not seed this cohort. This deliberately cold-starts correction after upgrading from 0.4.0. No database schema migration or inferred provenance is needed. Turning learning off stops its reads/writes; clearing a scope prevents delayed completions from recreating cleared samples.

## Acceptance evidence and limits

- Controller tests cover the first briefing, unknown time, clarification wait, no final briefing, immutable estimate origin and remaining-time presentation.
- Chronological integration tests complete historical tasks, then assert that the next initial briefing contains the correction while its outcome is still absent. Late/unknown and old unqualified samples cannot train it. Existing scope, privacy, failure, clear and concurrency tests remain in the suite.
- Two independent forward scenarios cover a real small CLI implementation and an ambiguous follow-up. The first announces before implementation and delivers without a settlement. The second stops at a scope question without guessing the answer or modifying the tool.
- Browser checks cover the budget before simulated execution, calibration before start, clarification, unknown time, waits, overruns, completion, English/Chinese and a 390px view.

These checks do not establish automatic hook delivery in every Codex client, reliable propagation of identity into hook processes, or real-world ETA accuracy. Native trust must be reviewed in the target client; no trust settings are bypassed. Explicit skill invocation is the tested interaction path.
