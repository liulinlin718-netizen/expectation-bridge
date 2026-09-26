# Release checks

## 0.5.0 — pre-work alignment and local learning

Windows/Python 3.14.3: 118 standard-library tests passed in 24.533 seconds. Official plugin and skill validators passed. Chromium checks passed six interaction groups with zero page errors, including pre-work display, pre-work calibration, clarification, unknown timing, waiting/overrun/completion and English/Chinese/mobile presentation. Screenshots were inspected.

Independent forward checks used isolated synthetic conversation identities and real local task files. A small directory-statistics CLI was announced at 3–5 minutes before implementation and passed four tests; an ambiguous follow-up stopped at its first scope question without modifying the tool or inventing an answer. These checks establish the explicitly invoked skill path, not automatic host-hook delivery. See [the startup contract](STARTUP.md) for learning eligibility and evidence boundaries.

The release is exported through an explicit file allowlist; developer fixtures, local histories, credentials and validation traces are excluded. Check the hosted CI run for the exact release commit for Windows/Linux and Python 3.10/3.14 results.

## 0.3.1 public preview — 2026-09-18

This release promotes the accepted 0.3.1-dev runtime to version 0.3.1 and updates the public installation and upgrade documentation. Historical candidate checks below retain their original version and publication status; they are not claims about automatic host execution.

The final candidate passed 50 core/hook/persistence tests and 11 dashboard/boundary tests. Independent acceptance checked the 31-file plugin ZIP and 53-file source ZIP against their allowlists and source bytes, installed the marketplace in a fresh Codex profile, and exercised Chinese record creation, corrupted-backup rejection, repaired migration and a subsequent revision. Nine real App Server metadata/controller checks established distinct task/fork IDs and explicit record isolation across restart/resume.

