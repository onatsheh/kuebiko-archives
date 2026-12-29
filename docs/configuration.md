# Configuration

!!! note "Planned from M1"
    There is nothing to configure yet. Setting names will be listed here as each one is added.

Kuebiko will read settings from a TOML file and from environment variables. The defaults come from the [specification](https://github.com/onatsheh/kuebiko-archives/blob/main/SPEC.md):

| Setting | Default |
|---|---|
| Library location | `~/.kuebiko/library.db` |
| Contact email in the User-Agent | None. SEC EDGAR will not run without one |
| Request rate per host | 1 per second, adjusted per source to match published limits |
| Largest download | 25 MB |
| Semantic search | Off |
| LLM provider | Anthropic, Ollama, or none |

**API keys** are always optional and are read only from your settings. Kuebiko never logs them. Without an LLM, you can still search, fetch, index and export.
