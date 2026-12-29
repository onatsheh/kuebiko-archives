# MCP server

!!! note "Planned for M4"
    The server does not exist yet. Setup steps for Claude Code and Claude Desktop will be added here when it does.

[MCP](https://modelcontextprotocol.io/) lets AI agents call outside tools. `kuebiko serve-mcp` will give an agent the same core as the CLI, over standard input and output.

| Tool | What it does |
|---|---|
| `search_sources` | Searches several sources at once |
| `search_source` | Searches one source |
| `fetch_document` | Fetches a result and stores its text |
| `wayback_snapshots` | Lists archived versions of a page |
| `wayback_fetch` | Fetches one archived version |
| `library_search` | Searches stored documents |
| `library_get` | Returns one stored document |
| `research` | Runs the full pipeline |

Results will be compact JSON with stable IDs, so an agent can ask for details only when it needs them. Text from the web will be labelled as untrusted.
