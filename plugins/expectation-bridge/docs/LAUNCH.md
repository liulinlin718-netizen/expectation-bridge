# Use Expectation Bridge

[English overview](../README.md) · [中文说明](../README.zh-CN.md) · [Interactive demo](https://liulinlin718-netizen.github.io/expectation-bridge/)

## First use

1. Install the plugin from the [marketplace](../README.md#install). If you downloaded the **source marketplace** ZIP, unpack it and run `codex plugin marketplace add <path-to-unpacked-marketplace>` followed by `codex plugin add expectation-bridge@expectation-bridge`. The path must contain `.agents/plugins/marketplace.json`. Keep a registered local directory in place.
2. Open a fresh chat in that profile. Select the enable prompt or type `$expectation-bridge:expectation-bridge Enable this chat. Fix the login error and verify the flow.` The dollar-prefixed name belongs in chat, not your terminal.
3. Look for a specific question, or a statement of delivery with a reasoned estimate or named uncertainty **before work starts**. A tool response alone is insufficient.
4. To test ongoing reminders, review the four commands in `/hooks`, then send a second task in the enabled conversation. Check the last received prompt event in the panel or ask for status. An unrelated stop or plan event does not establish prompt delivery. Ask for status in another chat. It should be off.

For a one-off request, omit “Enable this chat”. The skill can align scope verbally without saving anything. A task with incomplete scope should not require a time budget from the user.

## Panel and controls

Ask Codex to open the panel in a tracked conversation. The returned URL is a private, temporary link to a server on 127.0.0.1. It is read-only. Answer questions in the original chat. Click an answer to copy it, then paste it into Codex. If the clipboard is blocked, the text is selected for manual copying. The panel never submits an answer or changes settings.

The [browser demo](https://liulinlin718-netizen.github.io/expectation-bridge/?scenario=trip) accepts sample choices directly. **Use in Codex** opens an editable draft with the full skill name. It defaults to a single request. The draft stays on the page until the dialog closes. The browser uses your language preference unless the link specifies `lang=en` or `lang=zh`.

- **Elapsed** counts observed execution since the plan was recorded. Known pauses are tracked separately. Time before registration is outside the clock.
- **Remaining** is a range. The finish window uses local dates and times. With no matching active turn, the panel shows the last estimate and its timestamp. Ask for an update in the original chat. A status check alone never restarts the timer.
- **Verification** stays pending after the last step until the agent records evidence. A preview can be delivered while the remaining work continues.
- **Float** requests a browser picture-in-picture window with a popup fallback. Keep the main tab open. Compact view works in the main page.
- **Off** freezes recording and hides the panel's task. It does not cancel the underlying work or erase records. Ask to resume the same task with an updated estimate after re-enabling.
- Learning has its own [scope and off control](../skills/expectation-bridge/references/calibration.md). Clearing a shared scope affects all consumers of its statistics.

Stop a manually launched panel with Ctrl+C in its terminal. For a panel launched by the agent, ask it to stop the particular panel process.

## Troubleshooting

From a checkout, enter `plugins/expectation-bridge`. In the plugin-only ZIP use the directory containing `scripts/`. Run these in a terminal.

```sh
python --version
codex --version
python scripts/expectation.py doctor --host
```

The report is local. Share only its redacted `host` section for support. A terminal outside an agent command may lack an active thread ID. The host check can still test discovery.

| Result or symptom | What to check |
| --- | --- |
| No plugin tools or instructions | Try the full skill name. This is a local Skill with optional hooks. Searching a connector catalog alone cannot determine whether it is installed. |
| `not_installed` or `plugin_disabled` | Check the selected profile, marketplace and plugin switch. If using a local marketplace, confirm its source still exists. |
| `skill_disabled` | Enable the separate `expectation-bridge:expectation-bridge` Skill in Codex. A disabled skill can coexist with an installed plugin. |
| `outdated_prompt` | Use the full name and update the plugin. A short name can miss the namespaced skill. |
| `duplicate_plugins` or `duplicate_skills` | Choose one source in Codex. Avoid keeping the personal and GitHub editions active together. |
| `explicit_only` | Manual invocation is available. For automatic events, check which commands are disabled, missing or awaiting review in `/hooks`. |
| `discovered` but no event | Send a **new** message in the enabled chat and check the event timestamp. Check Python availability and the same data path in command and hook processes. Automatic events need compatible host identity fields. |
| `unsupported`, `cli_missing`, `discovery_timeout` or `discovery_failed` | Use a plugin-capable CLI in the same profile. The diagnosis is inconclusive. |
| Cannot save local state | Check the profile's write permissions. Continue verbal alignment. Avoid broadening the host's sandbox to make the plugin work. |

For a local marketplace update, replace only your own plugin source or register its new location using native Codex controls. Refreshing a Git marketplace does not update a local folder. See [build and recovery](../tools/README.md).
