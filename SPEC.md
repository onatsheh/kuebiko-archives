# The Kuebiko Archives — Technical Specification

> *Kuebiko (久延毘古) — the scarecrow deity of Japanese myth who cannot walk, yet knows everything under heaven.*

**Kuebiko** is an open-source deep-research engine. It queries the world's free public archives — web archives, open-access scholarship, public records, books — extracts and indexes what it finds, and produces cited research reports. It runs as a **CLI** and as an **MCP server**, so any AI agent can use it as a toolset.

- Repo: `kuebiko-archives` · Package: `kuebiko` · CLI: `kuebiko`
- License: Apache-2.0
- Python: 3.12+

---

## 1. Goals and non-goals

**Goals**
1. One query fans out across many free public sources in parallel.
2. Every claim in a report traces to a stored, citable document (URL, archive timestamp, DOI).
3. A local, persistent research library that grows across sessions and is searchable offline.
4. First-class MCP server so Claude and other agents can call every source as a tool.
5. Polite by construction: robots.txt, per-host rate limits, honest User-Agent, caching.
6. Production quality: typed, tested, documented, CI-gated, reproducible installs.

**Non-goals**
- Bypassing paywalls, logins, CAPTCHAs, or access controls. Ever.
- Storing the whole internet. Kuebiko fetches on demand and keeps only what research touches.
- A web UI in v1 (CLI + MCP first; a UI can sit on top later).

---

## 2. Architecture

```
            ┌──────────── CLI (typer + rich) ────────────┐
            │                                            │
 query ──▶  Planner ──▶ Fan-out ──▶ Sources[] ──▶ Fetcher ──▶ Extractor ──▶ Library
            (LLM, optional)  (asyncio)  (plugins)   (polite HTTP)  (text/PDF)   (SQLite FTS5
            │                                                                   + embeddings)
            └──────────── MCP server (same core) ─────────┘                         │
                                                                                   ▼
                                                              Synthesizer (LLM) ──▶ Report (Markdown, cited)
```

### Package layout
```
kuebiko-archives/
├── src/kuebiko/
│   ├── __init__.py
│   ├── cli.py              # typer app
│   ├── mcp_server.py       # MCP server exposing core ops as tools
│   ├── config.py           # pydantic-settings; TOML + env
│   ├── errors.py           # user-facing errors: what went wrong, how to fix it
│   ├── models.py           # Query, Hit, Document, Citation, Report
│   ├── http.py             # PoliteClient: robots, rate limit, retries, cache
│   ├── extract.py          # HTML → text (trafilatura), PDF → text (pypdfium2)
│   ├── library.py          # SQLite store, FTS5, embeddings, dedupe
│   ├── planner.py          # query → sub-queries per source
│   ├── synth.py            # documents → cited report
│   ├── llm.py              # provider interface: Anthropic, Ollama, none
│   ├── unpaywall.py        # DOI → legal open-access copy (resolver, not a Source)
│   ├── evaluate.py         # golden-question eval behind `kuebiko eval`
│   └── sources/
│       ├── base.py         # Source protocol + registry
│       ├── wayback.py
│       ├── commoncrawl.py
│       ├── openalex.py
│       ├── arxiv.py
│       ├── semantic_scholar.py
│       ├── wikipedia.py
│       ├── searxng.py
│       ├── edgar.py
│       ├── gdelt.py
│       ├── openlibrary.py
│       ├── courtlistener.py
│       └── hackernews.py
├── tests/
│   ├── fixtures/           # recorded HTTP responses — tests never hit the network
│   ├── unit/
│   └── integration/        # marked @pytest.mark.live, opt-in only
├── evals/
│   ├── questions.yaml      # golden research questions (§10)
│   └── results/            # one JSON file per run
├── docs/                   # mkdocs-material site
├── .github/
│   ├── workflows/ci.yml    # lint, typecheck, test on 3.12/3.13
│   ├── workflows/release.yml  # tag → build → PyPI (trusted publishing)
│   ├── ISSUE_TEMPLATE/
│   └── pull_request_template.md
├── pyproject.toml
├── README.md
├── CONTRIBUTING.md
├── SECURITY.md
├── CODE_OF_CONDUCT.md
├── CHANGELOG.md            # Keep a Changelog format
├── LICENSE
└── CLAUDE.md
```

---

## 3. Core contracts

```python
# models.py — pydantic v2, frozen where possible
class Query(BaseModel):
    text: str
    since: date | None = None
    until: date | None = None
    limit: int = 20

class Hit(BaseModel):
    source: str                 # registry name, e.g. "openalex"
    url: HttpUrl
    title: str
    snippet: str | None
    published: datetime | None
    archived_at: datetime | None  # for Wayback / Common Crawl captures
    language: str | None        # Wikipedia language code, e.g. "ja"
    doi: str | None
    score: float | None

class Document(BaseModel):
    id: str                     # sha256 of canonical URL + archived_at + text hash
    hit: Hit
    text: str
    content_type: str
    fetched_at: datetime

class Citation(BaseModel):
    doc_id: str
    quote: str                  # short supporting span from Document.text
```

