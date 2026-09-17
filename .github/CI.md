# Continuous integration

The workflow runs from `plugins/expectation-bridge/` in the exported public repository. It checks Ubuntu and Windows with Python 3.10 and 3.14, runs the standard-library test suite, checks dashboard JavaScript syntax with Node.js 24, and builds the plugin ZIP, SHA-256 checksum, and offline HTML demo.

Only the Ubuntu / Python 3.14 job uploads build artifacts. A successful build does not create a GitHub release or publish the plugin.

## Coverage limits

Installer integration tests that require the official `plugin-creator` helpers skip automatically when those helpers are unavailable, including on normal GitHub-hosted runners. The helpers are not bundled or downloaded by CI; review the verbose test output for skips. Core, hook, dashboard, packaging, and helper-independent installer tests still run.

CI does not run the Codex desktop app, install the plugin into a real user profile, verify native lifecycle-hook delivery, or render the dashboard in a browser. JavaScript syntax checks do not establish browser behavior. Those checks need a separate local validation with Codex and a browser.
