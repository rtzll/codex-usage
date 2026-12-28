# codex-usage

See how many tokens Codex has used on your machine, by day or month. Written in [Blood](https://blood-lang.org/).

It reads the session files Codex keeps in `~/.codex`, including the ones it has compressed. Nothing leaves your machine. The files aren't an official Codex API, so treat the numbers as a good estimate.

## Install

With [Blood](https://github.com/anomalyco/blood) 0.0.25:

```sh
blood build --release --lto thin -o codex-usage
```

## Use

```sh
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

## What is counted

- **Total** is input plus output. Cached tokens are part of input, and reasoning tokens are part of output.
- **Subagents** are included in the total and also shown on their own. They count toward the session that started them.
- **Forks and subagents** begin with a copy of their parent's history. That copy is not counted again.
- Usage belongs to the moment of each response, not to the start of the session.
- Since September 2026 Codex records the exact usage of every response. For older sessions, usage is worked out from running totals.

## Develop

`just check` type checks, lints and runs the tests. The accounting rules live in [src/rollout.blood](src/rollout.blood).

## License

[Apache 2.0](LICENSE)
