"""Turn a downloaded page or file into plain text."""

import logging
import warnings
from email.message import Message

from pypdfium2 import PdfDocument, PdfiumError  # type: ignore[import-untyped]

from kuebiko.errors import ExtractionError

# Every failure becomes an ExtractionError, so its own messages would only repeat it.
logging.getLogger("trafilatura").setLevel(logging.CRITICAL + 1)

_PLAIN_TYPES = frozenset(
    {
        "application/atom+xml",
        "application/json",
        "application/rss+xml",
        "application/x-ndjson",
        "application/xml",
        "text/plain",
        "text/xml",
    }
)


def extract_text(body: bytes, content_type: str) -> str:
    """Return the readable text, or raise ``ExtractionError`` if there is none.

    PDFium is not thread-safe, so never call this from two threads at once.
    """
    header = Message()
    header["content-type"] = content_type
    kind, charset = header.get_content_type(), header.get_content_charset()
    if kind in {"text/html", "application/xhtml+xml"}:
        text = _from_html(body, charset)
    elif kind == "application/pdf":
        text = _from_pdf(body)
    elif kind in _PLAIN_TYPES:
        text = _decode(body, charset) or body.decode("utf-8-sig", "replace")
    else:
        raise ExtractionError(
            f"Kuebiko can't read {kind}. It reads HTML, PDF, plain text, JSON and XML."
        )
    if not text.strip():
        hint = " It may be a scanned document." if kind == "application/pdf" else ""
        raise ExtractionError(f"No text was found in this {kind} content.{hint}")
    return text


def _decode(body: bytes, charset: str | None) -> str | None:
    try:
        return body.decode(charset, "replace") if charset else None
    except LookupError:
        return None


def _from_html(body: bytes, charset: str | None) -> str:
    # Loading this takes seconds on some computers, and most commands never need it.
    with warnings.catch_warnings():
        # Its download code, which Kuebiko never uses, warns that a proxy package is missing.
        warnings.filterwarnings("ignore", message="SOCKS support")
        import trafilatura

    # Without a usable charset, trafilatura detects one from the bytes.
    return trafilatura.extract(_decode(body, charset) or body) or ""


def _from_pdf(body: bytes) -> str:
    try:
        with PdfDocument(body) as pdf:
            pages = [page.get_textpage().get_text_range() for page in pdf]
    except PdfiumError:
        raise ExtractionError(
            "This PDF could not be opened. It may be damaged or password-protected."
        ) from None
    return "\n\n".join("\n".join(page.splitlines()) for page in pages)
