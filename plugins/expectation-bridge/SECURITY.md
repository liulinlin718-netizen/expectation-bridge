# Security

The plugin runs local Python scripts with the host's granted permissions. Review code and hook trust prompts before enabling it.

The live dashboard binds to loopback, has one fixed conversation, requires a bearer token and exposes no mutation endpoint. Its token-bearing URL is an access credential. Exported receipts may contain task information even though they omit the token. The offline demo uses sample data.

## Reporting

Use the repository's private vulnerability reporting feature if it is enabled. Otherwise open an issue containing only a high-level description and ask the maintainer for a private reporting channel. Do not include credentials, live dashboard URLs, private prompts or an exploit that exposes another user's data in a public issue.

This early project has no promised security-response SLA. Native agent permissions, sandbox behavior and model-provider data handling remain controlled by the host.
