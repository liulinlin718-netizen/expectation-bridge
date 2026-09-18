# Distribution tools

Python 3.10 or later is required. These scripts use only the Python standard library.

## Build

From the extracted project root:

```text
python tools/package.py
```

This creates `dist/expectation-bridge-VERSION.zip`, `.zip.sha256`, and the standalone offline `expectation-bridge-demo.html`. The HTML embeds the same dashboard renderer, styles and preset demo module; it needs only a browser. ZIP entries are explicitly allowlisted in `distribution.py`; working data, chat state, tests, caches, credentials, and arbitrary new files are not recursively included. Timestamps and entry order are stable. Adding a release file requires reviewing that allowlist. A checksum detects corruption; it is not a publisher signature.

## Install

### Public native marketplace

From the root of the public source repository (which contains `.agents/plugins/marketplace.json` and `plugins/expectation-bridge/`):

```text
codex plugin marketplace add .
codex plugin add expectation-bridge@expectation-bridge
```

This native path needs Codex and Python; end users do not need official developer helpers. The plugin ZIP contains only the payload; use the source ZIP for the complete local marketplace.

### Personal developer installation

The installer requires a locally installed **official `plugin-creator` skill**, including its scaffold, identifier validation, marketplace-name reader, and cachebuster scripts. The installer locates it under `CODEX_HOME/skills/.system/plugin-creator` or `CODEX_HOME/skills/plugin-creator` (`CODEX_HOME` defaults to `~/.codex`). If discovery fails, pass `--skill-root PATH`. Missing helpers cause a clear failure before writes.

The official helpers are deliberately not bundled: their redistribution license has not been established. Consequently this is a single-entry installer, **not a completely self-contained installation dependency bundle**. Plugin runtime does not need those helpers.

```text
python tools/install.py --dry-run
python tools/install.py
```

The default flow prepares `~/.agents/plugins/marketplace.json` using the official scaffold and places source files at `~/plugins/expectation-bridge`. The scaffold's `./plugins/expectation-bridge` source path is relative to the personal marketplace root (the home directory), not to the directory containing `marketplace.json`. This personal marketplace is discovered automatically. It then invokes the public CLI command `codex plugin add expectation-bridge@MARKETPLACE_NAME`. It never edits Codex `config.toml` or global `AGENTS.md` and never runs `codex plugin marketplace add` for this default path.

Use `--prepare-only` if you want to complete installation in the Codex UI. JSON output includes a `view_url`. Without a Codex CLI, the result is `prepared_pending_install`, with exit code **2**, not a success claim. An existing entry with a different source is rejected instead of being repointed. Other marketplace entries and metadata are preserved. Updates overlay only allowlisted files, preserve unknown files, and use the official version-cachebuster helper before native reinstall. No recursive deletion is performed.

| Exit | Meaning |
| --- | --- |
| 0 | Dry run validated, or native Codex installer returned success; inspect `status` |
| 1 | Validation, preparation, or native installation failed |
| 2 | Files/marketplace prepared; UI/native installation remains outstanding |

Native installer success does not prove hook trust or host behavior. In the same CLI profile, open `/hooks`, review the four plugin command hooks, and trust the definitions you accept; changed definitions need review again. `enabled: true` with `trustStatus: untrusted` is discovery, not automatic execution. Open a new Codex task after installing/updating, then explicitly invoke `$expectation-bridge 开启预期桥。`. Use `$expectation-bridge 关闭预期桥。` to stop recording and feedback, or `$expectation-bridge 查看状态。` for a read-only check. The plugin is available globally; installation does not activate every task. Trusted hooks are still dispatched by the host for inactive tasks.

## Safe sandbox verification

```text
python tools/install.py --home PATH_TO_TEMPORARY_HOME
```

`--home` only prepares that sandbox and **never runs the Codex CLI**, even when one is found. It cannot equal the real home. No UI installation is claimed; expected exit is 2. Development uses temporary directories and never installs into the user's real profile. `--dry-run` makes no writes, including no sandbox creation.

## Export a public source repository

Maintainers with the official `plugin-creator` skill can run this from the plugin source directory:

```text
python tools/public_repo.py --output dist/public-repository
```

The destination must be empty. Export uses the official scaffold to create a separate `expectation-bridge` marketplace, then copies explicitly allowed source, tests and contribution files. It writes a reproducible source ZIP and checksum beside the destination. It excludes local validation history, state, screenshots other than the designated public demo, caches and unrelated workspace files. No developer helper code is redistributed.

The public repository puts the plugin under `plugins/expectation-bridge/` and GitHub workflows at its root. Export can also be rerun from that nested plugin source into a new empty destination.

## Uninstall

Use Codex's native plugin removal UI/command for the installed plugin. Confirm the command spelling with your installed `codex plugin --help`; this package does not provide a guessed recursive-delete uninstaller. Plugin removal and deleting saved local progress data are separate decisions. Disable the active task with the plugin's `off` command before removal if needed. Unknown files in the prepared plugin directory are retained during updates.

## Sources

Installer integration follows the locally supplied official `plugin-creator/SKILL.md` and `references/installing-and-updating.md`. Public extension documentation: https://learn.chatgpt.com/docs/build-plugins . No helper source code is copied into this distribution.
