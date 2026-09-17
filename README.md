# Expectation Bridge

**Agree on what done means before your coding agent starts.**

[中文](plugins/expectation-bridge/README.zh-CN.md) · [Try the demo](https://liulinlin718-netizen.github.io/expectation-bridge/) · [Download](https://github.com/liulinlin718-netizen/expectation-bridge/releases/tag/v0.3.0) · [How it works](plugins/expectation-bridge/docs/ARCHITECTURE.md) · [Compatibility](plugins/expectation-bridge/docs/COMPATIBILITY.md)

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

Open the [live demo](https://liulinlin718-netizen.github.io/expectation-bridge/), or download [expectation-bridge-demo.html](https://github.com/liulinlin718-netizen/expectation-bridge/releases/download/v0.3.0/expectation-bridge-demo.html) and open it in your browser. The downloaded file needs no installation or network connection. The [demo source](plugins/expectation-bridge/web/index.html) also works after downloading the repository; GitHub’s file viewer does not run HTML.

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

Start a new Codex conversation, then use:

```text
$expectation-bridge Enable expectation alignment for this conversation.
$expectation-bridge Show status.
$expectation-bridge Turn off expectation alignment.
```

Recording starts off. The plugin is installed globally; the recording switch applies to the current conversation. Turning it off stops subsequent records and guidance, not your task. Registered hooks still have a small process-startup cost in inactive conversations.

To see a live panel, ask: **“Show the Expectation Bridge dashboard for this conversation.”** Floating views use browser picture-in-picture where supported, otherwise a separate window.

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

Records stay on your machine; the live server binds to `127.0.0.1` and requires an access token. This plugin adds no telemetry or model service. Your agent provider’s own processing still applies. Do not share a live dashboard URL; share the exported receipt after reviewing its contents.

Automatic hooks depend on the host supplying a trusted independent conversation identity. Missing identity or hook errors make the hook return silently. Explicit invocation has been exercised; full automatic host-event coverage, fork behavior and real-user benefit remain under evaluation. [See what is tested](plugins/expectation-bridge/docs/COMPATIBILITY.md).

## Contribute

In the public repository, first run `cd plugins/expectation-bridge`. From the plugin source directory:

```sh
python -m unittest discover -s tests -v
python tools/package.py
```

Runtime uses the Python standard library and plain HTML/CSS/JavaScript. CI is configured for Windows and Linux; unavailable official-helper integration tests are explicitly skipped.

See [contribution guidelines](plugins/expectation-bridge/CONTRIBUTING.md), [architecture](plugins/expectation-bridge/docs/ARCHITECTURE.md), [security reporting](plugins/expectation-bridge/SECURITY.md) and the [launch experiment](plugins/expectation-bridge/docs/LAUNCH.md). Useful feedback includes a concrete expectation mismatch, the intended deliverable, and whether the plugin’s clarification helped.

Licensed under [MIT](plugins/expectation-bridge/LICENSE).
