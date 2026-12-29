# Distribution and validation

Run from the directory containing `.codex-plugin/`, `scripts/` and `tools/`. All shipped Python commands require Python 3.10+ and use the standard library.

## Install

For routine use, follow the [Git marketplace instructions](../README.md#install). Two downloads serve different layouts.

- **Source ZIP** contains a native marketplace. Register the unpacked directory containing `.agents/plugins/marketplace.json` with `codex plugin marketplace add <directory>`. Keep it available after installation.
- **Plugin ZIP** contains a single plugin. From its unpacked root, `python tools/install.py --dry-run` previews the personal marketplace changes. `python tools/install.py` prepares them and invokes Codex. Use one marketplace source at a time.

The personal installer preserves unrelated entries and extra files. It rejects conflicting plugin sources and unsafe paths. It stages known files, replaces them individually and restores previous contents if the copy fails. Re-running an update uses a content fingerprint so Codex can identify changes.

`--prepare-only` stages the files without running Codex. `--home <sandbox-directory>` always means preparation in a test directory. The installer exits 0 for a successful preview or verified install, 2 for prepared or attention required, and 1 for a failure. Check the reported status. Preparation alone does not enable a plugin.

## Build and verify

```sh
python tools/package.py
python tools/public_repo.py --output dist/review/source
python tools/check_codex.py
```

- `package.py` builds the plugin ZIP, SHA-256 sidecar and offline HTML. The plugin ZIP excludes source-only tests and native smoke tools.
- `public_repo.py` requires a source checkout and an empty output directory. It generates the market, rebased root docs, GitHub Pages file, tests and source ZIP. The ZIP and checksum are placed next to the output directory. Use `--check` from a marketplace checkout to verify generated files.
- `check_codex.py` requires the native Codex CLI. Use Python 3.14 for zstd support. Supply `--codex <executable>` to test an alternate binary. It installs the exported archive in a temporary profile and counts skill bodies sent to a local Responses fixture. No actual model is evaluated or paid for. It also checks discovery, an independent disabled skill, isolation and completion semantics.

For host troubleshooting see [usage](../docs/LAUNCH.md) and [the release checklist](../docs/RELEASE_CHECKS.md).
