import re
from importlib.metadata import version

import pytest
from typer.testing import CliRunner

from kuebiko.cli import app

runner = CliRunner()


def plain(text: str) -> str:
    """Drop colour codes, which Rich always emits on GitHub Actions."""
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


def test_version_prints_installed_package_version() -> None:
    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0
    assert result.output == f"kuebiko {version('kuebiko')}\n"


@pytest.mark.parametrize("args", [["--help"], []])
def test_help_is_shown_on_request_and_when_no_command_is_given(args: list[str]) -> None:
    result = runner.invoke(app, args)

    output = plain(result.output)
    assert "Usage: kuebiko" in output
    assert "--version" in output


def test_unknown_option_is_a_clear_usage_error() -> None:
    result = runner.invoke(app, ["--nope"])

    assert result.exit_code == 2
    output = plain(result.output)
    assert "No such option: --nope" in output
    assert "Traceback" not in output
