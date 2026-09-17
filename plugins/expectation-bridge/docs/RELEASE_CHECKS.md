# 0.3.0 release checks

Verified locally on 2026-09-17 with Windows, Python 3.14 and Chromium. These are development acceptance results, not a hosted CI run or a user study.

- **61 automated tests passed.** Core state/revisions, concurrent access, hooks, HTTP access controls, packaging, installer failures and clean source exports.
- Official plugin manifest and Skill validators passed.
- Both JavaScript files passed `node --check`.
- A native Codex installation from the exported public marketplace succeeded in a separate temporary configuration. The installed version was 0.3.0, and status → activate → off → status worked from its cached runtime. The end-user path did not call developer helpers.
- Real browser checks covered all four demo scenarios, English/Chinese switching without progress loss, clarification choices, revisions, unknown estimates, preview versus completion, interrupted/off states, receipts in both languages and synchronized floating views.
- The bundled HTML worked through `file://` with zero HTTP requests and zero page errors. The 390px compact view had no horizontal overflow.
- Live-view language checks with synthetic API responses preserved the original record text and hid demo controls. They are UI checks, not evidence of host event delivery.
- Release artifacts are allowlisted. Public source excludes internal validation history, local paths, task state, credentials and unrelated workspace projects; ZIP integrity and matching source contents are final release checks.

Still unverified: GitHub-hosted CI execution, full automatic Codex lifecycle delivery/fork behavior, other browsers/platforms and measured user-experience benefit. The repository has not been published merely because these checks pass.
