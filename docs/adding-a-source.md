# Adding a source

!!! note "Opens in M2"
    The HTTP client is ready, but the base class this guide relies on arrives in M2, so you can't build a source yet. You can [propose one](https://github.com/onatsheh/kuebiko-archives/issues/new?template=new-source.yml) today. The example shows the planned interface, and names may change until M2.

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
@register
class ExampleArchive(BaseSource):
    name = "example"
    description = "Digitised newspapers from the Example Archive."
    requires_key = False
    api_endpoints = ("https://api.example.org/v1/search",)

    async def search(self, query: Query) -> list[Hit]:
        """Call the API through the shared client and map each result to a Hit."""
```

- `api_endpoints` lists the exact documented API URLs you call. Only these follow the provider's API terms instead of robots.txt, so never list a general web address.
- Make every request through the shared `PoliteClient`. Never create an `httpx` client yourself.
- `fetch` has a default that downloads a result and extracts its text. Override it only if the archive needs something different.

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
