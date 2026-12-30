# Changelog

All notable changes to this project are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Installable `kuebiko` package with `--version` and `--help`.
- Documentation site covering the planned design.
- Settings from `~/.kuebiko/config.toml` and `KUEBIKO_*` environment variables.
- Polite HTTP client that follows robots.txt, limits its rate per host, retries, caches responses and refuses private network addresses.
- Text extraction from HTML, PDF and plain text formats.
- Local SQLite library with full-text search, including Chinese and Japanese. It keeps every version of a page.
- `kuebiko search`, with arXiv, OpenAlex, SearXNG, Wayback Machine and Wikipedia as sources.
- Wikipedia search in any of its languages, with the `wikipedia_langs` setting and `--wiki-lang`.
- `kuebiko wayback`, which lists old versions of a page, or shows one and saves it.
- `kuebiko sources`, which lists each source and whether it is ready.
- `--verbose` and the `log_level` setting, which show each request.

[Unreleased]: https://github.com/onatsheh/kuebiko-archives/commits/main
