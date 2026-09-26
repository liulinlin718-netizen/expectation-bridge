# Expectation Bridge

**Align on what “done” means before an agent starts — and keep that agreement visible while the work changes.**

[中文](plugins/expectation-bridge/README.zh-CN.md) · [Live demo](https://liulinlin718-netizen.github.io/expectation-bridge/) · [Releases](https://github.com/liulinlin718-netizen/expectation-bridge/releases) · [Architecture](plugins/expectation-bridge/docs/ARCHITECTURE.md) · [Contributing](plugins/expectation-bridge/CONTRIBUTING.md)

[![CI](https://github.com/liulinlin718-netizen/expectation-bridge/actions/workflows/ci.yml/badge.svg?branch=codex/public-release)](https://github.com/liulinlin718-netizen/expectation-bridge/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](plugins/expectation-bridge/LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](https://www.python.org/)

Expectation Bridge is an opt-in Codex plugin for a common agent UX problem: users and agents often estimate the same task very differently. A “quick fix” can turn into a redesign; a “complete feature” can end as a promising preview. The work may be reasonable, but the experience still feels wrong because scope, depth and time expectations were never made explicit.

The plugin turns the agent's existing understanding and plan into a lightweight expectation agreement: intended outcome, scope, completion depth, milestones, a justified time range when one is available, and evidence for completion. When the intent is unclear, it asks one focused question instead of pretending to know.

![Expectation Bridge showing scope and a time budget before execution](plugins/expectation-bridge/assets/demo.png)

## What you see before work starts

> I will fix the login flow and check valid and invalid inputs. The rough budget is 8–15 minutes, based on a targeted fix and regression checks. I am starting now.

This is an illustrative response, not a default estimate. When scope is ambiguous, the agent first asks a focused question. When timing is uncertain, it names the uncertainty and the next investigation step. Clear tasks continue without an extra approval.

The budget is produced in the original planning pass and announced before substantial execution. Completion quietly supplies optional learning feedback for future tasks; there is no mandatory settlement report.

## Why this project exists

Agent interfaces usually show activity, but activity is not the same as shared expectations. A spinner cannot tell you whether the agent understood “small,” whether it is building a prototype or a finished feature, or why an estimate changed.

Expectation Bridge focuses on three gaps:

| Gap | What the plugin makes visible |
|---|---|
| **Intent** | The requested outcome, boundaries and expected completion depth |
| **Execution** | Real milestones and the current estimate, including why it changed |
| **Expected wait** | A budget or named uncertainty before substantial work starts |

Its goal is expectation alignment. It does not try to make every task faster, turn elapsed time into a fake percentage, or force a precise ETA when the agent does not have enough evidence.

## How it works

```mermaid
flowchart LR
    A[User request] --> B{Intent clear?}
    B -- No --> C[Ask one focused question]
    B -- Yes --> D[Extend the existing plan]
    C --> D
    D --> E[Agree on outcome, scope and depth]
    E --> F[Show milestones and a time range]
    F --> G{Scope or evidence changed?}
    G -- Yes --> H[Explain and revise]
    H --> F
    G -- No --> J{Acceptance criteria met?}
    J -- No --> F
    J -- Yes --> I[Finish with evidence]
```

Expectation Bridge reuses the agent's native reasoning and plan. It does not add a second planner, a separate classifier, an API key or another model call.

The plugin is deliberately conservative:

- If the intended deliverable is clear, it records the agreement and starts with the existing plan.
- If a meaningful choice remains, it asks one short clarification question.
- If timing cannot be justified yet, it says the estimate is unknown and names what must be learned first.
- If scope, risk or evidence changes, it revises the estimate and records the reason.
- A preview, an interrupted turn or an expired estimate never becomes “done” by itself.

## What is included

| Component | Purpose |
|---|---|
| **Expectation skill** | Guides intent alignment, focused clarification and plan-aware estimates |
| **Lifecycle hooks** | Synchronize prompts, plan changes, stops and interruptions with the current conversation |
| **Local controller** | Stores versioned records, prevents stale writes and supports safe backup migration |
| **Read-only dashboard** | Shows budget ranges on a timeline, actual milestones, known waiting and estimate revisions |
| **Local budget learning** | Compares original estimates with observed outcomes and optionally calibrates future budgets |
| **Offline demo** | Lets anyone explore the interaction without installing Codex or running an agent |

Runtime code uses the Python standard library and plain HTML, CSS and JavaScript. Records are disabled until the plugin is explicitly enabled for a conversation.

## Budgets that learn from use

The agent supplies a rough budget while making its original plan. The plugin records it and shows a time range, elapsed execution time and real stages. Known user waits are counted separately; an overrun asks for an updated estimate rather than pretending the work is finished.

Optional learning uses local statistics, without another model call. It first collects comparable tasks, then tests candidate corrections against later outcomes. Corrections are used only after those comparisons improve; sparse or unreliable history leaves the original estimate in place. Initial predictions remain visible, so a late revision cannot erase an earlier miss.

Enable it in the conversation, for example: `$expectation-bridge Enable local budget learning for this project.` Choose conversation, project or machine scope. Task state stays conversation-local; a shared learning scope intentionally influences future enabled tasks. Learning can be turned off or cleared independently. Existing installations do not opt into sharing automatically. See [learning controls and data rules](plugins/expectation-bridge/skills/expectation-bridge/references/calibration.md).

The learning store contains numeric predictions, outcomes, timestamps and opaque grouping identifiers, not prompts or source code. Unknown timing, changed delivery scope and unsuccessful outcomes are tracked separately. More history is not a guarantee of better estimates; prospective comparisons determine whether calibration is used.

Only estimates explicitly declared to precede substantive work can train future budgets. Late, unspecified-origin and older unqualified estimates stay out of calibration; actual duration must also be complete. The plugin records the agent’s declaration and cannot independently prove conversation ordering.

## Try the experience first

Open the [live browser demo](https://liulinlin718-netizen.github.io/expectation-bridge/), or download the standalone HTML file from [Releases](https://github.com/liulinlin718-netizen/expectation-bridge/releases). The downloaded demo needs no Python, network connection or API key.

Try this sequence:

1. Start with an ambiguous request and choose the intended deliverable.
2. Read the scope and time budget before execution starts.
3. Optionally try historical calibration and see the initial range change.
4. Start the simulation, advance stages and revise an overrun.
5. Finish the task. Saving a record is optional; learning supports the next start budget.

The demo uses clearly labeled sample data. It does not run an agent or execute a real task.

## Install

Requirements:

- A Codex build with plugin support
- Python 3.10+ available as `python` to Codex and its hooks

Install the GitHub marketplace and plugin:

```sh
codex plugin marketplace add liulinlin718-netizen/expectation-bridge
codex plugin add expectation-bridge@expectation-bridge
```

Then:

1. Start a new Codex conversation so the bundled skill is loaded.
2. In the same Codex CLI profile, open `/hooks`.
3. Review the four Expectation Bridge hook definitions and trust the ones you accept.
4. Enable the plugin only in conversations where you want expectation tracking.

Codex skips new or changed non-managed hooks until they are reviewed. See the [official hook trust documentation](https://learn.chatgpt.com/docs/hooks#review-and-trust-hooks).

For a local checkout or extracted source archive, run `codex plugin marketplace add .` from the repository root, followed by the same `codex plugin add` command. The source archive is a complete marketplace; the smaller plugin archive is the plugin payload.

## Use

In a new conversation, invoke the skill directly:

```text
$expectation-bridge Enable expectation alignment for this conversation.
$expectation-bridge Show status.
$expectation-bridge Turn off expectation alignment.
```

Typical natural-language requests also work:

```text
Enable Expectation Bridge for this task.
Show the expectation dashboard for this conversation.
Turn off expectation tracking here.
```

The installation is available to Codex, while the recording switch is isolated to the current conversation. Turning it off stops future records and guidance; it does not stop the underlying task.

### Example agreement

| Field | Example |
|---|---|
| Outcome | Restore password login |
| Scope | The reported login failure |
| Depth | Fix plus relevant regression checks |
| Estimate | Unknown until the failing path is reproduced |
| Revision | Session renewal is also affected; add one milestone and revise the range |
| Done | Tests pass and the agreed login flow is verified |

### Open the dashboard

Ask Codex:

```text
Show the Expectation Bridge dashboard for this conversation.
```

The dashboard is read-only. It can open in a browser window, use picture-in-picture where supported, and export a reviewable receipt. Opening it does not enable recording.

## Data and privacy

- Records stay on the local machine by default in `~/.expectation-bridge` (`%USERPROFILE%\.expectation-bridge` on Windows).
- The dashboard server binds to `127.0.0.1` and requires an access token.
- The plugin adds no telemetry, external model service or API key.
- Live dashboard URLs contain access credentials; do not share them. Review exported receipts before sharing.
- Uninstalling the plugin does not delete saved records. Delete the data directory only when you intend to remove them.

To use another durable location, set `EXPECTATION_BRIDGE_DATA` to an absolute path in the environment shared by Codex and its hooks. `status`, `doctor` and `panel` report or reuse the selected location.

Safe record migration is preview-first and preserves the source:

```sh
python <plugin-root>/scripts/expectation.py migrate --from <old-or-backup-data-dir>
python <plugin-root>/scripts/expectation.py migrate --from <old-or-backup-data-dir> --apply
```

Different existing destination records are reported as conflicts and are never overwritten.

## Design principles and limits

- **Plan-aware:** extend the agent's existing plan instead of competing with it.
- **Honest uncertainty:** prefer an unknown estimate to unsupported precision.
- **Revision over theater:** explain changed scope and timing instead of hiding drift behind a progress percentage.
- **Conversation isolation:** keep switches and records tied to an independent conversation identity supplied by the host.
- **Evidence-based handoff:** store claimed verification without pretending the plugin independently ran or proved it.
- **Opt-in operation:** installation alone does not enable recording for every conversation.

Time estimates are advisory. They can be wrong, and they should change when new evidence appears. Host environments must provide a stable, independent conversation identity for automatic synchronization; missing identity causes the hook to skip the event rather than mix records.

## Repository layout

```text
plugins/expectation-bridge/
├── .codex-plugin/   Plugin manifest
├── skills/          Agent instructions and examples
├── hooks/           Codex lifecycle integration
├── scripts/         Controller, storage and dashboard server
├── web/             Dashboard and offline demo
├── tests/           Runtime, persistence and packaging checks
└── docs/            Architecture and compatibility notes
```

See [Architecture](plugins/expectation-bridge/docs/ARCHITECTURE.md) for the data model and runtime flow.

## Contributing

Issues and pull requests are welcome. Good reports include the original request, the expected deliverable, what the agent appeared to understand, and where the experience diverged.

From `plugins/expectation-bridge` in the public repository:

```sh
python -m unittest discover -s tests -v
node --check web/app.js
node --check web/demo.js
python tools/package.py
```

Read [CONTRIBUTING.md](plugins/expectation-bridge/CONTRIBUTING.md) before submitting a change. Please report security issues through [SECURITY.md](plugins/expectation-bridge/SECURITY.md), not a public issue.

## License

[MIT](plugins/expectation-bridge/LICENSE)
