# 0.3.0 release checks

## Local acceptance

Verified locally on 2026-09-17 with Windows, Python 3.14 and Chromium. These are development acceptance results, not a hosted CI run or a user study.

- **61 automated tests passed.** Core state/revisions, concurrent access, hooks, HTTP access controls, packaging, installer failures and clean source exports.
- Official plugin manifest and Skill validators passed.
- Both JavaScript files passed `node --check`.
- A native Codex installation from the exported public marketplace succeeded in a separate temporary configuration. The installed version was 0.3.0, and status → activate → off → status worked from its cached runtime. The end-user path did not call developer helpers.
- Real browser checks covered all four demo scenarios, English/Chinese switching without progress loss, clarification choices, revisions, unknown estimates, preview versus completion, interrupted/off states, receipts in both languages and synchronized floating views.
- The bundled HTML worked through `file://` with zero HTTP requests and zero page errors. The 390px compact view had no horizontal overflow.
- Live-view language checks with synthetic API responses preserved the original record text and hid demo controls. They are UI checks, not evidence of host event delivery.
- Release artifacts are allowlisted. Public source excludes internal validation history, local paths, task state, credentials and unrelated workspace projects; ZIP integrity and matching source contents are final release checks.

## Post-publication verification

Recorded after publication on 2026-09-17 for source commit [`022306bd4744874ad8d63c9a126798da7b71ac8a`](https://github.com/liulinlin718-netizen/expectation-bridge/commit/022306bd4744874ad8d63c9a126798da7b71ac8a). This documentation update is separate from the initial v0.3.0 release snapshot; the published release assets were not rebuilt or replaced.

- All four [GitHub-hosted CI matrix jobs](https://github.com/liulinlin718-netizen/expectation-bridge/actions/runs/35199904676) passed: Ubuntu and Windows, each with Python 3.10 and 3.14. Integration tests requiring unavailable official developer helpers remain explicitly skipped.
- The [Pages build](https://github.com/liulinlin718-netizen/expectation-bridge/actions/runs/35199965044) succeeded. The [live demo](https://liulinlin718-netizen.github.io/expectation-bridge/) returned HTTP 200 and matched the released standalone HTML after CRLF normalization.
- Native installation from the remote GitHub marketplace succeeded in an isolated temporary Codex configuration and installed version 0.3.0.
- The public [v0.3.0 release](https://github.com/liulinlin718-netizen/expectation-bridge/releases/tag/v0.3.0) contains five assets: plugin ZIP, source ZIP, their two checksum files and the standalone HTML demo. Uploaded asset SHA-256 digests were verified against local files.

Still unverified: full automatic Codex lifecycle delivery/fork behavior, browser and native-host integration beyond the local acceptance environment, and measured user-experience benefit.
