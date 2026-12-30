# Configuration

Every setting is optional. Put your settings in `~/.kuebiko/config.toml`:

```toml
contact_email = "you@example.org"
cache_hours = 12
```

You can also set an environment variable with the prefix `KUEBIKO_`, such as `KUEBIKO_CONTACT_EMAIL`. It overrides the file.

!!! note
    No command uses these settings yet. The first ones arrive in M2.

| Setting | Default | What it does |
|---|---|---|
| `contact_email` | None | Added to the User-Agent so a site owner can reach you. SEC EDGAR will require it |
| `library_path` | `~/.kuebiko/library.db` | Where stored documents are kept |
| `cache_dir` | `~/.kuebiko/cache` | Where downloaded responses are kept |
| `requests_per_second` | `1` | Highest request rate for each host. Sources can set their own rate for an API |
| `max_body_bytes` | `25000000` | Largest download, counted after decompression |
| `cache_hours` | `24` | How long live pages and API responses are reused |

A misspelled setting in the file is reported as an error, so a typo is never silently ignored.

## The cache

The cache folder holds two files:

- `live.db` has pages and API responses. They expire after `cache_hours`.
- `captures.db` has archived pages from a fixed point in time. They never change, so they are kept permanently, and this file keeps growing.

You can delete either file when Kuebiko is not running. The documents in your library are not affected.

## Planned settings

- **API keys** (M2) will always be optional. Kuebiko never logs them or writes them to the cache.
- **LLM provider** (M3) will be Anthropic, Ollama or none. Without an LLM, you can still search, fetch, index and export.
- **Semantic search** (M6) will be off by default.
