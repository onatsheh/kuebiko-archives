# Adding a source

A source searches one archive and returns results in Kuebiko's shared format. Each one needs a source file, recorded responses, tests, and a row in the docs. No other code changes.

## Before you start

Read the provider's own API documentation and check that:

- it has an official, documented API or public pages that robots.txt allows
- its terms allow automated use
- you know its rate limit, and whether it needs a key

If access would mean getting around a login, paywall or CAPTCHA, the source can't be added.

## 1. Write the source

Create `src/kuebiko/sources/<name>.py`:

```python
from pydantic import BaseModel, HttpUrl

from kuebiko.models import Hit, Query
from kuebiko.sources.base import BaseSource, register


class _Article(BaseModel):
    url: HttpUrl
    title: str
    summary: str | None = None


class _Answer(BaseModel):
    articles: list[_Article]


@register
class ExampleArchive(BaseSource):
    name = "example"
    description = "Digitised newspapers"
    api_endpoints = ("https://api.example.org/v1/search",)

    async def search(self, query: Query) -> list[Hit]:
        body = await self._call({"q": query.text, "limit": str(query.limit)})
        return [
            Hit(source=self.name, url=article.url, title=article.title, snippet=article.summary)
            for article in self._parse(_Answer, body).articles
        ]
```

Kuebiko finds the file by itself. The base class does the rest:

- `api_endpoints` lists the exact documented API URLs you call. Only these follow the provider's API terms instead of robots.txt, so never list a general web address.
- `_call` requests the first endpoint through the shared `PoliteClient`. Never create an `httpx` client yourself.
- `_parse` checks the JSON against your model and reports a clear error if it doesn't fit.
- `fetch` downloads a result and extracts its text. Override it only if the archive needs something different.

Set these only if the archive needs them:

| Attribute | When to set it |
|---|---|
| `requests_per_second` | The API publishes its own rate limit |
| `key_param` | The API takes a key in this URL parameter. The user puts the key under `[api_keys]` with your source's name |
| `requires_key` | The API doesn't work without a key |

If the source can't help with a search, raise `SkippedError` with the reason.

## 2. Record responses

Save a few real API responses in `tests/fixtures/<name>/`. Keep them small, and remove keys, email addresses and other personal data.

## 3. Write tests

Add `tests/unit/test_<name>.py` and replay the recorded responses with `respx`, so the tests never use the network. Cover at least:

- a normal search, with every field mapped correctly
- a search with no results
- missing optional fields, such as a date or DOI
- an error response from the provider

You can also add one real request marked `@pytest.mark.live`. It runs only with `uv run pytest -m live`.

## 4. Update the docs

Add a row to the table in `docs/sources.md` and a line to `CHANGELOG.md`.

## 5. Check and submit

Run the checks in [CONTRIBUTING.md](https://github.com/onatsheh/kuebiko-archives/blob/main/CONTRIBUTING.md#check-your-change), then open a pull request that links to the provider's API documentation and terms.
