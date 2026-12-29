# Contributing

Start with a reproducible expectation mismatch. Describe the request, what the user expected and when the mismatch became visible. Use synthetic examples and redact prompts, file paths, private URLs and identifiers.

## Local checks

Use Python 3.10+ and Node for syntax checks. Run commands inside `plugins/expectation-bridge` in a marketplace checkout, or at the root of a standalone plugin source tree.

```sh
python -m unittest discover -s tests -v
node --check web/app.js
node --check web/demo.js
python tools/package.py
```

Run `python tools/check_codex.py` with a supported Codex CLI and Python 3.14 for the optional native smoke test. It creates a disposable profile and a local model fixture. It never needs a model service key. See [release checks](plugins/expectation-bridge/docs/RELEASE_CHECKS.md) for browser validation.

## Keep the repository in sync

The plugin directory is the editable source for plugin code, documentation, tests and the demo. The marketplace checkout also contains reusable root files generated from it. Edit CI and issue forms under the repository's `.github/` directory.

1. Run `python tools/public_repo.py --output dist/review/source` with a new output directory.
2. Review the generated root README files, contributing and security guides, license, marketplace metadata and `docs/index.html`. Copy changed generated files to their matching paths at the repository root.
3. Run `python tools/public_repo.py --check` in the marketplace checkout. This checks for stale generated files. New runtime files must be reviewed for the [distribution allowlist](plugins/expectation-bridge/tools/distribution.py).

## Pull requests

- Explain what changes for the user during planning. Keep explicit calls useful without trusted hooks.
- Add a regression test for the failure and a negative control. For learning changes, replay observations in chronological order. For the panel, check English, Chinese and narrow widths.
- Keep private traces, user records and device-specific paths out of commits. Never enable hooks or learning on a contributor's behalf.
- Keep runtime dependencies in the standard library and browser platform. Avoid extra model calls or any change to Codex's own runtime.

Security-sensitive reports belong in the [private reporting process](SECURITY.md).
