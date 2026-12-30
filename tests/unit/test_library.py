import contextlib
import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import HttpUrl

from kuebiko.errors import LibraryError
from kuebiko.library import Library
from kuebiko.models import Document, Hit

NOW = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)


def make_document(
    text: str = "The scarecrow knows everything.",
    *,
    url: str = "https://example.org/a",
    title: str = "A title",
    source: str = "wayback",
) -> Document:
    hit = Hit(source=source, url=HttpUrl(url), title=title, archived_at=NOW, doi="10.1/x")
    return Document.create(hit=hit, text=text, content_type="text/html", fetched_at=NOW)


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "new folder" / "library.db"


@pytest.fixture
def library(path: Path) -> Iterator[Library]:
    with Library(path) as library:
        yield library


def test_documents_survive_reopening(path: Path) -> None:
    document = make_document()
    with Library(path) as library:
        library.add(document)

    with Library(path) as library:
        assert library.get(document.id) == document
        assert [match.doc_id for match in library.search("scarecrow")] == [document.id]


def test_unknown_document_is_none(library: Library) -> None:
    assert library.get("missing") is None
    assert library.hits("missing") == []


def test_same_document_is_stored_once(library: Library, path: Path) -> None:
    library.add(make_document())
    library.add(make_document())

    with contextlib.closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT count(*) FROM chunks").fetchone() == (1,)

    assert len(library.search("scarecrow")) == 1
    assert len(library.hits(make_document().id)) == 1


def test_changed_page_keeps_both_versions(library: Library) -> None:
    old, new = make_document("The old scarecrow."), make_document("The new scarecrow.")
    library.add(old)
    library.add(new)

    assert library.get(old.id) == old
    assert library.get(new.id) == new
    assert {match.doc_id for match in library.search("scarecrow")} == {old.id, new.id}


def test_two_sources_can_find_one_document(library: Library) -> None:
    first, second = make_document(source="openalex"), make_document(source="arxiv")
    assert first.id == second.id
    library.add(first)
    library.add(second)

    assert [hit.source for hit in library.hits(first.id)] == ["openalex", "arxiv"]
    assert library.get(first.id) == first


def test_search_returns_what_a_reader_needs(library: Library) -> None:
    document = make_document("Filler words here.\n" * 200 + "The rare toad spoke.")
    library.add(document)

    [match] = library.search("toad")

    assert match.doc_id == document.id
    assert match.title == "A title"
    assert str(match.url) == "https://example.org/a"
    assert "rare toad spoke" in match.snippet
    assert len(match.snippet) < 500


def test_search_ranks_better_matches_first_and_respects_the_limit(library: Library) -> None:
    weak = make_document("One toad among very many other words. " + "Filler text. " * 40)
    strong = make_document("Toad, toad, toad.")
    library.add(weak)
    library.add(strong)

    matches = library.search("toad")

    assert [match.doc_id for match in matches] == [strong.id, weak.id]
    assert matches[0].score > matches[1].score
    assert [match.doc_id for match in library.search("toad", limit=1)] == [strong.id]


def test_document_with_many_matching_chunks_appears_once(library: Library) -> None:
    library.add(make_document("A toad in a long paragraph. " * 500))

    assert len(library.search("toad")) == 1


def test_search_ignores_case_accents_and_word_endings(library: Library) -> None:
    library.add(make_document("Les Forêts. Many scarecrows were watching."))

    for query in ("foret", "FORÊTS", "scarecrow", "watched"):
        assert library.search(query), query


@pytest.mark.parametrize(
    "query",
    ['"', '"foo-bar', "foo AND", "NEAR(", "text:", "a*", "^x", "(", "-", "\0", "'; DROP TABLE x"],
)
def test_odd_search_input_is_not_an_error(library: Library, query: str) -> None:
    library.add(make_document())

    assert library.search(query) == []


@pytest.mark.parametrize("query", ["", "   "])
def test_empty_search_finds_nothing(library: Library, query: str) -> None:
    library.add(make_document())

    assert library.search(query) == []


def test_punctuation_beside_words_does_not_hide_matches(library: Library) -> None:
    library.add(make_document())

    assert library.search('"scarecrow" - everything?')


def test_very_long_lines_are_searchable_to_the_end(library: Library) -> None:
    library.add(make_document("word " * 5000 + "finale " + "x" * 3000))

    assert library.search("finale")


def test_file_from_a_newer_version_is_refused(path: Path) -> None:
    Library(path).close()
    with sqlite3.connect(path) as db:
        db.execute("PRAGMA user_version = 99")
    db.close()

    with pytest.raises(LibraryError, match="newer version of Kuebiko"):
        Library(path)
    path.unlink()  # Windows refuses this if the failed library left the file open.


def test_file_that_is_not_a_library_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "notes.txt"
    path.write_text("just some notes, long enough to be read as a file header " * 20)

    with pytest.raises(LibraryError, match=r"notes\.txt"):
        Library(path)
    assert path.read_text().startswith("just some notes")


CHINESE = "京都大学的研究人员发现了新的材料。"
JAPANESE = "佐々木氏はスーパーコンピューターで材料を研究した。"


@pytest.mark.parametrize(
    ("query", "found"),
    [
        ("研究", {CHINESE, JAPANESE}),
        ("京都大学", {CHINESE}),
        ("佐々木", {JAPANESE}),
        ("コンピューター", {JAPANESE}),
        ("材料 研究", {CHINESE, JAPANESE}),
        ("京大", set()),  # Both characters are there, but not next to each other.
    ],
)
def test_chinese_and_japanese_words_are_found(
    library: Library, query: str, found: set[str]
) -> None:
    for text in (CHINESE, JAPANESE):
        library.add(make_document(text))

    assert {match.snippet for match in library.search(query)} == found


def test_chinese_words_are_found_beside_english(library: Library) -> None:
    text = "Kyoto大学 studies 材料science."
    library.add(make_document(text))

    for query in ("Kyoto", "大学", "材料", "science", "Kyoto大学"):
        assert [match.snippet for match in library.search(query)] == [text]


def test_long_chinese_text_has_a_clean_snippet(library: Library) -> None:
    text = "天地玄黄宇宙洪荒" * 30 + "研究" + "日月盈昃辰宿列张" * 30
    library.add(make_document(text))

    [match] = library.search("研究")

    assert "研究" in match.snippet
    assert match.snippet.strip("…") in text
