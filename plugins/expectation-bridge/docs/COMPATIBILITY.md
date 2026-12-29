# Compatibility and boundaries

| Component | Requirement | Without it |
| --- | --- | --- |
| Skill | A plugin-capable Codex host that loads the enabled namespaced skill | Check the profile and skill switch. |
| Recording | Python 3.10+ and a writable shared data directory | The agent can still align scope verbally. |
| Automatic reminders | A trusted and enabled command, a compatible event shape and a recorded chat | Call the skill explicitly. |
| Panel | A local browser that can reach the loopback server | Use chat updates and status. |
| Calibration | SQLite support and enough comparable, confirmed observations | Use the plan estimate. |

## Discovery and identity

The full skill invocation is `$expectation-bridge:expectation-bridge`. The shipped prompts use this name and `allow_implicit_invocation: false`. A plugin mention and an explicit skill selection are distinct host inputs. The [native smoke test](../tools/README.md) checks the skill body delivered by Codex without trusting commands or using a hosted model.

- CLI mutations require an independent `CODEX_THREAD_ID`. The manual test override `--thread` is never used to guess a live identity.
- Hook events prefer `thread_id` or the matching environment value. Conflicts are ignored. In the Codex 0.180 CLI, native events can omit both. The compatibility path requires a canonical session UUID, the same UUID suffix on the rollout filename, a turn ID, and no subagent markers. It checks the filename only. It never opens the transcript.
- The compatibility path accepts plan, stop and interrupt events only for the current prompt's bound turn. Session ID by itself and working directory are never sufficient. Other host shapes can cause automatic delivery to be skipped.
- In an untracked chat, a trusted prompt hook can recognize an explicit leading `[@…](plugin://expectation-bridge@…)` chip and offer a one-turn alignment hint without saving a record. It never auto-enables tracking or learning. The full skill command remains the portable entry point.
- The setup check reports `prompt_hook` separately. A trusted prompt hook can deliver reminders with other callbacks disabled. `last_prompt_at` means a prompt event was received since activation. Explicit skill calls at the beginning of a prompt skip the duplicate hint but still count as events. A quoted command within the task does not suppress a reminder.
- Hooks are optional. Installed command hooks can incur process startup cost even in inactive conversations. If you need zero automatic dispatch, leave them disabled in the host. Disabling the plugin globally is separate from stopping tracking in one chat.

See OpenAI's [hooks](https://learn.chatgpt.com/docs/hooks), [skills](https://learn.chatgpt.com/docs/build-skills) and [app server](https://learn.chatgpt.com/docs/app-server) documentation.

## Browser and data

The dashboard is a browser window, with an optional floating mode where supported. The offline demo is a self-contained HTML document. The live server binds to loopback and serves one thread. A browser running on another machine cannot use that machine's localhost to reach it.

The controller reads schema 1 and 2. The first schema 1 write preserves original bytes in a sibling `.v1-backup`. Legacy forecasts retain their wall-clock basis. Tasks using `budget` track execution, known pauses and unknown intervals separately. Existing full-plan `record` clients continue using seconds. Compact `start` and `update` inputs use minutes. [Upgrade and recovery](../skills/expectation-bridge/references/maintenance.md)
