# Controller

Use Python 3.10+ with the installed plugin's absolute `scripts/expectation.py` path at the plugin root, two levels above this Skill directory. Do not search the user's project for a copy. `<cli>` below stands for `python "<plugin root>/scripts/expectation.py"`. Use the host's CODEX_THREAD_ID. Without it, keep the verbal alignment and say local recording is unavailable. Never supply a guessed ID. Hooks are optional.

## Quick controls

```text
<cli> --compact activate
<cli> --compact status
<cli> --compact off
<cli> panel
```

Check status for the current chat only. `last_hook_at` reports a past event, not a guarantee about the next turn. `--brief status` returns a current remaining range when available. Off stops tracking without cancelling the original task. When re-enabled, resume matching work with a fresh estimate. Only close an unfinished task on explicit cancellation or failure. For the read-only panel use the host's background facility (hidden window on Windows). Open the returned loopback URL for the user. Its fragment is a private credential. A floating view requires browser support.

## Start a task

Send a UTF-8 JSON object on stdin, or use `--input <file>` in an allowed temporary location. Never interpolate arbitrary user text as shell code.

```text
<cli> start --activate --before-work
```

Include `--activate` only on an explicit enable request. Omit it when already enabled. Use `--before-work` only for a budget made before substantive execution. Omission excludes the task from calibration.

```json
{"outcome":"Restore login","scope":"Password sign-in","depth":"Fix and verify valid and invalid input","steps":["Repair","Run focused tests"],"minutes":[8,15],"basis":"One login flow and focused regression tests","category":"bugfix","verification":"focused"}
```

Use the actual plan and a justified range. This example is not a default. Steps are optional. Set `minutes` to null if unknown, and use `basis` to explain what must be checked. Choose category bugfix, feature, documentation, research or other. Verification can be none, focused, broad or unknown. Supply `model` only if the host provides a reliable model identifier. Never infer it or read private configuration.

Turn `briefing` into one concise user-facing progress message before work. The response uses **seconds**. Do not multiply a calibrated estimate again. Save the returned task_id and revision. A closed task can be followed directly by a new start.

Ask scope questions directly. To show one in the panel when requested, use `start` with just `{"question":"Which version?","options":["Working preview","Tested implementation"]}`. Omit options for an open question, or supply two or more distinct choices. After the reply, include the returned revision as `expected_revision` in the resolved start. Waiting for clarification is excluded.

## Changes and delivery

Use the exact returned task_id and revision. On conflict, read full `status` and reconcile. Do not replace existing work blindly. For a matching active task, continue with `update`. The examples below show separate calls.

```text
<cli> update
{"task_id":"id","expected_revision":1,"done":1,"reason":"Repair ready for tests"}
<cli> update
{"task_id":"id","expected_revision":2,"activity":"waiting","reason":"Need an account choice"}
<cli> --brief update
{"task_id":"id","expected_revision":3,"activity":"running","remaining_minutes":[2,4],"reason":"Only regression checks remain"}
<cli> --compact finish
{"task_id":"id","expected_revision":4,"completed_steps":["1","2"],"evidence":["Both sign-in paths passed"],"timing_complete":true}
```

`done` counts completed steps in order. To revise the original plan include `steps` and `done`, and explicitly update changed scope, outcome or depth. Waiting or paused activity freezes execution time. Resume with running and a new remaining range or null. Unknown intervals disqualify learning. Only set timing_complete when execution and all pauses were observed. List every agreed step ID in order on finish (numbered from "1" for start). No steps means an empty list. For cancellation or failure use `--compact close` with task_id, expected_revision, reason and status cancelled or failed.

The full 0.5 `record` command still accepts the original plan and seconds-based budget, including named step IDs and non-sequential progress. Use `status` for the saved structure. Legacy forecast-only records keep their original time basis.
