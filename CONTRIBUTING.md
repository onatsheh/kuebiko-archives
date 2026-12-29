# Contributing

Thanks for helping. Kuebiko is built one milestone at a time, and [SPEC.md](SPEC.md) is the source of truth. For anything larger than a small fix, please open an issue first so we can agree on the approach.

## Set up

You need git and [uv](https://docs.astral.sh/uv/getting-started/installation/). uv installs the right Python version for you.

```sh
git clone https://github.com/onatsheh/kuebiko-archives.git
cd kuebiko-archives
uv sync
uv run pre-commit install
```

## Check your change

CI runs all of these, and they must pass:

```sh
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest --cov
uv run mkdocs build --strict
```

`uv run ruff check --fix .` and `uv run ruff format .` fix most lint and format problems.

## Rules for code

- Add full type hints. `mypy` runs in strict mode.
- Add tests with every behaviour change. Coverage must stay at 85% or higher.
- Tests must not use the network. Mark a test that needs it with `@pytest.mark.live`; those run only with `uv run pytest -m live`.
- Never put API keys or personal data in code, fixtures or commits.
- Never bypass paywalls, logins, CAPTCHAs or robots.txt. Changes that do will be declined.

To add an archive, read [Adding a source](docs/adding-a-source.md).

## Commits and pull requests

- Use [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/), for example `fix(cli): show the config path in errors`. A commit hook checks this.
- Add user-facing changes to the `Unreleased` section of [CHANGELOG.md](CHANGELOG.md).
- Keep each pull request to one topic.

By taking part you agree to the [Code of Conduct](CODE_OF_CONDUCT.md). Contributions are licensed under [Apache-2.0](LICENSE).
