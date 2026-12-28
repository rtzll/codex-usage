# codex-usage

See how many tokens Codex has used on your machine, by day or month. Written in [Blood](https://blood-lang.org/).

It reads the session files Codex keeps in `~/.codex`. Nothing leaves your machine. The files aren't an official Codex API, so treat the numbers as a good estimate.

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
- Usage belongs to the moment of each response, not to the start of the session.
- Only `.jsonl` session files are read, and subagent sessions are left out.

This is a direct port of the original [Python script](https://github.com/rtzll/codex-usage/blob/93592b9/codex-usage.py) and prints the same reports.

## Develop

`just check` type checks, lints and runs the tests. The accounting rules live in [src/rollout.blood](src/rollout.blood).

## License

[Apache 2.0](LICENSE)
