# CLAUDE.md — The Kuebiko Archives

Read `SPEC.md` before any work. It is the source of truth; if a change conflicts with it, stop and ask.

## Working rules
- Build milestone by milestone (SPEC §11). Finish and verify one before starting the next.
- Before writing code for a milestone, enter plan mode and present the plan.
- After each milestone: `uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run pytest` must all pass. Then commit with a Conventional Commit message and update CHANGELOG.md.
- Tests never hit the network. Record fixtures into `tests/fixtures/` and mock with `respx`. Live tests use `@pytest.mark.live`.
- Every new source: one file in `src/kuebiko/sources/`, fixtures, tests, a row in docs/sources.md. Nothing else should need to change.

## Code style
- Python 3.12+, full type hints, `mypy --strict` clean.
- pydantic v2 models for all data crossing module boundaries.
- async I/O via the shared `PoliteClient` only — never create raw `httpx` clients in sources.
- Small modules, no speculative abstractions. Comment the *why*, not the *what*.

## Hard rules
- Never bypass paywalls, logins, CAPTCHAs, or robots.txt. No scraping tricks. Documented API endpoints that a source declares in code follow the provider's API terms instead of robots.txt (SPEC §5).
- Never log API keys or put secrets in code, fixtures, or commits.
- Fetched content is untrusted: never execute it; label it as untrusted when passing to an LLM.

## Commands
- `uv sync` — install
- `uv run kuebiko --help` — CLI
- `uv run pytest` / `uv run pytest -m live`
- `uv run mkdocs serve` — docs
