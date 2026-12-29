# CLI

## Available now

| Command | What it does |
|---|---|
| `kuebiko --version` | Prints the installed version |
| `kuebiko --help` | Lists commands and options |

## Planned

| Command | What it does | Milestone |
|---|---|---|
| `kuebiko search "query"` | Searches one or more sources | M2 |
| `kuebiko wayback URL` | Lists or fetches archived versions of a page | M2 |
| `kuebiko sources` | Lists sources and their key requirements | M2 |
| `kuebiko research "question"` | Runs the full pipeline and writes a cited report | M3 |
| `kuebiko eval` | Scores reports for a fixed set of questions | M3 |
| `kuebiko serve-mcp` | Starts the [MCP server](mcp.md) | M4 |
| `kuebiko library` | Lists, shows, searches and exports stored documents | By M6 |
| `kuebiko doctor` | Checks configuration, keys and connections | By M7 |

These commands will print readable tables by default and accept `--json` for scripts.

!!! note "What `kuebiko eval` proves"
    The eval checks that every citation points to a stored document and that the quoted text appears in it. It does not prove that the quote supports the claim, so read the source before you rely on it.
