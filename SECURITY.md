# Security policy

## Report a vulnerability

Please report it privately through [GitHub's private vulnerability form](https://github.com/onatsheh/kuebiko-archives/security/advisories/new). Do not open a public issue.

Include what an attacker could do, the steps to reproduce it, and the version or commit you tested. Remove any API keys from logs before you attach them.

## Supported versions

Kuebiko has no release yet, so fixes go to the `main` branch only.

## What matters most

Kuebiko will handle untrusted web content and optional API keys. We especially want to hear about:

- fetched content being executed, or steering an LLM through prompt injection
- API keys appearing in logs, reports or error messages
- requests reaching private network addresses or skipping the robots.txt rules
