# Compatibility and verification

Version 0.5.0 makes pre-work clarification and budget announcement the primary interaction and adds estimate-origin eligibility to local learning. The 118-test local suite, browser checks and independent explicitly invoked skill scenarios passed. See [startup behavior and evidence](STARTUP.md). This does not establish automatic hook delivery or real-world ETA accuracy. Earlier evidence below retains its version-specific scope.

Version 0.4.0 adds plugin-local budget clocks, visualization and opt-in statistical learning. Distinguish local tests from native host events and user-experience evidence. The local Windows/Python 3.14.3 suite passed 108 tests. Browser checks cover English/Chinese, a 390px layout, known waits, interruption, reconnect, completion, receipt export and the floating view, including a real local controller with explicitly synthetic history. The 0.4.0 package also passed native installation and explicit activate/record/learning/finish/off checks in an isolated Codex profile; this does not establish automatic hook delivery. See [release checks](RELEASE_CHECKS.md) and [hosted CI runs](https://github.com/liulinlin718-netizen/expectation-bridge/actions/workflows/ci.yml) for version-specific evidence; earlier host evidence below refers to 0.3.1 unless stated otherwise.

| Area | Current evidence |
|---|---|
| Python runtime | Standard library only; requires 3.10+. Candidate checks ran locally on Windows/Python 3.12 and 3.14.3. Release CI covers Windows/Ubuntu and Python 3.10/3.14; consult the run for the release commit. |
| Core, hooks, HTTP and distribution | Automated regression suite. See command output and CI logs for the actual passing/skipped count of a run. |
| Codex plugin installation | Personal marketplace installation and CLI discovery verified locally. Native installation of the exported public marketplace and manual on/off also passed in a separate temporary configuration. |
| Explicit skill use | Invoked in a real conversation; activation, clarification and plan registration exercised. |
| Automatic host hooks | Commands and routing tested directly. Real isolated `hooks/list` discovered all four enabled plugin hooks with no parse errors, but each was `untrusted`. Review via `/hooks` in the same CLI profile. Automatic event delivery and hook-process identity, including after fork, still need target-client validation. |
| Task and fork identity | In an isolated real App Server, two new tasks and a fork received distinct IDs. Explicit controller writes for those IDs stayed isolated across restart/resume. History was seeded with one controlled user item through `thread/inject_items`; no model turn or hook ran. This does not prove identity propagation into automatic hooks. |
| Browser | Chromium is the development browser. The candidate passed live installed-runtime checks for scope changes, off/on, recovery, completion and server reconnect; English/Chinese and a 390px layout were checked. |
| Linux and Python 3.10 | Included in the hosted CI matrix; a successful run must be checked for the specific release commit. Local 0.4.0 Windows checks do not establish Linux results or native hook delivery. |
| Other agent harnesses | Not supported by this release; do not assume hook compatibility. |
| Time prediction or UX benefit | Not validated by a user study. Forecasts are advisory and may remain unknown. |

## Run checks

From the plugin directory:

```sh
python -m unittest discover -s tests -v
node --check web/app.js
node --check web/demo.js
python tools/package.py
```

Official `plugin-creator` helper integration tests explicitly skip if those development helpers are absent. Core/runtime tests do not need them. The native public marketplace install does not need them either.

## Target-client automatic-event acceptance

Use a separate test profile and a durable test data directory. Keep its model configuration unchanged; authenticate that profile through the normal client flow when required. Review the installed hook commands through `/hooks`; do not bypass trust or copy another profile's credentials.

1. Record the client version, profile, data directory and reviewed hook source. `enabled` and `trusted` are separate conditions.
2. Open task A, explicitly enable the plugin, then send a new scoped request. Match the host's actual hook-start/completion evidence to A's record and turn ID; an agent calling `record` alone does not establish automatic delivery.
3. Revise the existing plan twice. Distinct `update_plan` tool calls should both be observed; a retry of the same call should not duplicate guidance.
4. Let a turn stop without finishing the agreed work, then update its plan. The saved task must not be marked completed or revive that stopped turn. Separately interrupt an active turn, then resume through a new prompt.
5. Check independent task B and a fork of A. Recording starts off for their distinct IDs; their changes must leave A unchanged. Verify identities received by actual hook processes, not only IDs returned by `thread/fork`.
6. Disable A, send another request, and restart the client. Records must remain; disabled hooks must not mutate them.

Store only the minimal event names, IDs and outcomes needed for this check. Mark each missing event or missing independent identity as unverified; do not substitute `session_id`, transcript parsing, injected callbacks or elapsed time. An empty newly created task may have no persisted rollout and cannot yet be forked.

## Known limits

- Hook retry recognition covers the most recent 100 recorded events. An unseen or evicted prompt has no trustworthy ordering information; the plugin does not infer ordering from UUIDs or `session_id`.
- Existing-task writes and completion now require the current `expected_revision`. After a conflict, reread and reconcile current scope before retrying; do not blindly resubmit an old plan with a new revision.
- A saved plan is not proof that a host turn is running. Re-enabling clears the old binding, and the panel marks activity unconfirmed until a matching turn signal arrives.
- Completion evidence is an agent-submitted record. The plugin checks its presence and the task revision; it does not execute or independently verify those claims.
- Hooks are dispatched globally even when recording is off, so inactive tasks can incur Python startup overhead.
- An off switch stops later records and guidance; it cannot erase prior conversation text.
- A browser floating window is not a native Codex UI extension or a guaranteed system-wide always-on-top view.
- Version 0.3.1 defaults to persistent `~/.expectation-bridge`; v0.3.0 used temporary storage. Select an absolute `EXPECTATION_BRIDGE_DATA` for another drive and keep CLI/hooks aligned; migrate old records before temporary cleanup.
- Source export and personal developer installation use locally supplied official helpers; those helpers are not redistributed.
- New learning is opt-in. Unknown model identity, unconfirmed or missing timing, changed scope and unsuccessful outcomes are excluded from correction; exclusion counts and reasons are visible. Native model metadata is consumed only when actually supplied by a verified hook identity.
- Observation-mode comparisons and synthetic replay verify the algorithm, not real-world prediction accuracy. Real users must accumulate comparable observed tasks before calibration can apply.
- Schema 1 can be read and is backed up on its first in-place upgrade. Downgrading to 0.3.1 requires restoring suitable old records; it cannot interpret schema 2 or reconstruct historical pauses.