```python
# sources/base.py
class BaseSource(ABC):
    name: ClassVar[str]
    description: ClassVar[str]
    requires_key: ClassVar[bool] = False
    api_endpoints: tuple[str, ...]  # exact documented API URLs; see §5

    @abstractmethod
    async def search(self, query: Query) -> list[Hit]: ...
    async def fetch(self, hit: Hit) -> Document: ...   # default: PoliteClient + extract
```

**Canonical URL:** scheme and host in lowercase, without the default port, the fragment, or the tracking parameters `utm_*`, `gclid` and `fbclid`. Everything else is kept.

**Document IDs** include a hash of the text, so a page that changes is stored as a new document and citations to the old text stay valid.

Sources self-register via a decorator. Adding a source = one file + fixtures + tests. Nothing else changes.

---

## 4. Sources (v1 set)

| Source | What it gives | Key? |
|---|---|---|
| Wayback Machine (CDX API) | Historical/deleted page captures, by web address | No |
| Common Crawl (index API) | Billions of crawled pages, by URL pattern | No |
| OpenAlex | 250M+ scholarly works, open-access links | Optional (free; raises the daily budget from about 100 searches per network to about 1,000) |
| arXiv | Preprints, full PDFs | No |
| Semantic Scholar | Papers, citations, abstracts | Optional |
| Wikipedia (search API, any language) | Encyclopedic grounding | No |
| SearXNG (self-hosted) | Live web metasearch | No |
| SEC EDGAR (full-text search) | Company filings | No (UA with contact email required) |
| GDELT DOC 2.0 | Global news coverage | No |
| Open Library / Internet Archive texts | Books, scanned texts | No |
| CourtListener | Court opinions, dockets | Optional |
| Hacker News (Algolia) | Technical discussion | No |

**Wikipedia languages:** `wikipedia_langs` lists the language codes to search (default `["en"]`), and `--wiki-lang` replaces it for one search. Each result carries its language code.

**Skipped sources:** a source that can't help with a search, such as Wayback given words instead of an address, is skipped with a reason. A source that fails never hides the results of the others.

**DOI resolver (not a search source):** Unpaywall finds a legal open-access copy of a DOI that another source returned. It needs an email, not a key, and has no `search`.

**Out of v1:** CORE.

**SEC EDGAR access:** SEC rejects clients whose User-Agent has no contact email. The EDGAR source follows SEC's published access rules and refuses to run, with a clear message, when no contact email is configured.

**Bring your own subscription:** sources may accept an optional API key the user already holds for a paid service (config/env only). No source ever handles card details, logins or account creation.

---

## 5. Politeness and safety (non-negotiable)

- `PoliteClient` wraps `httpx.AsyncClient`:
  - robots.txt checked and cached per host for web pages; disallowed paths are skipped, never fetched.
  - If robots.txt itself returns 404, the host has no rules. If it returns 403 or 5xx, or can't be reached, no web page on that host is fetched.
  - robots.txt is parsed with `protego`, which supports wildcards and longest-match rules. A `Crawl-delay` slower than our own limit is honoured for web pages.
  - Documented official API endpoints follow the provider's published API terms and rate limits instead of robots.txt. Each source declares its exact endpoints in code (`api_endpoints`); nothing outside them is exempt. Two sources complete a fixed pattern from settings: SearXNG uses `<searxng_url>/search`, and Wikipedia uses `https://<code>.wikipedia.org/w/api.php` for the chosen language codes, which may contain only letters and hyphens.
  - Token-bucket rate limit per host (default 1 req/s, overridable per source to match published API limits).
  - Retries with exponential backoff + jitter on 429/5xx and connection errors, up to 4 attempts; honours `Retry-After` up to 60 seconds, then fails with a clear error.
  - Web pages at private network addresses are refused, including after a redirect. The client connects to the exact IP address it checked. Declared API endpoints are allowed, so a self-hosted SearXNG works.
  - User-Agent: `KuebikoArchives/<version> (+<repo url>; <contact email from config>)`.
  - On-disk HTTP cache (`hishel`) so repeated research doesn't re-hit archives. Live pages and API responses are reused for 24 hours (configurable), whatever the site's caching headers say. Archive captures at a fixed timestamp are kept permanently.
