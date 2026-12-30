# Configuration

Every setting is optional. Put your settings in `~/.kuebiko/config.toml`:

```toml
cache_hours = 12
wikipedia_langs = ["en", "ja"]

[api_keys]
openalex = "your-key"
```

Keep `[api_keys]` at the end, because every line below it is read as a key.

You can also use environment variables, which override the file:

| Setting | Environment variable |
|---|---|
| `cache_hours = 12` | `KUEBIKO_CACHE_HOURS=12` |
| `wikipedia_langs = ["en", "ja"]` | `KUEBIKO_WIKIPEDIA_LANGS=["en","ja"]` |
| `openalex` under `[api_keys]` | `KUEBIKO_API_KEYS__OPENALEX=your-key` |

## Settings

| Setting | Default | What it does |
|---|---|---|
| `contact_email` | None | Added to the User-Agent so a site owner can reach you. SEC EDGAR will require it |
| `library_path` | `~/.kuebiko/library.db` | Where stored documents are kept |
| `cache_dir` | `~/.kuebiko/cache` | Where downloaded responses are kept |
| `requests_per_second` | `1` | Highest request rate for each host. Sources can set their own rate for an API |
| `max_body_bytes` | `25000000` | Largest download, counted after decompression |
| `cache_hours` | `24` | How long live pages and API responses are reused |
| `wikipedia_langs` | `["en"]` | The Wikipedias to search, by [language code](https://en.wikipedia.org/wiki/List_of_Wikipedias). `--wiki-lang` replaces it for one search |
| `searxng_url` | None | The address of your SearXNG server, such as `http://localhost:8080` |
| `log_level` | `warning` | `info` shows every request, like `--verbose` |
| `api_keys` | None | Optional keys, by source name. Kuebiko never logs them or writes them to the cache |

A misspelled setting in the file is reported as an error, so a typo is never silently ignored.

## The cache

The cache folder holds two files:

- `live.db` has pages and API responses. They expire after `cache_hours`.
- `captures.db` has archived pages from a fixed point in time. They never change, so they are kept permanently, and this file keeps growing.

You can delete either file when Kuebiko is not running. The documents in your library are not affected.

## Planned settings

- **LLM provider** (M3) will be Anthropic, Ollama or none. Without an LLM, you can still search, fetch, index and export.
- **Semantic search** (M6) will be off by default.
