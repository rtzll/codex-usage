# codex-usage

See how many tokens Codex has used on your machine, by day or month. Written in [Blood](https://blood-lang.org/).

```text
  1.03B tokens  38 sessions
   7 days   30 days   12 months   All

  peak 118M
                  █
  ▁               █               ▇
  █ ▆             █               █
  █ █       ▄     █               █   ▃   ▇ ▁
  █ █     ▁ █     █             ▁ █   █   █ █
  █ █     █ █     █             █ █   █   █ █     ▂
  █ █     █ █   ▅ █ ▆       ▁   █ █   █   █ █     █       ▂
  █ █     █ █   █ █ █       █   █ █ ▆ █   █ █     █       █ ▇
  █ █ · · █ █ ▆ █ █ █ · · · █ · █ █ █ █ · █ █ · ▄ █ · · · █ █
  2026-11-29                                       2026-12-28

  Mon 28 Dec 2026  1 session
  Total            24,160,000
  Input            24,000,000
  Cached           22,560,000  94% of input
  Output              160,000
  Reasoning            40,000  25% of output
  Subagents                 0  0% of total

  ←/→ move   1-4 range   q quit
```

*`codex-usage tui` with made-up sessions.*

It reads the session files Codex keeps in `~/.codex`, including the ones it has compressed. Nothing leaves your machine. The files aren't an official Codex API, so treat the numbers as a good estimate.

## Install

Install [Blood](https://github.com/anomalyco/blood) 0.0.30. On ARM64 macOS and Linux, use Apple Clang 17+ or upstream Clang 18+. Then run:

```sh
blood pkg fetch
blood build --release --lto thin -o codex-usage
```

## Use

```sh
codex-usage tui                 # chart you can walk through
codex-usage                     # everything, summed up
codex-usage --past 14D --by day
codex-usage --since 2026-03-01 --until 2026-03-07
codex-usage --by month --json
```

| Option | |
| --- | --- |
| `--since`, `--until YYYY-MM-DD` | First and last day to include, in UTC |
| `--past N[D\|W\|M\|Y]` | Rolling range ending now. Can't be combined with the two above |
| `--by none\|day\|month` | How to group the output |
| `--json` | Machine-readable output |
| `--root PATH` | Codex data folder, `~/.codex` by default |

In the chart, use the arrow keys to move, `1` to `4` to change the range and `q` to quit.

## What is counted

- **Total** is input plus output. Cached tokens are part of input, and reasoning tokens are part of output.
- **Subagents** are included in the total and also shown on their own. They count toward the session that started them.
- **Forks and subagents** begin with a copy of their parent's history. That copy is not counted again.
- Usage belongs to the moment of each response, not to the start of the session.
- Since September 2026 Codex records the exact usage of every response. For older sessions, usage is worked out from running totals.

## Speed

The first version was a [Python script](https://github.com/rtzll/codex-usage/blob/93592b9/codex-usage.py). Seven days of sessions, more than 3 GB, on an M1 Pro:

| | Time | Memory |
| --- | ---: | ---: |
| Python | 5.48 s | 393 MiB |
| Blood, direct port with identical output | 0.24 s | 135 MiB |
| Blood, this version | 0.19 s | 150 MiB |

The port also reads files in parallel. Limited to one thread, it takes 0.69 s.

This version reads the full history, 3,608 files and 8.8 GB once decompressed, in about a second. The Python script can't read compressed sessions.

Means of eight runs with `hyperfine` 2.0.0, files already in the page cache, Python 3.15.3 and Blood 0.0.25.

## Develop

`just check` type checks, lints and runs the tests. The accounting rules live in [src/rollout.blood](src/rollout.blood).

## License

[Apache 2.0](LICENSE)
