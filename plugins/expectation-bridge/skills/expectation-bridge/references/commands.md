# Normal commands

Python 3.10+, standard library only. `<root>` is the absolute plugin directory, two levels above this skill. Commands use the actual independent CODEX_THREAD_ID automatically.

```text
python "<root>/scripts/expectation.py" activate
python "<root>/scripts/expectation.py" off
python "<root>/scripts/expectation.py" --compact status
python "<root>/scripts/expectation.py" --brief record --input <initial-plan-json>
python "<root>/scripts/expectation.py" --compact record --input <update-json>
python "<root>/scripts/expectation.py" --compact finish --input <json-file>
python "<root>/scripts/expectation.py" panel
```

Compact replies contain revision, status, budget seconds and learning state without history. Omit --compact for requested details or conflict reconciliation. --input - accepts stdin; otherwise write UTF-8 JSON in an allowed temporary directory. Never interpolate user text into shell code.

## Initial plan and budget

Use the existing plan before substantive work. `--brief` combines the record with a small presentation payload; no second estimator call. Tell the user its delivery, returned time range and basis in normal commentary before proceeding. For `action: ask`, use the normal question tool; recording a question does not ask it. These numbers are examples, not a default budget.

```json
{
  "task_id": "login-fix", "title": "修复登录故障",
  "estimate_timing": "before_work",
  "expectation": {
    "outcome": "恢复登录", "scope": "当前登录故障", "depth": "修复并验证",
    "evidence": ["用户明确要求修复登录并验证流程"], "unresolved": []
  },
  "clarification": null,
  "plan": [
    {"id": "fix", "label": "修复", "status": "in_progress"},
    {"id": "verify", "label": "验证", "status": "pending"}
  ],
  "budget": {"min_seconds": 480, "max_seconds": 900, "basis": "原计划包括局部修复及相关验证"},
  "budget_context": {"category": "bugfix", "model": "unknown", "verification": "focused"},
  "reason": "首次计划预算"
}
```

Budget starts at the first record and covers subsequent delivery; known pauses are excluded. Earlier planning is not measured. Category: bugfix, feature, documentation, research or other. Verification: none, focused, broad or unknown. Use a runtime-provided model identifier only, otherwise unknown. Verified hook metadata may fill this automatically. Do not inspect private settings or make model calls to get it.

Unknown estimate: budget null. Unclear deliverable: leave unknown expectation fields empty, list the material choice in unresolved, set clarification to `{"question":"One deliverable question","options":["Concrete outcome A","Concrete outcome B"]}` and budget null. These two options describe delivery choices, not technical facts.

`estimate_timing` describes when the first estimate was made: `before_work`, `after_work_started`, or `unknown` (default). It is an agent declaration, not independent proof of execution order. It is immutable for a task. Only `before_work` is eligible for calibration. If you began substantial work first, say so and use `after_work_started`; do not manufacture a start budget at completion. An unknown range must be explained to the user immediately, with the next useful investigation step.

## Updates, waits and remaining time

Retain task_id, submit the current plan/expectation and include expected_revision from the last result. Re-send the original uncalibrated budget for an ordinary milestone. Identical content is a no-op. Keep original context metadata; do not change initial model/category mid-task. If metadata was omitted, keep omitting it.

Record waiting with activity waiting and a reason explaining the needed user action; manual pause uses activity paused. Resume with activity running and a new remaining range (or null), keeping the original budget. Remaining is anchored to this update, never interpreted as an initial total. Merge these fields into the current full record:

```json
{"remaining":{"min_seconds":120,"max_seconds":300,"basis":"只剩相关验证与交付"},"activity":"running"}
```

Refresh only on meaningful changes. Keep approved scope changes explicit; the initial sample then becomes unsuitable for same-scope calibration. An initial unknown budget stays unknown in accuracy statistics even if a later estimate becomes possible.

## Completion and cancellation

One finish call can mark the existing stages complete and submit evidence:

```json
{
  "task_id":"login-fix", "expected_revision":1,
  "plan":[{"id":"fix","label":"修复","status":"completed"},{"id":"verify","label":"验证","status":"completed"}],
  "evidence":["相关回归测试通过"], "timing_complete":true
}
```

Use timing_complete true only when the interval was observed and pauses recorded; omit otherwise. It cannot override known gaps. Finish cannot remove stages or change labels. Scope changes go through record first. Follow-ups after completion use a new task_id.

For genuine cancellation/failure: `--compact close --input <json-file>` with task_id, expected_revision, status (cancelled or failed) and reason. An ordinary turn ending is neither.

## Panel

Run panel with the host's background/terminal facility and open the returned localhost URL. Windows Start-Process uses -WindowStyle Hidden. The panel is read-only, bound to this conversation and does not enable recording. Its URL fragment token is a local access credential; do not share it. Floating mode is user-triggered and falls back to a browser window.

--data-dir is an optional absolute prefix override shared by CLI, hooks and panel. --thread is for synthetic tests only. Persistence and upgrade details: [maintenance.md](maintenance.md).