For version 0.3.1, use the [release notes and checksums](https://github.com/liulinlin718-netizen/expectation-bridge/releases/tag/v0.3.1) and the [CI run for its exact commit](https://github.com/liulinlin718-netizen/expectation-bridge/actions/workflows/ci.yml) as the publication evidence. The release process rebuilds the allowlisted archives, checks their contents and installs from the remote marketplace in an isolated profile. Previous release assets remain unchanged.

**Still unverified:** automatic UserPromptSubmit/PostToolUse/Stop/Interrupt delivery, independent identities inside hook processes (including forks), ETA accuracy and measured user benefit. The discovered hooks were enabled but untrusted; normal target-client review and actual event evidence are required. Explicit controller calls, metadata checks and scripted demos do not satisfy that gate.

## Stored-state recovery and event identity — 2026-09-18, unpublished

Four reproduced defects were corrected in the existing modules:

- Reading records and migrating backups now share one structural check. Invalid revision arrays, event arrays and counters are rejected before installation or mutation; originals remain intact and corrected backups can be retried.
- Distinct `update_plan` calls carry their actual `tool_use_id`. Both calls can request synchronization in one record revision; retrying the same call remains deduped after a later record revision.
- Prompt retries are matched by turn identity, independently of task creation or replacement. A known older prompt cannot rewind the current binding.
- Matching Stop/Interrupt events retire the active turn binding. Later manual records remain unconfirmed; a new prompt can establish a new binding, which stale terminal events cannot interrupt.

**50 affected tests passed** across core, hooks and persistence. A strengthened stale terminal-event test also passed separately. Seven fresh before/after recovery and event cases confirmed the fixes, including corrupt backup rejection, repair/retry, distinct-call reminders, old-prompt replay and a stopped turn followed by a new turn. These are explicit local event tests, not automatic host evidence. Local artifacts: `.runtime/candidate-isolation-review.json`, `candidate-isolation-after.json`, `candidate-isolation-tests.txt` and `candidate-terminal-replay-test.txt`.

Event retry recognition uses the existing last-100-event history. Events already evicted or never observed cannot be ordered without additional trustworthy host metadata. The repair adds no service, model call, dependency or second planner.

## Independent task and fork metadata — 2026-09-18, unpublished

A fresh D-drive Codex profile installed the local 0.3.1-dev marketplace and ran the real App Server (`0.155.0-alpha.2.6`). Two `thread/start` calls returned distinct IDs. An initial fork attempt failed with `no rollout found`, correctly identifying that an empty task had no persisted history. The next run submitted one explicitly controlled user item through experimental `thread/inject_items`, then used the real `thread/fork`; the fork received a third ID and identified its parent.

Nine scoped checks passed: plugin discovery, independent IDs, another task remaining off, a distinct fork ID, no inherited activation/plan in the fork, parent unaffected by fork on/off, identity preserved after process restart/resume, parent plan retained, and other task/fork switches retained. The controller was called explicitly with the host-returned IDs. No model turn, automatic hook or manually injected callback ran; no credentials were copied, trust bypass used, or global configuration changed. This proves host metadata and explicit stored-record isolation, **not** hook-process identity or automatic lifecycle delivery.

Evidence remains local under `.runtime/host-lifecycle`: `probe.mjs`, the failed run `run-1789704685903/result.json`, and successful run `run-1789704885743/result.json`. All four discovered hooks remained enabled but untrusted. The generated installed protocol schema exposed `hooks/list` but no hook-trust write method. The remaining gate is normal target-client hook review, followed by actual prompt/tool/stop/interrupt and fork events with independent identity, as detailed in [compatibility checks](COMPATIBILITY.md#target-client-automatic-event-acceptance).

## Hook discovery and onboarding — 2026-09-18, unpublished

The real installed 0.3.1-dev plugin in the existing isolated D-drive profile B was queried with Codex 0.155.0-alpha.2.6. `initialize` and `hooks/list` returned all four plugin command hooks, correct cached source paths, `enabled: true`, `trustStatus: untrusted`, and no parsing warnings/errors. The process exited 0. No thread, model turn or hook was executed; no trust, login or global configuration was changed. Evidence: `.runtime/hook-discovery/result.json` and its `probe.mjs`.

This identifies a concrete onboarding gap: install success did not authorize automatic execution. Both READMEs and installer instructions now point to `/hooks` in the same CLI profile. The controller's `doctor` explicitly reports automatic hooks as `not_checked`, with the review step and task-identity limitation. It does not infer runtime hook identity from its own environment or claim that discovery proves delivery. Official contract checked on 2026-09-18: [hook review and trust](https://learn.chatgpt.com/docs/hooks#review-and-trust-hooks). The compatibility document also now distinguishes the candidate's persistent default from public 0.3.0's temporary default.

The 14 affected hook/controller tests passed after verifying Python's actual temporary directory was on D; direct `doctor` output was inspected. Evidence: `.runtime/hook-discovery/{d-drive-check.json,doctor.json,hooks-regression.txt}`. An earlier run exposed a shared development-launcher defect: a failed shared write probe did not halt the caller and its diagnostic still resolved temporary storage to C. That run is not D-isolation evidence. The launcher now uses unique disposable probes and throws on setup failure; PowerShell 7.6.5 and Windows PowerShell 5.1 integration checks cover a locked legacy probe, child Python temporary paths, dry-run behavior, probe cleanup and preventing commands after failed setup.

Automatic prompt/tool/stop/interrupt delivery, trustworthy independent task identity and fork behavior remain unverified. Opening or resuming a task alone cannot validate this plugin's registered turn events. No hook-trust bypass or manual callback was used as automatic-event evidence.

## Persistent-record lifecycle follow-up — 2026-09-18, unpublished

Review confirmed a real retention defect: the previous default used the operating-system temporary directory. Earlier acceptance explicitly selected a test data directory and therefore did not establish safe retention with the default. Temp cleanup could remove activation, expectations, revisions and completion evidence.

The local 0.3.1-dev candidate now defaults to `~/.expectation-bridge`, independent of plugin caches and Codex profiles. An absolute `EXPECTATION_BRIDGE_DATA` or explicit `--data-dir` remains supported. `migrate --from ...` previews; `--apply` copies valid records without deleting sources or replacing conflicting destinations. Restored live-turn bindings are cleared. Existing records, history and submitted evidence remain user data, not independent evidence of completed work.

### Actual verification

- **10 focused persistence tests passed**, including real controller subprocesses with a redirected fixture home, cleanup of their disposable temp directory, a different Codex profile, missing source, duplicate keys/bad schemas/identity mismatch, preserved disabled state and archived completion evidence, refused symlink source, conflicts, partial copying, failed-destination retry, and non-fatal discovery when the old temp directory is unavailable.
- **14 affected hook/controller regression tests passed.** Official plugin and Skill validators passed. The earlier 64-test release suite was not rerun in full for this focused follow-up.
- A real native installation in isolated **profile A** ran the cached controller. It migrated records produced by the previous installed controller, verified unchanged source-record hashes, retried idempotently, and recorded a controlled completion receipt.
- Removing only the fixture's disposable temp directory made the old temporary-default record disappear while the new explicitly selected D-drive record remained readable.
- The official cachebuster helper created a new cache version; native reinstall in profile A and a fresh native installation in **profile B** recovered the exact same task and completion evidence. No global user configuration was changed.
- The installed `panel` controller served the recovered record through its real authenticated localhost HTTP endpoint. A separate installed-controller restore from the retained data directory to another explicit D directory preserved completion evidence.

Native installation/migration used an **explicit `EXPECTATION_BRIDGE_DATA` on D**, with test HOME/USERPROFILE, CODEX_HOME, temp/cache/app-data and outputs inside this project. Returned installation and data paths were checked. Default selection was exercised with a deliberately redirected fixture home; this is **not evidence of writing the default into the real user's home**, and no C-drive user-record test was performed. The plugin README gives a Windows PowerShell entry point for selecting a D-drive persistent directory before launching Codex.

Local evidence: `.runtime/persistence-lifecycle/tests.txt`, `hooks-regression.txt`, and `run-1789661217924415400/{lifecycle.json,backup-restore.json,command-log.json}`. The fixture task, identity and completion evidence were supplied by the test driver. No model calls were made. Automatic host hooks, trust/identity propagation, actual fork behavior and measured user benefit remain unverified. The public v0.3.0 release and uploaded assets were not changed.

An initial test command was rejected by automatic approval review for a possible C-drive temporary directory. The test's first temporary root and all parent temp variables were then made explicitly D-only and verified before the accepted run. A first assertion incorrectly expected an unchanged migration destination after injecting a new event; the test was corrected to require a conflict, preserving that event history.

## 0.3.1-dev local candidate — unpublished

Verified on 2026-09-17 on Windows with Python 3.12, Chrome and Codex CLI `0.155.0-alpha.2.6`. The public v0.3.0 release, repository and existing user configuration were not updated.

- **64 automated tests passed.** New regression coverage rejects missing revisions on existing tasks and confirms that re-enabling clears stale turn bindings without losing the plan. Existing concurrency, HTTP, hooks and distribution checks continue to pass.
- Official plugin and Skill validators passed; the modified renderer passed `node --check`.
- Native `plugin marketplace add`, `plugin add` and `plugin list` succeeded against a fresh local marketplace in an independent configuration. The installed cache reports version `0.3.1-dev`.
- A real browser read records written by the installed CLI through the actual disk store and localhost server. The check used 19 CLI invocations with no API response mocks or demo controls: initial record, scope change, stale-write rejection, interruption, recovery, off/on, completion and server restart.
- The live panel labels a saved plan without a live turn signal as **Plan recorded / 计划已登记**, rather than asserting that execution is active. An old interrupt cannot resume or interrupt the newly re-enabled session.
- The Chinese 390px view had no horizontal overflow. The desktop record, compact view and completed receipt were inspected visually; the browser reported zero page errors.
- Killing the test server produced a disconnected notice. Restarting it with a fresh token and reopening the URL recovered the same saved completion receipt.

The task inputs were controlled integration fixtures. Hook callbacks were explicitly injected by the test driver; **this does not validate automatic host event delivery, real fork behavior or identity propagation**. Completion evidence is submitted by the calling agent, not independently verified by the plugin. These checks do not establish forecast accuracy or measured user benefit.

Development evidence is kept outside distribution allowlists under `.runtime/candidate-031`: `native-install.json`, `evidence/live-acceptance.json`, three reviewed screenshots and the browser acceptance driver. Automated test output is `.runtime/candidate-tests.txt`. These are local records and are not included in the public package.

## 0.3.0 release checks

### Local acceptance

Verified locally on 2026-09-17 with Windows, Python 3.14 and Chromium. These are development acceptance results, not a hosted CI run or a user study.

- **61 automated tests passed.** Core state/revisions, concurrent access, hooks, HTTP access controls, packaging, installer failures and clean source exports.
- Official plugin manifest and Skill validators passed.
- Both JavaScript files passed `node --check`.
- A native Codex installation from the exported public marketplace succeeded in a separate temporary configuration. The installed version was 0.3.0, and status → activate → off → status worked from its cached runtime. The end-user path did not call developer helpers.
- Real browser checks covered all four demo scenarios, English/Chinese switching without progress loss, clarification choices, revisions, unknown estimates, preview versus completion, interrupted/off states, receipts in both languages and synchronized floating views.
- The bundled HTML worked through `file://` with zero HTTP requests and zero page errors. The 390px compact view had no horizontal overflow.
- Live-view language checks with synthetic API responses preserved the original record text and hid demo controls. They are UI checks, not evidence of host event delivery.
- Release artifacts are allowlisted. Public source excludes internal validation history, local paths, task state, credentials and unrelated workspace projects; ZIP integrity and matching source contents are final release checks.

### Post-publication verification

Recorded after publication on 2026-09-17 for source commit [`022306bd4744874ad8d63c9a126798da7b71ac8a`](https://github.com/liulinlin718-netizen/expectation-bridge/commit/022306bd4744874ad8d63c9a126798da7b71ac8a). This documentation update is separate from the initial v0.3.0 release snapshot; the published release assets were not rebuilt or replaced.

- All four [GitHub-hosted CI matrix jobs](https://github.com/liulinlin718-netizen/expectation-bridge/actions/runs/35199904676) passed: Ubuntu and Windows, each with Python 3.10 and 3.14. Integration tests requiring unavailable official developer helpers remain explicitly skipped.
- The [Pages build](https://github.com/liulinlin718-netizen/expectation-bridge/actions/runs/35199965044) succeeded. The [live demo](https://liulinlin718-netizen.github.io/expectation-bridge/) returned HTTP 200 and matched the released standalone HTML after CRLF normalization.
- Native installation from the remote GitHub marketplace succeeded in an isolated temporary Codex configuration and installed version 0.3.0.
- The public [v0.3.0 release](https://github.com/liulinlin718-netizen/expectation-bridge/releases/tag/v0.3.0) contains five assets: plugin ZIP, source ZIP, their two checksum files and the standalone HTML demo. Uploaded asset SHA-256 digests were verified against local files.

Still unverified: full automatic Codex lifecycle delivery/fork behavior, browser and native-host integration beyond the local acceptance environment, and measured user-experience benefit.
