"""Command-line entry point."""

from typing import Annotated

import typer

from kuebiko import __version__

app = typer.Typer(name="kuebiko", no_args_is_help=True)


def _print_version(requested: bool) -> None:
    if requested:
        typer.echo(f"kuebiko {__version__}")
        raise typer.Exit


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version", callback=_print_version, is_eager=True, help="Show the version and exit."
        ),
    ] = False,
) -> None:
    """Deep research across the world's free public archives, with checkable citations."""
