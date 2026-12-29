# Release checklist

Run from the plugin source folder. Use temporary profiles and synthetic tasks. Never change an existing user's trust settings to pass a test.

## Automated checks

1. Run `python -m unittest discover -s tests -v` on Linux and Windows. Check the supported Python floor and the latest CI version. Inspect any skips.
2. Run `node --check web/app.js`, `node --check web/demo.js` and `python tools/package.py`. Verify two builds of the same input agree.
3. Run `python tools/public_repo.py --output dist/review/source` with an empty output. Check the changed files against the allowlist. From an exported checkout run `python tools/public_repo.py --check` and rerun the tests.
4. Use Python 3.14 and a compatible CLI for `python tools/check_codex.py`. Expect one skill per default prompt and explicit invocation, zero for ordinary or disabled requests. The isolated smoke test intentionally leaves hooks untrusted.
5. Serve the built demo from a separate terminal using `python -m http.server 8765 --bind 127.0.0.1 --directory dist`. With the Playwright CLI and Chrome installed, run the following from the plugin directory.

```sh
playwright-cli -s=demo open http://127.0.0.1:8765/expectation-bridge-demo.html --browser=chrome
playwright-cli -s=demo run-code --filename=tests/browser.js --raw
playwright-cli -s=demo close
```

Check for “All dashboard scenarios passed”. Verify one-off and tracked drafts, blocked clipboard access, language and scenario persistence, midnight rollover and stale countdown suppression. Stop the loopback server. Compare the hosted Pages HTML with the built copy.

## Native and visual checks

- In a disposable Codex profile, test a meaningful ambiguity and a clear task. Confirm the first response comes before dependent work. Ordinary tasks outside an enabled chat stay unaffected.
- Review the four optional hooks with the native UI. Enable tracking, then send a second request to that chat. Check for a new event timestamp, a single reminder and the expected model when supplied. Test a different chat. Disable tracking and verify a subsequent ordinary message produces no new event.
- Test the chip-only path separately. Some clients expose only a structured mention. Do not require this path in the absence of a compatible prompt event.
- Test the live local panel against a synthetic controller record. Include pause, resume, overrun, completion, off and a lost connection. Inspect English, Chinese, narrow windows and floating mode. Check that closing the draft discards its text. Verify that an eligible completion counts once and a scope change explains its exclusion.
- Replay past results chronologically. Confirm that models and scopes stay separate and a poor correction is withheld. This does not establish field accuracy.

## Publication

Check version, changelog, root links, marketplace path and source archive. Confirm CI for the exact published commit. Publish the plugin ZIP, the installable marketplace ZIP, both checksum sidecars and the browser-only demo. Keep traces and local state out of artifacts.
