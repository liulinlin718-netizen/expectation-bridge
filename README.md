# Expectation Bridge

**Agree on what done means before your coding agent starts.**

[中文](plugins/expectation-bridge/README.zh-CN.md) · [Try the demo](https://liulinlin718-netizen.github.io/expectation-bridge/) · [Download](https://github.com/liulinlin718-netizen/expectation-bridge/releases/tag/v0.3.1) · [How it works](plugins/expectation-bridge/docs/ARCHITECTURE.md) · [Compatibility](plugins/expectation-bridge/docs/COMPATIBILITY.md)

An opt-in Codex plugin that makes the intended deliverable, actual milestones and revised time estimates visible in your existing conversation.

You ask for “a quick fix.” Your agent starts a redesign. Or you ask for a complete feature and get a promising preview. Expectation Bridge makes that mismatch something you can discuss before it becomes a disappointing handoff.

![The English demo dashboard with scope, milestones and time estimates](plugins/expectation-bridge/assets/demo.png)

## What it does

- **Clarifies the deliverable:** reuses your agent’s understanding to identify scope and depth; asks one focused question when a meaningful choice remains.
- **Extends the existing plan:** no separate planner, classifier, API key or model call.
- **Shows honest progress:** actual milestones, a justified time range when available, and a reason when the estimate changes.
- **Closes with evidence:** a preview, a stopped turn or an expired estimate is not automatically “done.”
- **Stays optional:** enable, disable or check status manually. The dashboard is local and read-only.

This is an early release for testing expectation alignment. It does not guarantee faster work, accurate ETAs or prevention of scope changes.

## Try it in a minute

Open the [live demo](https://liulinlin718-netizen.github.io/expectation-bridge/), or download [expectation-bridge-demo.html](https://github.com/liulinlin718-netizen/expectation-bridge/releases/download/v0.3.1/expectation-bridge-demo.html) and open it in your browser. The downloaded file needs no installation or network connection. The [demo source](plugins/expectation-bridge/web/index.html) also works after downloading the repository; GitHub’s file viewer does not run HTML.

Try an unclear request → choose a deliverable → advance a milestone → revise the estimate → finish with evidence. Switch between English and Chinese, open a floating view, or export the receipt.

**Demo data is scripted.** The browser does not run an agent or execute your task.

## Install in Codex

Requires a Codex build with plugins and Python 3.10+ available as `python` to the agent and hooks.

Run in your terminal:

```sh
codex plugin marketplace add liulinlin718-netizen/expectation-bridge
codex plugin add expectation-bridge@expectation-bridge
```

For a local checkout or extracted **source ZIP**, use `codex plugin marketplace add .` from its root instead. This public marketplace includes `plugins/expectation-bridge/`. The smaller plugin ZIP is the payload, not the complete marketplace. Native installation needs no `plugin-creator` helper on the user’s machine.

Upgrading from the earlier personal-marketplace prototype? Remove `expectation-bridge@personal` in Codex before installing this separate marketplace entry to avoid loading two copies. Saved task records are separate from the plugin installation.

In the same Codex CLI profile where you installed the plugin, open `/hooks`, review the four Expectation Bridge command hooks, and trust the definitions you accept. New or changed definitions need review again. Installation and `enabled: true` alone do not authorize automatic hooks; Codex skips untrusted definitions. See [OpenAI's hook review instructions](https://learn.chatgpt.com/docs/hooks#review-and-trust-hooks). A desktop using a different profile needs its own supported review flow.

Start a new Codex conversation, then use:

```text
$expectation-bridge Enable expectation alignment for this conversation.
$expectation-bridge Show status.
$expectation-bridge Turn off expectation alignment.
```

Recording starts off. The plugin is installed globally; the recording switch applies to the current conversation. Turning it off stops subsequent records and guidance, not your task. Registered hooks still have a small process-startup cost in inactive conversations.

If explicit commands work but automatic updates do not, check `/hooks` first. The controller's `doctor` checks its current environment and data path; it does not inspect host hook trust or prove that hook processes receive the same task identity. Never use a shared `session_id` as a replacement task ID. Until automatic delivery is verified in your client, use explicit Skill calls to record changes and completion.

To see a live panel, ask: **“Show the Expectation Bridge dashboard for this conversation.”** Floating views use browser picture-in-picture where supported, otherwise a separate window.

Version 0.3.1 adds one controller command, `python <plugin-root>/scripts/expectation.py panel`, which reuses the conversation identity and data location. Opening the panel never enables recording. Existing-task updates require the latest revision; re-enabling recording preserves work without claiming an old turn resumed.

## What an agreement looks like

| Field | Example |
|---|---|
| Outcome | Restore password login |
| Scope | The reported login failure |
| Depth | A fix and relevant regression checks |
| Time | Unknown until the cause and checks are understood |
| Change | The issue also affects session renewal; explain the added work |
| Done | Tests passed and the agreed flow was verified |

Time estimates start at the first recorded plan and include later waiting. Elapsed time and completed step counts are never treated as a completion percentage.

## Privacy and limits

### Persistent records and upgrades

Version **0.3.1** defaults to `~/.expectation-bridge` (`%USERPROFILE%\.expectation-bridge` on Windows), independently of the plugin cache, temporary directory and `CODEX_HOME`. Cache replacement or a different Codex profile does not erase records for the same operating-system user and conversation ID. When upgrading from v0.3.0, migrate its temporary records as described below.

To choose a durable directory on another drive, set `EXPECTATION_BRIDGE_DATA` to an **absolute path**, for example `D:/My Records/expectation-bridge`, in the environment shared by agent commands and hooks. `--data-dir` overrides it for that invocation. `status` and `doctor` report the actual directory; `panel` uses the same selection. The plugin never changes global environment or host configuration for you.

Windows, in the PowerShell session used to launch Codex:

```powershell
$env:EXPECTATION_BRIDGE_DATA = 'D:/My Records/expectation-bridge'
codex
```

This sets only that process environment. An already-running desktop app does not inherit a new terminal variable; configure its launch environment and restart it, then check `status` before recording.

Before cleaning an earlier installation's temporary records, stop its writers and copy them with the installed controller:

```sh
python <plugin-root>/scripts/expectation.py migrate --from <old-data-dir>
python <plugin-root>/scripts/expectation.py migrate --from <old-data-dir> --apply
```

The first command previews without changing records. Applying copies valid records and leaves the source unchanged. Existing differing records are reported as conflicts, never replaced; partial copies can be retried. Old live-turn bindings are cleared, while expectations, revisions, history, completed evidence and the recording switch remain. `doctor` locates the previous temporary default when still available; use the old reported path if its environment changed. Already-deleted temporary data cannot be recovered by this tool.

Back up the **data directory**, separately from plugin installation. To restore that backup to a new location, select the destination with `--data-dir` before `migrate`, and use the backup as `--from`. Changing the actual OS user/home needs this explicit copy. Uninstalling the plugin does not delete records; deleting its data directory does.

Records stay on your machine; the live server binds to `127.0.0.1` and requires an access token. This plugin adds no telemetry or model service. Your agent provider’s own processing still applies. Do not share a live dashboard URL; share the exported receipt after reviewing its contents.

Automatic hooks depend on the host supplying a trusted independent conversation identity. Missing identity or hook errors make the hook return silently. Explicit invocation has been exercised; automatic host-event coverage, hook identity after fork and real-user benefit remain under evaluation. Actual fork IDs and explicit record isolation have been checked in an isolated host. [See what is tested](plugins/expectation-bridge/docs/COMPATIBILITY.md).

## Contribute

In the public repository, first run `cd plugins/expectation-bridge`. From the plugin source directory:

```sh
python -m unittest discover -s tests -v
python tools/package.py
```

Runtime uses the Python standard library and plain HTML/CSS/JavaScript. CI is configured for Windows and Linux; unavailable official-helper integration tests are explicitly skipped.

See [contribution guidelines](plugins/expectation-bridge/CONTRIBUTING.md), [architecture](plugins/expectation-bridge/docs/ARCHITECTURE.md), [security reporting](plugins/expectation-bridge/SECURITY.md) and the [launch experiment](plugins/expectation-bridge/docs/LAUNCH.md). Useful feedback includes a concrete expectation mismatch, the intended deliverable, and whether the plugin’s clarification helped.

Licensed under [MIT](plugins/expectation-bridge/LICENSE).
