from pathlib import Path

import pytest

from kuebiko.errors import ExtractionError
from kuebiko.extract import extract_text

FIXTURES = Path(__file__).parents[1] / "fixtures"
SENTENCE = "Un café près de la forêt, où l'épouvantail observe tout ce qui se passe. "


def test_html_keeps_the_article_and_drops_the_rest() -> None:
    text = extract_text((FIXTURES / "article.html").read_bytes(), "text/html; charset=utf-8")

    assert "He cannot walk, yet he knows everything under heaven" in text
    assert "Sukunabikona" in text
    for noise in ("Site menu", "Copyright footer", "tracking script", "<p>"):
        assert noise not in text


@pytest.mark.parametrize(
    ("encoding", "header", "meta"),
    [
        ("iso-8859-1", "text/html; charset=iso-8859-1", ""),
        ("iso-8859-1", "text/html", '<meta charset="iso-8859-1">'),
        ("utf-8", "text/html; charset=made-up", '<meta charset="utf-8">'),
    ],
    ids=["header", "meta tag", "unknown charset"],
)
def test_html_encodings(encoding: str, header: str, meta: str) -> None:
    html = f"<html><head>{meta}</head><body><article><p>{SENTENCE * 5}</p></article></body></html>"

    assert "près de la forêt" in extract_text(html.encode(encoding), header)


def test_xhtml_with_an_encoding_declaration() -> None:
    html = f'<?xml version="1.0" encoding="utf-8"?><html><body><p>{SENTENCE * 5}</p></body></html>'

    text = extract_text(html.encode(), "application/xhtml+xml; charset=utf-8")

    assert "près de la forêt" in text


def test_pdf_reads_every_page() -> None:
    text = extract_text((FIXTURES / "two_pages.pdf").read_bytes(), "application/pdf")

    assert text == "Text on the first page\nIts second line\n\nText on the second page"


@pytest.mark.parametrize("content_type", ["text/plain", "application/json", "text/xml"])
def test_plain_formats_are_decoded_as_they_are(content_type: str) -> None:
    assert extract_text('{"a": "é"}'.encode(), content_type) == '{"a": "é"}'


def test_plain_text_uses_the_declared_charset() -> None:
    assert extract_text("é".encode("cp1252"), 'text/plain; charset="windows-1252"') == "é"


@pytest.mark.parametrize(
    ("body", "content_type", "message"),
    [
        (b"not a pdf", "application/pdf", "damaged or password-protected"),
        ((FIXTURES / "no_text.pdf").read_bytes(), "application/pdf", "No text .* scanned"),
        (b"<html><body></body></html>", "text/html", "No text"),
        (b"", "text/html", "No text"),
        (b" \n ", "text/plain", "No text"),
        (b"PK", "application/zip", "application/zip"),
    ],
    ids=["broken pdf", "pdf without text", "empty html", "no html", "blank text", "zip"],
)
def test_unusable_content_is_a_clear_error(body: bytes, content_type: str, message: str) -> None:
    with pytest.raises(ExtractionError, match=message):
        extract_text(body, content_type)


def test_the_html_reader_logs_nothing_of_its_own(caplog: pytest.LogCaptureFixture) -> None:
    """Its messages would reach the user's terminal beside Kuebiko's own error."""
    with pytest.raises(ExtractionError):
        extract_text(b"<p></p>", "text/html")

    assert caplog.records == []
