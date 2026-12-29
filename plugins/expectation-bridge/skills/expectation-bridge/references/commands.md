# Controller

Use Python 3.10+ with the installed plugin's absolute `scripts/expectation.py` path at the plugin root, two levels above this Skill directory. Do not search the user's project for a copy. `<cli>` below stands for `python "<plugin root>/scripts/expectation.py"`. Use the host's CODEX_THREAD_ID. Without it, keep the verbal alignment and say local recording is unavailable. Never supply a guessed ID. Hooks are optional.

## Quick controls

| User intent | One command |
| --- | --- |
| Enable alone | `<cli> --compact activate --host` |
| Check setup or ask “is it working?” | `<cli> --brief status --host` |
| Ask how long remains | `<cli> --brief status` |
| Check a previous activation | `<cli> --compact status` |
| Stop tracking | `<cli> --compact off` |
| Open the panel | `<cli> panel` |

Use `--host` only for setup and explicit diagnostics. An enable **with a clear task** uses the single start call below. For enable plus a scope question, ask now, then register the question with `start --activate` while waiting. Keep its revision for the answer.

For progress use `--brief status` alone. Report the current step and live range if available. For `last_estimate`, give the local time `at`, label `kind` as total or remaining, and say activity is unconfirmed. Never subtract time from it. With no usable range give the next check. Only resume on actual resumed work.

For controls give a short answer in the user's language. Never dump JSON. `enabled` is this chat's recording switch. `learning_scope` describes opted-in learning even if no current sample is eligible. The sample's `learning` mode alone cannot tell you that.

- When `host.prompt_hook` is `review` or `disabled`, say that automatic reminders need review or enabling in `/hooks`. Give the exact prefix `$expectation-bridge:expectation-bridge` to use meanwhile. Never grant trust.
- When it is `ready`, distinguish “ready for the next prompt” from “received a prompt in this chat” using `last_prompt_at`. Other events in `last_hook_at` do not establish prompt delivery. With missing or unknown host support, give the explicit fallback without claiming the plugin is absent. Use the [diagnostic reference](maintenance.md) if skill or plugin discovery failed.
- Example for manual use — “已开启本对话记录，学习关闭。自动提醒待审阅，下次请带上 `$expectation-bridge:expectation-bridge`。” Never claim later prompts will be recorded just because activation succeeded.
- Off keeps the underlying task and saves the record. On re-enable, resume matching work with a fresh estimate. Only close an unfinished task on explicit cancellation or failure.

For the read-only panel use a background process (hidden window on Windows). Open the returned loopback URL. Its fragment is private. A floating view requires browser support. To use the Chinese interface explicitly, insert `?lang=zh` before the fragment.

## Start a task

Send a UTF-8 JSON object on stdin, or use `--input <file>` in an allowed temporary location. Never interpolate arbitrary user text as shell code.

```text
<cli> start --activate --before-work
```

Include `--activate` only on an explicit enable request. Omit it when already enabled. Use `--before-work` only for a budget made before substantive execution. Omission excludes the task from calibration.

```json
{"outcome":"Restore login","scope":"Password sign-in","depth":"Fix and verify valid and invalid input","requirements":["Password login restored","Both inputs tested"],"steps":["Repair","Run focused tests"],"minutes":[8,15],"basis":"One login flow and focused regression tests","category":"bugfix","verification":"focused"}
```

Use the actual plan and a justified range. Steps are optional. For multiple explicit commitments include short `requirements` in their agreed order. Summarize only what the user requested. Keep the time rationale in `basis`. Set `minutes` to null if unknown, and use `basis` to explain what must be checked. Choose category bugfix, feature, documentation, research or other. Verification can be none, focused, broad or unknown. Supply `model` only if the host provides a reliable model identifier. Never infer it or read private configuration.

Turn `briefing` into one concise user-facing progress message before work. The response uses **seconds**. Use the live `briefing.time_range` and `time_kind` for chat. The compact `budget` field is a total, even after a revision. Do not multiply a calibrated estimate again. Save the returned task_id and revision. A closed task can be followed directly by a new start.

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
{"task_id":"id","expected_revision":4,"completed_steps":["1","2"],"evidence":["Valid credentials open the account","Valid and invalid password tests passed"],"timing_complete":true}
```

`done` counts completed steps in order. Reorder or merge steps via `steps` and `done`. Preserve the agreed scope. Only on an explicit change include `user_change` summarizing the decision, updated fields, the revised `requirements` if needed and a fresh `remaining_minutes` or null.

If `briefing.requirements` is present, give one concrete, distinct evidence string per item in that order. A rewritten older plan may surface its earlier steps as a checklist. Never invent evidence or mark a preview as final. Otherwise a single verification summary suffices.

Waiting or paused activity freezes execution time. Resume with running and a new remaining range or null. Unknown intervals disqualify learning. Only set timing_complete when execution and all pauses were observed. List every agreed step ID in order on finish (numbered from "1" for start). No steps means an empty list. For cancellation or failure use `--compact close` with task_id, expected_revision, reason and status cancelled or failed.

The full 0.5 `record` command still accepts the original plan and seconds-based budget, including named step IDs and non-sequential progress. Use `status` for the saved structure. Legacy forecast-only records keep their original time basis.
