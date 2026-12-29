# Expectation Bridge

**Know what Codex plans to deliver and how long it might take before the work begins.**

[中文](README.zh-CN.md) · [Try the demo](https://liulinlin718-netizen.github.io/expectation-bridge/) · [Download](https://github.com/liulinlin718-netizen/expectation-bridge/releases/latest) · [Usage guide](plugins/expectation-bridge/docs/LAUNCH.md) · [Contributing](CONTRIBUTING.md)

[![CI](https://github.com/liulinlin718-netizen/expectation-bridge/actions/workflows/ci.yml/badge.svg?branch=codex/public-release)](https://github.com/liulinlin718-netizen/expectation-bridge/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](https://www.python.org/)
[![MIT](https://img.shields.io/badge/License-MIT-0a755e.svg)](LICENSE)

A “quick fix” can take half an hour when it needs a migration and tests. A “complete feature” might arrive in seconds as a static preview. Expectation Bridge helps you spot that mismatch while you can still change the plan.

The plugin uses Codex's existing planning pass. It asks about a choice that changes the result, or explains the deliverable and a rough time range. When an estimate would be guesswork, it names the next check. No additional planning model, API key or patched Codex runtime is required.

> **You** — Fix the login bug and verify the flow.
>
> **Codex** — I'll restore password sign-in and check both valid and invalid credentials. I'd allow about 8–15 minutes for the fix and one round of regression tests.

The numbers are illustrative. [Try a two-city itinerary](https://liulinlin718-netizen.github.io/expectation-bridge/?scenario=trip) to see how a different answer changes the plan. The interactive demo uses synthetic examples in your browser.

![A pre-work estimate with its basis, scope and verification steps](plugins/expectation-bridge/assets/demo.png)

## Install

Use a plugin-capable Codex CLI and Python 3.10+ available as `python` for local tracking. Run these commands in your terminal.

```sh
codex plugin marketplace add liulinlin718-netizen/expectation-bridge
codex plugin add expectation-bridge@expectation-bridge
```

Open a **new Codex chat** in the same profile. Paste this message into the chat, including the full skill name.

```text
$expectation-bridge:expectation-bridge Plan a two-day trip to Yueyang and Changsha.
```

A useful first response asks whether you mean two days total or two days per city. Answering that question changes the itinerary. A one-time request leaves local tracking off unless you have already enabled it.

## Choose how much to use

| What you want | Example message in Codex |
| --- | --- |
| Enable tracking for this chat and start a task | `$expectation-bridge:expectation-bridge Enable this chat. Fix the login error and verify both input cases.` |
| Check the active task and last observed hook | `$expectation-bridge:expectation-bridge Show status for this chat.` |
| Open the optional panel | `$expectation-bridge:expectation-bridge Open this chat's progress panel.` |
| Learn from this project's completed tasks | `$expectation-bridge:expectation-bridge Enable local learning for this project.` |
| Stop learning | `$expectation-bridge:expectation-bridge Turn off learning.` |
| Stop tracking this chat | `$expectation-bridge:expectation-bridge Turn off alignment in this chat.` |

You can also select the plugin's enable, status or off prompt. **Keep the full skill name.** A plugin badge alone may omit the skill instructions. Explicit invocation works without trusted hooks. To get reminders on later turns, review the [four optional commands](plugins/expectation-bridge/hooks/hooks.json) using `/hooks` in the same Codex profile. Codex may request a fresh review after an upgrade. [Hook behavior and limitations](plugins/expectation-bridge/docs/COMPATIBILITY.md)

Tracking starts off in each chat. The panel is a local, read-only page. It shows elapsed execution time, known waiting, the estimated finish window and actual milestones. A floating view uses browser picture-in-picture or a popup. When the estimate expires, the panel asks for an update. Only a verified delivery closes a task as complete.

## How estimates improve

Learning is optional and off by default. Choose a conversation, a local project or this machine. Only conversations that select the same scope share statistics. Task records remain separate.

1. The agent provides a range with its original plan. A local calculation can adjust that first range before it is announced.
2. After eight comparable results, the plugin starts testing corrections in the background of ordinary record writes. The user still sees the plan's estimate.
3. After at least ten prospective comparisons, a correction can be used if it improves median error without reducing coverage or worsening the interval score. The plugin falls back to the plan when the evidence weakens.

Unknown models, late estimates, scope changes and incomplete timing stay out of calibration. Accuracy depends on workload and record quality. [Learning rules and controls](plugins/expectation-bridge/skills/expectation-bridge/references/calibration.md)

## Privacy and control

Local records in `~/.expectation-bridge/` can include task summaries, scope, steps and verification evidence. The optional SQLite database contains statistics and opaque grouping keys. The plugin sends no analytics and never reads transcript contents. Normal Codex interactions still use your configured provider. Keep the panel URL private. Turning tracking off retains existing records. [Data and safety](SECURITY.md)

## Update and troubleshoot

For an existing Git-backed marketplace, refresh just this source and reinstall the plugin.

```sh
codex plugin marketplace upgrade expectation-bridge
codex plugin add expectation-bridge@expectation-bridge
```

If Codex reports no tools, check the plugin and the **separate skill switch**. Try the full name in a new chat. From an extracted plugin folder, `python scripts/expectation.py doctor --host` checks discovery and hook trust without a model turn. To uninstall, run `codex plugin remove expectation-bridge@expectation-bridge`. [Troubleshooting and local installs](plugins/expectation-bridge/docs/LAUNCH.md)

## Project

[Architecture](plugins/expectation-bridge/docs/ARCHITECTURE.md) · [Behavior contract](plugins/expectation-bridge/docs/STARTUP.md) · [Changes](plugins/expectation-bridge/CHANGELOG.md) · [Report a bug](https://github.com/liulinlin718-netizen/expectation-bridge/issues/new/choose) · [MIT license](LICENSE)
