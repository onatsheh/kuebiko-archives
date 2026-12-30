"""Command-line entry point."""

import asyncio
import io
import json
import re
import sys
from datetime import date, datetime
from typing import Annotated, Any

import structlog
import typer
from pydantic import TypeAdapter
from rich.console import Console
from rich.table import Table
from rich.text import Text
from typer.core import TyperGroup

from kuebiko import __version__
from kuebiko.config import Settings, load_settings
from kuebiko.errors import KuebikoError, SkippedError
from kuebiko.http import PoliteClient
from kuebiko.library import Library
from kuebiko.models import Document, Hit, Query, SearchResults
from kuebiko.sources import SOURCES, search_all
from kuebiko.sources.wayback import Wayback, capture_link
from kuebiko.sources.wikipedia import Wikipedia

SNIPPET_CHARS = 200

# Control characters and text-direction overrides, which could rewrite what a terminal shows.
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")


class _Commands(TyperGroup):
    def invoke(self, ctx: Any) -> Any:
        try:
            return super().invoke(ctx)
        except KuebikoError as error:
            _note(f"Error: {error}")
            raise typer.Exit(1) from None


app = typer.Typer(name="kuebiko", no_args_is_help=True, cls=_Commands)

JsonOption = Annotated[bool, typer.Option("--json", help="Print JSON for scripts.")]


def _print_version(requested: bool) -> None:
    if requested:
        typer.echo(f"kuebiko {__version__}")
        raise typer.Exit


@app.callback()
def main(
    ctx: typer.Context,
    version: Annotated[
        bool,
        typer.Option(
            "--version", callback=_print_version, is_eager=True, help="Show the version and exit."
        ),
    ] = False,
    verbose: Annotated[
        bool, typer.Option("--verbose", help="Show every request Kuebiko makes.")
    ] = False,
) -> None:
    """Deep research across the world's free public archives, with checkable citations."""
    ctx.obj = {"log_level": "info"} if verbose else {}
    for stream in (sys.stdout, sys.stderr):
        # Windows gives pipes and files an old encoding that can't hold most languages.
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")


@app.command()
def search(
    ctx: typer.Context,
    query: Annotated[str, typer.Argument(help="What to look for, or a web address for Wayback.")],
    source: Annotated[
        list[str] | None, typer.Option(help="Search only this source. Repeat for more.")
    ] = None,
    wiki_lang: Annotated[
        list[str] | None,
        typer.Option(help="Search Wikipedia in this language, such as ja. Repeat for more."),
    ] = None,
    limit: Annotated[int, typer.Option(min=1, max=100, help="Most results to show.")] = 20,
    as_json: JsonOption = False,
) -> None:
    """Search the archives and list what they have."""
    names = list(dict.fromkeys(source or SOURCES))
    if unknown := [name for name in names if name not in SOURCES]:
        raise typer.BadParameter(
            f"Unknown source {unknown[0]!r}. Choose from {', '.join(sorted(SOURCES))}."
        )
    if wiki_lang and Wikipedia.name not in names:
        raise typer.BadParameter("--wiki-lang only works with wikipedia among the sources.")
    if not query.strip():
        raise typer.BadParameter("Type something to search for.")
    settings = _start(ctx, wikipedia_langs=wiki_lang)

    async def run() -> SearchResults:
        async with PoliteClient(settings) as client:
            sources = [SOURCES[name](client, settings) for name in names]
            return await search_all(sources, Query(text=query, limit=limit))

    results = asyncio.run(run())
    for name, problem in results.problems.items():
        _note(f"{name}: {problem}")
    if as_json:
        _print_json(results.hits)
    else:
        _print_hits(results.hits)
    if len(results.problems) == len(names):
        raise typer.Exit(1)
    if not results.hits:
        _note("No results.")


