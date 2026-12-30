# Getting started

You need [git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/getting-started/installation/). uv downloads a suitable Python for you if you don't have one.

```sh
git clone https://github.com/onatsheh/kuebiko-archives.git
cd kuebiko-archives
uv sync
uv run kuebiko search "kyoto protocol"
```

The last command searches arXiv, OpenAlex and Wikipedia, and needs no account or key. It also says why it skipped the other two sources: SearXNG needs [a server of your own](sources.md), and the Wayback Machine looks up addresses instead of words.

To open a web page as it was on a given day:

```sh
uv run kuebiko wayback example.com --at 2010-06-01
```

Next, see [every command](cli.md), or [search Wikipedia in other languages](cli.md#wikipedia-languages). Installation from PyPI arrives with v0.1.0.
