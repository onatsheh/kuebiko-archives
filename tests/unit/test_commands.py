"""The commands from the outside: arguments in, output, exit codes and saved files out."""

import io
import json
import re
from pathlib import Path

import pytest
from click.testing import Result
from fakes import Clock, Web, recorded, sent
from typer.testing import CliRunner

from kuebiko.cli import app
from kuebiko.library import Library

JSON = {"content-type": "application/json"}
CDX = ("web.archive.org", "/cdx/search/cdx")
CAPTURE = "/web/20100601233314id_/http://example.com/"


@pytest.fixture(autouse=True)
def home(web: Web, clock: Clock, config_file: Path, tmp_path: Path) -> Path:
    config_file.write_text(
        f"library_path = '{tmp_path / 'library.db'}'\ncache_dir = '{tmp_path / 'cache'}'\n"
    )
    return tmp_path


def run(*args: str) -> Result:
    result = CliRunner().invoke(app, args)
    assert result.exception is None or isinstance(result.exception, SystemExit)
    return result


def plain(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


def serve_words(web: Web) -> None:
    web.page("api.openalex.org", "/works", **recorded("openalex/search.json"))
    web.page("export.arxiv.org", "/api/query", **recorded("arxiv/search.xml"))
    web.page("en.wikipedia.org", "/w/api.php", **recorded("wikipedia/en.json"))
    web.page("ja.wikipedia.org", "/w/api.php", **recorded("wikipedia/ja.json"))


# --- search


def test_search_asks_every_source_and_explains_the_skipped_ones(web: Web) -> None:
    serve_words(web)

    result = run("search", "kyoto protocol")

    output = plain(result.stdout)
    assert result.exit_code == 0
    assert "Global Weisfeiler-Lehman Graph Kernels" in output
    assert "arxiv · 2017-03-07" in output
    assert "https://en.wikipedia.org/wiki/Kyoto_Protocol" in output
    assert "wikipedia (en)" in output
    assert "http://hdl.handle.net/10234/162739" in output
    assert "wayback: skipped, it needs a web address" in result.stderr
    assert "searxng: skipped, set searxng_url" in result.stderr


def test_search_one_source_as_json(web: Web) -> None:
    serve_words(web)

    result = run("search", "x", "--source", "wikipedia", "--wiki-lang", "JA", "--json")

    first, second = json.loads(result.stdout)
    assert first["title"] == "京都議定書"
    assert (first["source"], first["language"]) == ("wikipedia", "ja")
    assert second["language"] == "ja"
    assert result.stderr == ""


def test_the_flag_replaces_the_configured_languages(web: Web, config_file: Path) -> None:
    serve_words(web)
    config_file.write_text(config_file.read_text() + 'wikipedia_langs = ["en"]\n')

    configured = json.loads(run("search", "x", "--source", "wikipedia", "--json").stdout)
    both = run("search", "x", "--source=wikipedia", "--wiki-lang=ja", "--wiki-lang=en", "--json")

    assert {hit["language"] for hit in configured} == {"en"}
    assert [hit["language"] for hit in json.loads(both.stdout)] == ["ja", "en", "ja", "en"]


def test_limit_counts_all_sources_together(web: Web) -> None:
    serve_words(web)

    hits = json.loads(run("search", "x", "--limit", "3", "--json").stdout)

    assert [hit["source"] for hit in hits] == ["arxiv", "openalex", "wikipedia"]


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["search", "x", "--source", "nope"], "arxiv, openalex, searxng, wayback, wikipedia"),
        (["search", "x", "--limit", "0"], "greater than or equal to 1"),
        (["search", " "], "Type something to search for"),
        (["search", "x", "--source", "arxiv", "--wiki-lang", "ja"], "only works with wikipedia"),
        (["wayback", "kyoto protocol"], "needs a web address"),
        (["wayback", "example.com", "--list", "--at", "2010-06-01"], "Use --at or --list"),
        (["wayback", "example.com", "--at", "June"], "does not match the format"),
    ],
)
def test_wrong_arguments_are_usage_errors(args: list[str], message: str) -> None:
    result = run(*args)

    assert result.exit_code == 2
    # Rich wraps the message inside a box.
    assert message in " ".join(plain(result.stderr).replace("│", " ").split())


def test_a_bad_language_code_is_one_readable_error() -> None:
    result = run("search", "x", "--wiki-lang", "evil.com/x")

    assert result.exit_code == 1
    assert "not a Wikipedia language code" in result.stderr


def test_search_fails_only_when_every_source_does(web: Web) -> None:
    serve_words(web)
    web.page("export.arxiv.org", "/api/query", status_code=404)

    alone = run("search", "x", "--source", "arxiv")
    together = run("search", "x", "--source", "arxiv", "--source", "openalex")

    assert (alone.exit_code, together.exit_code) == (1, 0)
    assert "arxiv: " in together.stderr
    assert "HTTP status 404" in together.stderr


def test_no_results_is_said_and_is_not_a_failure(web: Web) -> None:
    web.page("export.arxiv.org", "/api/query", **recorded("arxiv/empty.xml"))

    shown = run("search", "x", "--source", "arxiv")
    as_json = run("search", "x", "--source", "arxiv", "--json")

    assert (shown.exit_code, shown.stdout) == (0, "")
    assert "No results." in shown.stderr
    assert json.loads(as_json.stdout) == []


