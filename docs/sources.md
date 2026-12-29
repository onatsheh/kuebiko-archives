# Sources

!!! note "Planned"
    No source is available yet. The table shows the milestone that adds each one.

| Source | What it gives | Key? | Milestone |
|---|---|---|---|
| Wayback Machine | Old and deleted versions of web pages | No | M2 |
| OpenAlex | Scholarly works and open-access links | Optional | M2 |
| arXiv | Preprints with full PDFs | No | M2 |
| Wikipedia | Encyclopedia articles | No | M2 |
| SearXNG (self-hosted) | Live web search | No | M2 |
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
