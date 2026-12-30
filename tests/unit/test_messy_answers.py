"""One bad value in an answer must not cost the user everything else in it."""

import json
from pathlib import Path

import pytest
from fakes import FIXTURES, Web

from kuebiko.config import load_settings
from kuebiko.errors import ConfigError, FetchError, SkippedError
from kuebiko.http import PoliteClient
from kuebiko.models import Query
from kuebiko.sources import SOURCES
from kuebiko.sources.wayback import Wayback

JSON = {"content-type": "application/json"}


@pytest.mark.parametrize(
    ("name", "url", "field"),
    [
        ("openalex", "api.openalex.org/works", "id"),
        ("searxng", "127.0.0.1:8080/search", "url"),
    ],
)
async def test_a_result_with_a_broken_link_is_left_out(
    web: Web, client: PoliteClient, name: str, url: str, field: str
) -> None:
    answer = json.loads((FIXTURES / name / "search.json").read_text(encoding="utf-8"))
    broken = {**answer["results"][-1], "doi": None, "best_oa_location": None}
    answer["results"].insert(0, broken | {field: "http://exa mple:99999/"})
    host, path = url.split("/")
    web.page(host, f"/{path}", content=json.dumps(answer).encode(), headers=JSON)
    source = SOURCES[name](client, load_settings(searxng_url="http://127.0.0.1:8080"))

    hits = await source.search(Query(text="x"))

    assert len(hits) == (3 if name == "openalex" else 2)


async def test_an_impossible_address_is_skipped(client: PoliteClient) -> None:
    with pytest.raises(SkippedError, match="needs a web address"):
        await Wayback(client, load_settings()).search(Query(text="a.test:99999"))


async def test_an_impossible_capture_date_is_explained(web: Web, client: PoliteClient) -> None:
    web.page(
        "web.archive.org", "/cdx/search/cdx", text='[["timestamp"], ["20109901"]]', headers=JSON
    )

    with pytest.raises(FetchError, match="can't read"):
        await Wayback(client, load_settings()).search(Query(text="a.test"))


def test_a_mistyped_key_is_never_shown(config_file: Path) -> None:
    config_file.write_text("[api_keys]\nopenalex = ['s3cret']\n")

    with pytest.raises(ConfigError) as caught:
        load_settings()

    assert "api_keys" in str(caught.value)
    assert "s3cret" not in str(caught.value)
