"""The local research library: every stored document, searchable offline."""

import sqlite3
from collections.abc import Iterator
from pathlib import Path
from textwrap import wrap
from typing import Self

from kuebiko.errors import LibraryError
from kuebiko.models import Document, Hit, LibraryMatch

SCHEMA_VERSION = 1
CHUNK_CHARS = 1000

_SCHEMA = f"""
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    text TEXT NOT NULL,
    content_type TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);
-- One document can be found by several sources; the oldest hit is the document's own.
CREATE TABLE IF NOT EXISTS hits (
    id INTEGER PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES documents (id),
    source TEXT NOT NULL,
    data TEXT NOT NULL,
    UNIQUE (doc_id, source)
);
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES documents (id),
    text TEXT NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5 (
    text, content='chunks', content_rowid='id', tokenize='porter unicode61 remove_diacritics 2'
);
PRAGMA user_version = {SCHEMA_VERSION};
COMMIT;
"""

_SEARCH = """
WITH matches AS MATERIALIZED (
    SELECT rowid, rank, snippet(chunks_fts, 0, '', '', '…', 40) AS snippet
    FROM chunks_fts WHERE chunks_fts MATCH ?
)
-- SQLite takes the other columns from the row that has the lowest (best) rank.
SELECT chunks.doc_id, matches.snippet, min(matches.rank) AS best,
    (SELECT data FROM hits WHERE hits.doc_id = chunks.doc_id ORDER BY id LIMIT 1) AS hit
FROM matches JOIN chunks ON chunks.id = matches.rowid
GROUP BY chunks.doc_id ORDER BY best LIMIT ?
"""


class Library:
    def __init__(self, path: Path) -> None:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            self._db = sqlite3.connect(path)
        except (OSError, sqlite3.Error) as error:
            raise LibraryError(f"The library at {path} could not be opened: {error}.") from error
        try:
            self._prepare(path)
        except sqlite3.Error as error:
            self._db.close()
            raise LibraryError(
                f"{path} could not be used as a library: {error}. "
                "Check library_path in your settings."
            ) from error
        except LibraryError:
            self._db.close()
            raise

    def _prepare(self, path: Path) -> None:
        [version] = self._db.execute("PRAGMA user_version").fetchone()
        if version > SCHEMA_VERSION:
            raise LibraryError(
                f"The library at {path} was made by a newer version of Kuebiko. Update Kuebiko."
            )
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.execute("PRAGMA journal_mode = WAL")
        if version < SCHEMA_VERSION:
            self._db.executescript(_SCHEMA)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._db.close()

    def add(self, document: Document) -> None:
        """Store a document. Storing it again only records a hit from a new source."""
        with self._db:
            added = self._db.execute(
                "INSERT OR IGNORE INTO documents VALUES (?, ?, ?, ?)",
                (
                    document.id,
                    document.text,
                    document.content_type,
                    document.fetched_at.isoformat(),
                ),
            ).rowcount
            self._db.execute(
                "INSERT OR IGNORE INTO hits (doc_id, source, data) VALUES (?, ?, ?)",
                (document.id, document.hit.source, document.hit.model_dump_json()),
            )
            for chunk in _chunks(document.text) if added else ():
                row = self._db.execute(
                    "INSERT INTO chunks (doc_id, text) VALUES (?, ?)", (document.id, chunk)
                ).lastrowid
                self._db.execute("INSERT INTO chunks_fts (rowid, text) VALUES (?, ?)", (row, chunk))

    def get(self, doc_id: str) -> Document | None:
        row = self._db.execute(
            "SELECT text, content_type, fetched_at FROM documents WHERE id = ?", (doc_id,)
        ).fetchone()
        if row is None:
            return None
        text, content_type, fetched_at = row
        return Document(
            id=doc_id,
            hit=self.hits(doc_id)[0],
            text=text,
            content_type=content_type,
            fetched_at=fetched_at,
        )

    def hits(self, doc_id: str) -> list[Hit]:
        """Return every source's hit for a document, oldest first."""
        rows = self._db.execute("SELECT data FROM hits WHERE doc_id = ? ORDER BY id", (doc_id,))
        return [Hit.model_validate_json(data) for (data,) in rows]

    def search(self, text: str, limit: int = 20) -> list[LibraryMatch]:
        """Find documents with a passage that contains every word, best match first."""
        # Quoting each word keeps FTS5 from reading user input as query syntax.
        words = text.replace("\0", " ").replace('"', " ").split()
        if not words:
            return []
        rows = self._db.execute(_SEARCH, (" ".join(f'"{word}"' for word in words), limit))
        matches = []
        for doc_id, snippet, rank, data in rows:
            hit = Hit.model_validate_json(data)
            matches.append(
                LibraryMatch(
                    doc_id=doc_id, title=hit.title, url=hit.url, snippet=snippet, score=-rank
                )
            )
        return matches


def _chunks(text: str) -> Iterator[str]:
    """Split text at line breaks into passages of up to CHUNK_CHARS characters."""
    chunk = ""
    for line in text.splitlines():
        for piece in wrap(line, CHUNK_CHARS) if len(line) > CHUNK_CHARS else [line]:
            if chunk and len(chunk) + len(piece) >= CHUNK_CHARS:
                yield chunk
                chunk = ""
            chunk = f"{chunk}\n{piece}" if chunk else piece
    if chunk:
        yield chunk