- No credential handling beyond optional API keys read from env / config, in one `[api_keys]` table keyed by source name. Keys are never logged and never written to the cache.
- Downloaded content is untrusted: no execution, size caps on bodies (default 25 MB), content-type allowlist.
- Content passed to the LLM is wrapped and labelled as untrusted source material (prompt-injection hygiene).

---

## 6. Library (local store)

- SQLite at `~/.kuebiko/library.db` (path configurable).
- Tables: `documents`, `hits`, `projects`, `project_documents`, `chunks`.
- FTS5 virtual table over chunks for keyword search. Chinese and Japanese text has no spaces between words, so each of its characters is indexed as a word.
- Embeddings: optional, `sqlite-vec` + a local model (`fastembed`) — off by default, enabled in config.
- Dedupe on canonical URL + capture timestamp + text hash. Every distinct version of a page is kept.
- `projects` group documents per research question so libraries stay organised.

---

## 7. LLM layer

- `llm.py` defines `LLMProvider` with `complete(system, messages) -> str`.
- Providers: `anthropic` (default model `claude-opus-5-6`, from config), `ollama` (local, free), `none`.
- With `none`, Kuebiko still works: search, fetch, index, and export a source bundle — no synthesis.
- Planner: turns a question into per-source sub-queries. Synth: writes a Markdown report where **every factual sentence has a citation** `[n]` that resolves to a stored Document; reports end with a numbered source list including archive timestamps and DOIs.

---

## 8. Interfaces

### CLI
```
kuebiko research "question" [--sources openalex,wayback] [--since 2015] [--project NAME] [--out report.md]
kuebiko search   "query"    [--source arxiv] [--wiki-lang ja] [--limit 20] [--json]
kuebiko wayback  URL        [--at 2019-06-01] [--list]
kuebiko library  list|show ID|search "terms"|export PROJECT
kuebiko sources              # table of sources, status, key requirements
kuebiko serve-mcp            # start the MCP server (stdio)
kuebiko doctor               # config, connectivity, keys, cache health
kuebiko eval                 # run the golden questions and score them (§10)
```
Rich output by default, `--json` everywhere for scripting.

### MCP server tools
`search_sources`, `search_source`, `fetch_document`, `wayback_snapshots`, `wayback_fetch`, `library_search`, `library_get`, `research` (full pipeline). Tool descriptions are precise; outputs are compact JSON with stable IDs so an agent can fetch details on demand.

---

## 9. Engineering standards

- Tooling: `uv` for env/lock, `ruff` (lint + format), `mypy --strict`, `pytest`, `pytest-asyncio`, `respx` for HTTP mocking, `pre-commit`.
- Coverage gate: 85% on `src/kuebiko` (sources included).
- Tests never touch the network by default. Live tests are opt-in: `pytest -m live`.
- Structured logging via `structlog`; `--verbose` / `KUEBIKO_LOG_LEVEL`.
- Semantic versioning, Conventional Commits, CHANGELOG updated with every user-facing change.
- Docs: mkdocs-material site with Getting Started, Sources, CLI, MCP, Configuration, Architecture, Adding a Source.
- README: badges (CI, coverage, PyPI, license), one-paragraph pitch, 30-second quickstart, demo GIF/asciinema, MCP config snippet for Claude Desktop / Claude Code.

---

## 10. Evaluation

`evals/questions.yaml` holds 10 golden research questions across domains (history of a deleted website, a scientific claim, a company's filings, a court case, a news event). `kuebiko eval` runs them and scores:
- **Citation validity:** every `[n]` resolves to a stored document and its quote appears in that document's text (must be 100%).
  This proves that the quoted text exists in the source. It does not prove that the quote supports the claim; the docs must say so.
- **Source diversity:** distinct sources used per report.
- **Latency and request count** per question.

Results are written to `evals/results/<date>.json` so quality regressions are visible across releases.

## 11. Milestones

| # | Deliverable | Done when |
|---|---|---|
| M0 | Repo skeleton, tooling, CI green, docs scaffold | `uv run pytest` + CI pass on empty core |
| M1 | Models, PoliteClient, extract, Library | Unit tests cover robots, rate limit, retries, PDF + HTML extraction |
| M2 | First 5 sources: Wayback, OpenAlex, arXiv, Wikipedia, SearXNG | Each has fixtures + tests; `kuebiko search` works |
| M3 | Planner + Synth + `kuebiko research` | End-to-end report with resolvable citations; `kuebiko eval` passes at 100% citation validity |
| M4 | MCP server | Works in Claude Code via `claude mcp add`; tools tested |
| M5 | Remaining 7 sources, plus the Unpaywall DOI resolver | Same bar as M2 |
| M6 | Embeddings, projects, export | Optional semantic search works offline |
| M7 | Polish + v0.1.0 release | Docs site live, PyPI release, demo in README |
