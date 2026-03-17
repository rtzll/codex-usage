# codex-usage

Small local script to summarize Codex token usage from local Codex session files under `~/.codex`.

It reads usable `token_count` events from session JSONL files, attributes token deltas by event timestamp, and aggregates:

- input
- cached input
- output
- reasoning output
- total

It scans `sessions` and, if present, `archived_sessions`.

This is best-effort against local Codex session files. It is useful, but it is not an official Codex API.


## Example

```bash
$ ./codex-usage.py --past 14d --by day
Codex usage
Range: past 14D (2026-03-03T07:07:35.436752+00:00 .. 2026-03-17T07:07:35.436752+00:00)
Sessions: 137 included, 5 skipped

day         sessions          input       cached     output  reasoning          total
----------  --------  -------------  -----------  ---------  ---------  -------------
2026-03-03         6     48,699,813   45,771,136    233,506    121,796     48,933,319
2026-03-04         5     35,621,851   33,675,136    121,420     62,575     35,743,271
2026-03-05         7     11,595,995    9,591,936     81,333     42,170     11,677,328
2026-03-06         6     45,292,480   42,081,408    207,898    115,391     45,500,378
2026-03-07        26    282,229,602  273,204,224    895,244    297,979    283,124,846
2026-03-08        37    280,285,110  265,326,464  1,075,884    326,146    281,360,994
2026-03-09         4      6,651,968    5,671,424     62,797     25,291      6,714,765
2026-03-10         4      3,960,665    3,501,568     41,801     23,550      4,002,466
2026-03-11        12     22,652,610   20,901,632    166,620     63,748     22,819,230
2026-03-12         6     10,263,673    9,000,576    100,113     37,294     10,363,786
2026-03-13         1      5,557,556    4,849,664     25,005      8,828      5,582,561
2026-03-14        10     81,023,170   74,884,352    314,084    104,446     81,337,254
2026-03-15        22    206,597,046  193,210,752    823,014    228,184    207,420,060
2026-03-16         1         60,789        5,504        264         66         61,053
2026-03-17         2     16,697,582   15,224,704     68,126     18,761     16,765,708
==========  ========  =============  ===========  =========  =========  =============
total            137  1,057,189,910  996,900,480  4,217,109  1,476,225  1,061,407,019
```

## Usage

```bash
./codex-usage.py
./codex-usage.py --since 2026-03-01
./codex-usage.py --since 2026-03-01 --until 2026-03-07
./codex-usage.py --past 14D
./codex-usage.py --past 1M --by day
./codex-usage.py --by day
./codex-usage.py --by month
./codex-usage.py --json
```

## Flags

- `--since YYYY-MM-DD`
- `--until YYYY-MM-DD`
- `--past N[D|W|M|Y]`
- `--by none|day|month`
- `--json`
- `--root PATH`

## Notes

- `total` does not include cached input tokens.
- Older sessions may be skipped if they do not contain usable `token_count` events.
- Grouped output attributes usage to the timestamp of each token event, not the session start time.
- `--past` defines a rolling range ending at the current UTC time and cannot be combined with `--since` or `--until`.
