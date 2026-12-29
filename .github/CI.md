# Continuous integration

The workflow runs from `plugins/expectation-bridge` with read-only repository permission. Ubuntu and Windows run Python 3.10 and 3.14 against the standard-library tests, JavaScript syntax checks, generated marketplace checks and package builds.

The Ubuntu 3.14 job additionally checks a pinned Codex CLI with a disposable local fixture and runs the browser scenarios against the exact downloadable HTML. Only this job uploads build artifacts. No production credentials or model provider are needed.

These checks validate skill delivery and controller behavior. They do not grant hook trust, prove a model's judgment, or measure real-world forecast accuracy. Use the [release checklist](../plugins/expectation-bridge/docs/RELEASE_CHECKS.md) for manual checks.
