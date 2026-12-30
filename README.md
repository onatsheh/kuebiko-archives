# The Kuebiko Archives

[![CI](https://github.com/onatsheh/kuebiko-archives/actions/workflows/ci.yml/badge.svg)](https://github.com/onatsheh/kuebiko-archives/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](pyproject.toml)

**One question, many free public archives, and a report whose every citation you can check.**

Kuebiko is an open-source deep-research engine. It is designed to search web archives, open-access papers, public records, books and discussions at once, keep what it finds in a local library, and write Markdown reports that cite stored sources. It will run as a command-line tool and as an MCP server for Claude and other agents.

> [!NOTE]
> **Kuebiko is pre-alpha.** Today you can search five archives and open old versions of web pages. Written reports come next; see [Status](#status).

## Quickstart

You need [git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/getting-started/installation/).

```sh
git clone https://github.com/onatsheh/kuebiko-archives.git
cd kuebiko-archives
uv sync
uv run kuebiko search "kyoto protocol"
uv run kuebiko wayback example.com --at 2010-06-01
```

No account or key is needed. See [every command](docs/cli.md) and [every source](docs/sources.md).

## How it will work

```mermaid
flowchart TD
    Q[Question] --> P["Planner<br/>(LLM, optional)"]
    P --> F[Parallel fan-out]
    F --> S[Sources]
    S --> H["Polite fetcher<br/>robots.txt, rate limits, cache"]
    H --> X["Extractor<br/>HTML and PDF to text"]
    X --> L[("Local library<br/>SQLite full-text search")]
    L --> W["Synthesizer (LLM)"]
    W --> R[Cited Markdown report]
```

The CLI and the MCP server share this same core.

- **Depth:** old and deleted pages, open-access full text, and primary records.
- **Trust:** every `[n]` points to a stored document that contains the quoted text.
- **Memory:** a local library you can search offline, which grows with each session.

## Status

| Milestone | What it adds | State |
|---|---|---|
| M0 | Package, tooling, CI, docs | Done |
| M1 | Polite HTTP client, text extraction, local library | Done |
| M2 | Search in the Wayback Machine, OpenAlex, arXiv, Wikipedia and SearXNG | Done |
| M3 | `kuebiko research` with cited reports | Next |
| M4 | MCP server, with setup for Claude Code and Claude Desktop | Planned |
| M5 | Seven more sources, plus Unpaywall | Planned |
| M6 | Optional semantic search, projects, export | Planned |
| M7 | v0.1.0 on PyPI and a hosted docs site | Planned |

## What Kuebiko will not do

Kuebiko never bypasses paywalls, logins, CAPTCHAs or robots.txt. It uses official APIs under their published terms. It limits its request rate per host, identifies itself honestly, and caches responses. The full rules are in [SPEC.md](SPEC.md#5-politeness-and-safety-non-negotiable).

## Learn more

- [Documentation](docs/index.md)
- [Technical specification](SPEC.md)
- [Contributing](CONTRIBUTING.md)
- [Security policy](SECURITY.md)

Licensed under [Apache-2.0](LICENSE).
