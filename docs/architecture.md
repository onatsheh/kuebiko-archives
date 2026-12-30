# Architecture

!!! note "Partly built"
    The PoliteClient, Extractor, Library and first five Sources work today. The Planner and Synthesizer are planned for M3.

```text
question
   │
   ▼
Planner ──▶ Fan-out ──▶ Sources ──▶ PoliteClient ──▶ Extractor ──▶ Library
(optional LLM)                                                        │
                                                                      ▼
                                            Cited report ◀── Synthesizer (LLM)
```

The CLI and the MCP server are thin layers over this one pipeline.

| Part | Job | Milestone |
|---|---|---|
| PoliteClient | Makes every web request. Applies robots.txt, rate limits, retries and caching | M1 |
| Extractor | Turns HTML and PDF files into text | M1 |
| Library | Stores documents in SQLite with full-text search | M1 |
| Sources | Search one archive each and return results in a shared format | M2, M5 |
| Planner | Splits a question into searches for each source | M3 |
| Synthesizer | Writes the report and its citations | M3 |

## Design rules

- **One way out to the network.** Sources never create their own HTTP client, so none can skip the politeness rules.
- **Sources are independent.** Adding one does not change the rest of the code.
- **Sources fail alone.** They run at the same time, and an error or a slow answer from one never hides the results of the others.
- **API keys stay out of storage.** They are added after the cache, which writes URLs and headers to disk.
- **Fetched content is untrusted.** It is never executed, its size and type are limited, and it is labelled as untrusted before an LLM sees it.
- **Citations point to stored text.** If a page changes, the library keeps both versions, so you can always check an old quote.

The [specification](https://github.com/onatsheh/kuebiko-archives/blob/main/SPEC.md) has the full data models and rules.
