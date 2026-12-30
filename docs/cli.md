# CLI

## Available now

| Command | What it does |
|---|---|
| `kuebiko search "query"` | Searches several archives at once |
| `kuebiko wayback URL` | Shows an old version of a web page and saves it to your library |
| `kuebiko sources` | Lists the sources, whether they need a key, and whether they are ready |

Add `--json` to any of them for scripts. Results go to standard output and notes go to standard error, so a script can read the results alone.

`kuebiko --help` lists every option, and `kuebiko --version` prints the version. To see each request Kuebiko makes, put `--verbose` before the command: `kuebiko --verbose search "kyoto protocol"`.

### Search

```sh
kuebiko search "kyoto protocol"
kuebiko search "kyoto protocol" --source arxiv --source openalex
kuebiko search "京都議定書" --source wikipedia --wiki-lang ja
```

| Option | What it does |
|---|---|
| `--source NAME` | Searches only this source. Repeat it for more |
| `--wiki-lang CODE` | Searches Wikipedia in this language instead of the ones in your settings. Repeat it for more |
| `--limit N` | Shows at most this many results in total, from 1 to 100. The default is 20 |

- Results take turns between sources, because scores from different services can't be compared. The same address is shown once.
- If a source fails or can't help, Kuebiko says why and still shows the other results. Each source gets at most 60 seconds.
- A search saves nothing to your library.

#### Wikipedia languages

Use any code from [Wikipedia's list of languages](https://en.wikipedia.org/wiki/List_of_Wikipedias), such as `ja`, `zh` or `simple`. Each result shows its language, as in `wikipedia (ja)`, and `--json` has it in the `language` field. Kuebiko does not translate your words, so search Japanese Wikipedia in Japanese.

To change the languages for every search, set [`wikipedia_langs`](configuration.md).

### Wayback

```sh
kuebiko wayback example.com
kuebiko wayback example.com --at 2010-06-01
kuebiko wayback example.com --list
```

| Option | What it does |
|---|---|
| None | Shows the newest saved version |
| `--at YYYY-MM-DD` | Shows the version closest to this day |
| `--list` | Lists the 20 newest versions and saves nothing. Unchanged copies in a row are listed once |

### Exit codes

| Code | Meaning |
|---|---|
| `0` | It worked. A search that finds nothing also counts, and so does one where only some sources failed |
| `1` | Every source failed or was skipped, or the page could not be shown |
| `2` | The command was typed incorrectly |

## Planned

| Command | What it does | Milestone |
|---|---|---|
| `kuebiko research "question"` | Runs the full pipeline and writes a cited report | M3 |
| `kuebiko eval` | Scores reports for a fixed set of questions | M3 |
| `kuebiko serve-mcp` | Starts the [MCP server](mcp.md) | M4 |
| `kuebiko library` | Lists, shows, searches and exports stored documents | By M6 |
| `kuebiko doctor` | Checks configuration, keys and connections | By M7 |

These commands will also accept `--json`.

!!! note "What `kuebiko eval` proves"
    The eval checks that every citation points to a stored document and that the quoted text appears in it. It does not prove that the quote supports the claim, so read the source before you rely on it.
