# Sources

## Available now

| Source | Name | What it gives | Key? | Rate used |
|---|---|---|---|---|
| [arXiv](https://info.arxiv.org/help/api/index.html) | `arxiv` | Preprints with full PDFs | No | 1 request every 3 seconds, as [its terms](https://info.arxiv.org/help/api/tou.html) ask |
| [OpenAlex](https://developers.openalex.org) | `openalex` | Scholarly works and open-access links | Optional | 1 per second |
| [SearXNG](https://docs.searxng.org) (self-hosted) | `searxng` | Live web search | No | 1 per second |
| [Wayback Machine](https://web.archive.org) | `wayback` | Old and deleted versions of web pages | No | 24 per minute |
| [Wikipedia](https://www.mediawiki.org/wiki/API:Search) | `wikipedia` | Encyclopedia articles in any language | No | 1 per second |

"1 per second" is the default, which you can change with `requests_per_second`.

**arXiv** finds papers that contain every word you type.

**OpenAlex** works without a key, for about 100 searches a day shared by everyone on your network. A free key raises that to about 1,000. Each result links to a free copy when OpenAlex knows one.

**SearXNG** runs on your own computer or server. To use it:

1. [Install SearXNG](https://docs.searxng.org/admin/installation.html).
2. In its `settings.yml`, add `json` to the list under `search.formats`.
3. Set `searxng_url` in your [Kuebiko settings](configuration.md).

!!! warning
    The SearXNG source follows SearXNG's documentation and source code. It has not yet been tested against a running server.

**Wayback Machine** looks up web addresses, not words, so an ordinary search skips it. Use [`kuebiko wayback`](cli.md#wayback) to open an old page.

**Wikipedia** searches English unless you [choose other languages](cli.md#wikipedia-languages).

## Planned

| Source | What it gives | Key? | Milestone |
|---|---|---|---|
| Common Crawl | Crawled web pages, by URL pattern | No | M5 |
| Semantic Scholar | Papers, citations and abstracts | Optional | M5 |
| SEC EDGAR | US company filings | No, but a contact email is required | M5 |
| GDELT DOC 2.0 | Global news coverage | No | M5 |
| Open Library and Internet Archive texts | Books and scanned texts | No | M5 |
| CourtListener | US court opinions and dockets | Optional | M5 |
| Hacker News | Technical discussion | No | M5 |

**Unpaywall** (M5) is not a search source. When another source returns a paper's DOI, Unpaywall finds a legal open-access copy. It needs an email address, not a key.

## Access rules

- For web pages, Kuebiko follows robots.txt. If robots.txt returns 404, the host has no rules. If it returns 403 or a server error, or can't be reached, Kuebiko fetches no web page from that host.
- Kuebiko waits at least one second between requests to a host, or longer if its robots.txt asks for that.
- For documented official API endpoints, Kuebiko follows the provider's API terms and rate limits instead. Each source lists its exact endpoints in code, and nothing else is exempt.
- Kuebiko does not open web pages on private networks. A declared API endpoint may be local, so you can run SearXNG on your own computer.
- Kuebiko never bypasses a login, paywall or CAPTCHA. A paid service is used only through an API key you already have.
