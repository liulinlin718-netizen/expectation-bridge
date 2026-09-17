# Contributing

Start with a concrete expectation mismatch: what the user asked for, what they expected, and what the agent delivered. Redact private task contents and access tokens.

Useful contributions include clearer low-friction questions, reproducible host compatibility checks, accessibility improvements, and evidence that a visible revision helped someone make a decision. Keep the plugin small: reuse the host's understanding and plan.

## Development

In the public marketplace repository, enter `plugins/expectation-bridge/`. If you already have the flat plugin source, use that directory directly. Python 3.10+ is required; runtime dependencies are standard library only.

```sh
python -m unittest discover -s tests -v
node --check web/app.js
node --check web/demo.js
python tools/package.py
```

Official-helper installer/export tests skip when the official `plugin-creator` skill is unavailable. A passing reduced run does not validate native installation or host hook events. See [compatibility](plugins/expectation-bridge/docs/COMPATIBILITY.md).

Use `web/index.html` for offline interaction checks or `python scripts/dashboard.py --demo --port 0`. Exercise both languages, unclear scope, unknown time, a revision, interruption, off/on, completion and receipt export.

## Pull requests

Describe the user-visible problem, the change and relevant verification. Add tests for behavior that could silently corrupt scope, status or records; avoid tests that merely restate static text. Preserve offline use, clear unknown estimates and manual activation. Do not publish personal traces or broad workspace exports.

Contributions are provided under the repository's [MIT license](plugins/expectation-bridge/LICENSE).
