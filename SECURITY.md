# Security and privacy

## Local data

The controller stores per-conversation JSON under `~/.expectation-bridge/threads`. Records may include outcome, scope, step labels, questions, verification evidence, model and turn identifiers. Avoid copying secrets or raw transcripts into these fields. A hashed filename is an identifier, not encryption. Protect this directory like other private project data.

Learning is separately enabled. Its SQLite database stores numeric forecasts and outcomes, timestamps, grouping hashes, flags and exclusion reasons. Scope sharing can affect budgets in other conversations that explicitly select the same project or machine scope. Clearing a scope removes its statistics, including shared samples. It does not delete conversation files. Turning off tracking or uninstalling the plugin preserves local files. Back up needed records before deleting a data directory.

## Execution boundaries

- The plugin issues no external analytics or model requests. The normal Codex host still processes messages and tool outputs. A diagnostic invokes the installed Codex CLI only on request.
- Trusted command hooks run with permissions determined by the host. Review [the definitions](plugins/expectation-bridge/hooks/hooks.json) and downloaded code before trusting them. Use a trusted Python executable on PATH. The commands start Python in isolated mode. Unavailable or invalid events are ignored.
- The optional server binds to 127.0.0.1, checks the request host and origin, and serves one fixed thread with a bearer token. Its URL fragment grants access. Keep the URL out of issues, screenshots and shared logs. Stop the panel process to revoke access. Exported Markdown may contain task text.
- The public browser demo uses sample data. It has no access to local records. Distribution archives are built from explicit allowlists. Checksums help detect unintended changes. Verify the origin of your download separately.

## Reporting

Use the repository's private vulnerability reporting feature if available. Otherwise open an issue containing a short high-level description and request a private channel. Do not include credentials, live dashboard links, private prompts or another user's data. Include the affected version and host platform privately.