def test_titles_cannot_control_the_terminal(web: Web) -> None:
    title = r"\u001b]0;owned\u0007\u009b31mRed \u202e[bold]text[/bold]\nnext"
    body = f'{{"query": {{"search": [{{"title": "{title}", "snippet": "a\\u001b[2Jb"}}]}}}}'
    web.page("en.wikipedia.org", "/w/api.php", content=body.encode(), headers=JSON)

    shown = plain(run("search", "x", "--source", "wikipedia").stdout)
    raw = run("search", "x", "--source", "wikipedia", "--json").stdout

    assert "]0;owned31mRed [bold]text[/bold] next" in shown
    for output in (shown, raw):
        assert not re.search(r"[\x00-\x09\x0b-\x1f\x7f-\x9f\u202e]", output)
    assert json.loads(raw)[0]["title"].startswith("\x1b]0;owned\x07\x9b31mRed \u202e")


def test_chinese_text_can_go_to_a_file_on_windows(
    web: Web, monkeypatch: pytest.MonkeyPatch
) -> None:
    serve_words(web)
    file = io.BytesIO()
    stdout = io.TextIOWrapper(file, encoding="cp1252")
    monkeypatch.setattr("sys.stdout", stdout)

    app(["search", "x", "--source=wikipedia", "--wiki-lang=ja"], standalone_mode=False)

    stdout.flush()
    assert "京都議定書" in file.getvalue().decode("utf-8")


# --- wayback


def serve_capture(web: Web, text: str = "The old page.") -> None:
    web.page(*CDX, **recorded("wayback/closest.json"))
    web.page(CDX[0], CAPTURE, text=f"<html><p>{text}</p></html>")


def test_wayback_shows_the_closest_version_and_saves_it(web: Web, home: Path) -> None:
    serve_capture(web)

    result = run("wayback", "example.com", "--at", "2010-06-01")

    assert result.exit_code == 0
    assert result.stdout == "The old page.\n"
    assert "Saved on 2010-06-01" in result.stderr
    assert "https://web.archive.org/web/20100601233314/http://example.com/" in result.stderr
    with Library(home / "library.db") as library:
        [match] = library.search("old page")
        document = library.get(match.doc_id)
    assert document is not None
    assert document.hit.source == "wayback"


def test_wayback_without_a_date_shows_the_newest_version(web: Web) -> None:
    serve_capture(web)

    result = run("wayback", "example.com", "--json")

    assert sent(web.router.routes[-2])["limit"] == "-1"
    assert json.loads(result.stdout)["text"] == "The old page."


def test_wayback_list(web: Web, home: Path) -> None:
    web.page(*CDX, **recorded("wayback/captures.json"))

    result = run("wayback", "example.com", "--list")

    assert result.stdout.splitlines() == [
        "2026-12-29 20:19  https://web.archive.org/web/20261229201936/http://example.com/",
        "2026-12-24 08:39  https://web.archive.org/web/20261224083916/http://example.com/",
        "2026-12-24 03:10  https://web.archive.org/web/20261224031043/http://example.com/",
    ]
    assert not (home / "library.db").exists()
    assert len(json.loads(run("wayback", "example.com", "--list", "--json").stdout)) == 3


@pytest.mark.parametrize("extra", [[], ["--list"], ["--at", "2010-06-01"]])
def test_wayback_says_when_nothing_was_saved(web: Web, extra: list[str]) -> None:
    web.page(*CDX, text="[]", headers=JSON)

    result = run("wayback", "example.com", *extra)

    assert (result.exit_code, result.stdout) == (1, "")
    assert "has no saved copy of example.com" in result.stderr


def test_unreadable_page_is_one_clean_error(web: Web) -> None:
    serve_capture(web, text="")

    result = run("wayback", "example.com")

    assert result.exit_code == 1
    assert "No text was found" in result.stderr
    assert result.stderr.count("\n") == 1


# --- sources


def test_sources_lists_what_is_ready(config_file: Path, home: Path) -> None:
    config_file.write_text(config_file.read_text() + '[api_keys]\nopenalex = "s3cret"\n')

    rows = {row["name"]: row for row in json.loads(run("sources", "--json").stdout)}
    table = plain(run("sources").stdout)

    assert rows["openalex"]["key"] == "optional, set"
    assert rows["arxiv"]["key"] == "not needed"
    assert rows["arxiv"]["status"] == "ready"
    assert rows["searxng"]["status"].startswith("set searxng_url")
    assert "Preprints" in table
    assert "s3cret" not in table
    assert not (home / "cache").exists()


# --- logging


def test_verbose_logs_requests_but_never_the_key(web: Web, config_file: Path) -> None:
    serve_words(web)
    config_file.write_text(config_file.read_text() + '[api_keys]\nopenalex = "s3cret"\n')

    quiet = run("search", "x", "--source", "openalex")
    loud = run("--verbose", "search", "y", "--source", "openalex", "--json")

    assert quiet.stderr == ""
    assert "https://api.openalex.org/works?search=y" in plain(loud.stderr)
    assert "s3cret" not in loud.output
    assert json.loads(loud.stdout)


def test_log_level_setting_and_retries(
    web: Web, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    web.page("export.arxiv.org", "/api/query", status_code=503)

    warned = run("search", "x", "--source", "arxiv")
    monkeypatch.setenv("KUEBIKO_LOG_LEVEL", "error")
    silenced = run("search", "x", "--source", "arxiv")

    assert "retrying" in warned.stderr
    assert "retrying" not in silenced.stderr
    assert "arxiv: export.arxiv.org answered with HTTP status 503" in silenced.stderr