@app.command()
def wayback(
    ctx: typer.Context,
    url: Annotated[str, typer.Argument(help="The address of a web page.")],
    at: Annotated[
        datetime | None,
        typer.Option(formats=["%Y-%m-%d"], help="Show the version closest to this day."),
    ] = None,
    list_: Annotated[
        bool, typer.Option("--list", help="List the newest versions instead of showing one.")
    ] = False,
    as_json: JsonOption = False,
) -> None:
    """Show an old version of a web page and save it to your library."""
    if at and list_:
        raise typer.BadParameter("Use --at or --list, not both.")
    settings = _start(ctx)
    try:
        hits, document = asyncio.run(_look_back(settings, url, at.date() if at else None, list_))
    except SkippedError as error:
        raise typer.BadParameter(str(error)) from None
    if not hits:
        raise KuebikoError(f"The Wayback Machine has no saved copy of {url}.")
    if document is None:
        if as_json:
            _print_json(hits)
        else:
            for hit in hits:
                typer.echo(f"{hit.archived_at:%Y-%m-%d %H:%M}  {capture_link(hit)}")
        return
    with Library(settings.library_path) as library:
        library.add(document)
    if as_json:
        _print_json(document)
    else:
        _note(f"Saved on {document.hit.archived_at:%Y-%m-%d}: {capture_link(document.hit)}")
        typer.echo(_CONTROL.sub("", document.text))


async def _look_back(
    settings: Settings, url: str, day: date | None, list_only: bool
) -> tuple[list[Hit], Document | None]:
    async with PoliteClient(settings) as client:
        source = Wayback(client, settings)
        if day:
            closest = await source.closest(url, day)
            hits = [closest] if closest else []
        else:
            hits = await source.search(Query(text=url, limit=20 if list_only else 1))
        return hits, None if list_only or not hits else await source.fetch(hits[0])


@app.command()
def sources(ctx: typer.Context, as_json: JsonOption = False) -> None:
    """List the sources, whether they need a key, and whether they are ready."""
    settings = _start(ctx)

    async def describe() -> list[dict[str, str]]:
        async with PoliteClient(settings) as client:
            return [
                {
                    "name": name,
                    "description": source.description,
                    "key": _key_status(name, settings),
                    "status": source(client, settings).setup_needed or "ready",
                }
                for name, source in sorted(SOURCES.items())
            ]

    rows = asyncio.run(describe())
    if as_json:
        typer.echo(json.dumps(rows, indent=2))
        return
    table = Table("Source", "What it gives", "Key", "Status")
    for row in rows:
        table.add_row(*row.values())
    Console().print(table)


def _key_status(name: str, settings: Settings) -> str:
    source = SOURCES[name]
    if not (source.requires_key or source.key_param):
        return "not needed"
    need = "required" if source.requires_key else "optional"
    return f"{need}, {'set' if name in settings.api_keys else 'not set'}"


def _start(ctx: typer.Context, **overrides: Any) -> Settings:
    settings = load_settings(**ctx.obj, **overrides)
    structlog.configure(
        processors=[
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="%H:%M:%S", utc=False),
            structlog.dev.ConsoleRenderer(colors=sys.stderr.isatty()),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(settings.log_level),
        logger_factory=structlog.PrintLoggerFactory(sys.stderr),
    )
    return settings


def _print_hits(hits: list[Hit]) -> None:
    console = Console(highlight=False, soft_wrap=True)
    for hit in hits:
        source = f"{hit.source} ({hit.language})" if hit.language else hit.source
        day = hit.archived_at or hit.published
        console.print(Text(_one_line(hit.title), style="bold"))
        console.print(Text(f"  {source}" + (f" · {day:%Y-%m-%d}" if day else ""), style="cyan"))
        console.print(Text(f"  {capture_link(hit) if hit.archived_at else hit.url}"))
        if hit.snippet:
            snippet = _one_line(hit.snippet)
            more = "…" if len(snippet) > SNIPPET_CHARS else ""
            console.print(Text(f"  {snippet[:SNIPPET_CHARS]}{more}", style="dim"))
        console.print()


def _print_json(value: list[Hit] | Document) -> None:
    text = TypeAdapter(type(value) if isinstance(value, Document) else list[Hit]).dump_json(
        value, indent=2
    )
    # JSON allows some control characters as they are, but a terminal would act on them.
    typer.echo(_CONTROL.sub(lambda found: f"\\u{ord(found[0]):04x}", text.decode()))


def _one_line(text: str) -> str:
    return _CONTROL.sub("", " ".join(text.split()))


def _note(message: str) -> None:
    """Print to stderr, so that notes never mix with results in a file or pipe."""
    typer.echo(_CONTROL.sub("", message), err=True)
