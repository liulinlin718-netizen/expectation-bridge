# Compatibility and verification

This is a public release candidate. Distinguish local tests from successful native host events and from user-experience evidence. See the [0.3.0 local release checks](RELEASE_CHECKS.md).

| Area | Current evidence |
|---|---|
| Python runtime | Standard library only; requires 3.10+. Development verification runs on Windows with Python 3.14. |
| Core, hooks, HTTP and distribution | Automated regression suite. See command output and CI logs for the actual passing/skipped count of a run. |
| Codex plugin installation | Personal marketplace installation and CLI discovery verified locally. Native installation of the exported public marketplace and manual on/off also passed in a separate temporary configuration. |
| Explicit skill use | Invoked in a real conversation; activation, clarification and plan registration exercised. |
| Automatic host hooks | Commands and routing tested directly. Full host-event delivery, trust, environment identity and real fork behavior still need target-client validation. |
| Browser | Chromium is the development browser. English/Chinese, offline demo, live reads, floating views and receipts are release checks. |
| Linux and Python 3.10 | CI configurations are supplied. Configuration alone does not prove a hosted run has passed. |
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

For a host smoke test: install, start a new conversation, enable, request a scoped task, inspect its record, revise the request, disable, then check another independent conversation. Record the actual client version and whether automatic hook context appeared. Do not equate a manually executed hook script with an automatically delivered host event.

## Known limits

- Hooks are dispatched globally even when recording is off, so inactive tasks can incur Python startup overhead.
- An off switch stops later records and guidance; it cannot erase prior conversation text.
- A browser floating window is not a native Codex UI extension or a guaranteed system-wide always-on-top view.
- Default data is temporary. Configure a persistent data directory if required and keep CLI/hooks aligned.
- Source export and personal developer installation use locally supplied official helpers; those helpers are not redistributed.
