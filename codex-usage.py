#!/usr/bin/env python3

from __future__ import annotations

import argparse
import calendar
import json
import re
import sys
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, time, timedelta, timezone
from itertools import chain
from pathlib import Path
from typing import Literal, cast

type JsonObject = dict[str, object]
type BucketMode = Literal["none", "day", "month"]

FILENAME_DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
DISCOVERY_LOOKBACK_DAYS = 7


class Args(argparse.Namespace):
    since: str | None = None
    until: str | None = None
    past: str | None = None
    by: BucketMode = "none"
    json: bool = False
    root: str = "~/.codex"


@dataclass(frozen=True)
class TokenUsage:
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    reasoning_output_tokens: int
    total_tokens: int

    def with_clamped_cached_input(self) -> TokenUsage:
        return replace(
            self,
            cached_input_tokens=min(self.cached_input_tokens, self.input_tokens),
        )

    def is_zero(self) -> bool:
        return (
            self.input_tokens == 0
            and self.cached_input_tokens == 0
            and self.output_tokens == 0
            and self.reasoning_output_tokens == 0
            and self.total_tokens == 0
        )


@dataclass
class UsageEvent:
    timestamp: datetime
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    reasoning_output_tokens: int
    total_tokens: int


@dataclass
class SessionFileResult:
    thread_id: str | None
    root_session_id: str | None
    events: list[UsageEvent]


@dataclass
class AggregateRow:
    sessions: int = 0
    input: int = 0
    cached: int = 0
    output: int = 0
    reasoning: int = 0
    total: int = 0


@dataclass
class KeyedAggregateRow:
    key: str
    sessions: int
    input: int
    cached: int
    output: int
    reasoning: int
    total: int


def parse_args() -> Args:
    parser = argparse.ArgumentParser(
        description="Summarize Codex token usage from local session files."
    )
    _ = parser.add_argument(
        "--since",
        help="Inclusive start date in YYYY-MM-DD format.",
    )
    _ = parser.add_argument(
        "--until",
        help="Inclusive end date in YYYY-MM-DD format.",
    )
    _ = parser.add_argument(
        "--past",
        help="Relative range ending now, for example 14D, 2W, 1M, or 1Y.",
    )
    _ = parser.add_argument(
        "--by",
        choices=("none", "day", "month"),
        default="none",
        help="Group output by day or month. Defaults to a single summary.",
    )
    _ = parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON instead of text.",
    )
    _ = parser.add_argument(
        "--root",
        default="~/.codex",
        help="Codex data root. Defaults to ~/.codex.",
    )
    return parser.parse_args(namespace=Args())


def parse_iso_date(raw: str | None, *, end_of_day: bool) -> datetime | None:
    if raw is None:
        return None
    try:
        parsed = date.fromisoformat(raw)
    except ValueError as exc:
        raise SystemExit(f"invalid date '{raw}', expected YYYY-MM-DD") from exc

    parsed_time = time(23, 59, 59) if end_of_day else time(0, 0, 0)
    return datetime.combine(parsed, parsed_time, tzinfo=timezone.utc)


def subtract_calendar_months(value: datetime, months: int) -> datetime:
    total_months = (value.year * 12) + (value.month - 1) - months
    year = total_months // 12
    month = (total_months % 12) + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


def parse_past_duration(raw: str, *, now: datetime) -> datetime:
    match = re.fullmatch(r"(\d+)([DWMY])", raw.upper())
    if match is None:
        raise SystemExit(
            f"invalid past range '{raw}', expected format like 14D, 2W, 1M, or 1Y"
        )

    amount = int(match.group(1))
    unit = match.group(2)
    if amount <= 0:
        raise SystemExit("--past must be greater than zero")

    if unit == "D":
        return now - timedelta(days=amount)
    if unit == "W":
        return now - timedelta(weeks=amount)
    if unit == "M":
        return subtract_calendar_months(now, amount)
    return subtract_calendar_months(now, amount * 12)


def parse_timestamp(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None


def as_json_object(value: object) -> JsonObject | None:
    if not isinstance(value, dict):
        return None
    normalized: JsonObject = {}
    for key, item in cast("dict[object, object]", value).items():
        normalized[str(key)] = item
    return normalized


def first_string(*values: object) -> str | None:
    return next(
        (value for value in values if isinstance(value, str) and value),
        None,
    )


def parse_json_object(line: str) -> JsonObject | None:
    try:
        value = cast(object, json.loads(line))
    except json.JSONDecodeError:
        return None
    return as_json_object(value)


def to_int(value: object) -> int:
    if value is None:
        return 0
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return 0
    return 0


def iter_partitioned_session_files(
    root: Path,
    since: date,
    until: date,
) -> Iterator[Path]:
    current = since
    while current <= until:
        day_dir = root / f"{current.year:04d}" / f"{current.month:02d}" / f"{current.day:02d}"
        if day_dir.exists():
            yield from sorted(day_dir.glob("*.jsonl"))
        current += timedelta(days=1)


def iter_flat_session_files(
    root: Path,
    since: date | None,
    until: date | None,
) -> Iterator[Path]:
    for path in sorted(root.glob("*.jsonl")):
        if since is not None and until is not None:
            match = FILENAME_DATE_RE.search(path.name)
            if match is not None:
                file_date = date.fromisoformat(match.group(1))
                if not since <= file_date <= until:
                    continue
        yield path


def iter_recently_modified_session_files(
    root: Path,
    since: datetime,
) -> Iterator[Path]:
    modified_since = since.timestamp()
    # A long-lived session can contain recent events despite an old filename date.
    for path in sorted(root.glob("**/*.jsonl")):
        try:
            if path.stat().st_mtime >= modified_since:
                yield path
        except OSError:
            continue


def iter_session_files(
    codex_root: Path,
    *,
    since: datetime | None,
    until: datetime | None,
) -> Iterator[Path]:
    roots = [codex_root / "sessions", codex_root / "archived_sessions"]
    seen_paths: set[Path] = set()
    existing_roots = [root for root in roots if root.exists()]

    bounded_since = since.date() if since is not None else None
    bounded_until = until.date() if until is not None else None
    if bounded_since is not None and bounded_until is None:
        bounded_until = datetime.now(timezone.utc).date()

    if bounded_since is not None and bounded_until is not None:
        scan_since = bounded_since - timedelta(days=DISCOVERY_LOOKBACK_DAYS)
        iterators = (
            chain(
                iter_partitioned_session_files(root, scan_since, bounded_until),
                iter_recently_modified_session_files(root, since),
                iter_flat_session_files(root, scan_since, bounded_until),
            )
            for root in existing_roots
        )
    else:
        iterators = (
            chain(
                sorted(root.glob("**/*.jsonl")),
            )
            for root in existing_roots
        )

    for path in chain.from_iterable(iterators):
        if path in seen_paths:
            continue
        seen_paths.add(path)
        yield path


def extract_usage(raw: JsonObject) -> TokenUsage:
    return TokenUsage(
        input_tokens=to_int(raw.get("input_tokens")),
        cached_input_tokens=to_int(raw.get("cached_input_tokens")),
        output_tokens=to_int(raw.get("output_tokens")),
        reasoning_output_tokens=to_int(raw.get("reasoning_output_tokens")),
        total_tokens=to_int(raw.get("total_tokens")),
    )


def diff_usage(
    current: TokenUsage,
    previous: TokenUsage | None,
) -> TokenUsage:
    if previous is None:
        delta = TokenUsage(
            input_tokens=current.input_tokens,
            cached_input_tokens=current.cached_input_tokens,
            output_tokens=current.output_tokens,
            reasoning_output_tokens=current.reasoning_output_tokens,
            total_tokens=current.total_tokens,
        )
    else:
        delta = TokenUsage(
            input_tokens=max(0, current.input_tokens - previous.input_tokens),
            cached_input_tokens=max(
                0,
                current.cached_input_tokens - previous.cached_input_tokens,
            ),
            output_tokens=max(0, current.output_tokens - previous.output_tokens),
            reasoning_output_tokens=max(
                0,
                current.reasoning_output_tokens - previous.reasoning_output_tokens,
            ),
            total_tokens=max(0, current.total_tokens - previous.total_tokens),
        )

    return delta.with_clamped_cached_input()


def read_session_usage(path: Path) -> SessionFileResult:
    thread_id: str | None = None
    root_session_id: str | None = None
    events: list[UsageEvent] = []
    previous_total_usage: TokenUsage | None = None

    try:
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                needs_session_meta = thread_id is None and '"session_meta"' in line
                needs_token_count = '"event_msg"' in line and '"token_count"' in line
                if not needs_session_meta and not needs_token_count:
                    continue

                obj = parse_json_object(line)
                if obj is None:
                    continue

                if obj.get("type") == "session_meta" and thread_id is None:
                    payload = as_json_object(obj.get("payload"))
                    if payload is not None:
                        thread_id = first_string(
                            payload.get("id"),
                            payload.get("thread_id"),
                            payload.get("threadId"),
                            payload.get("session_id"),
                            payload.get("sessionId"),
                            obj.get("id"),
                            obj.get("thread_id"),
                            obj.get("threadId"),
                            obj.get("session_id"),
                            obj.get("sessionId"),
                        )
                        root_session_id = first_string(
                            payload.get("session_id"),
                            payload.get("sessionId"),
                            payload.get("root_session_id"),
                            payload.get("rootSessionId"),
                            thread_id,
                        )

                payload = as_json_object(obj.get("payload"))
                if obj.get("type") == "event_msg" and payload is not None and payload.get(
                    "type"
                ) == "token_count":
                    event_ts = parse_timestamp(first_string(obj.get("timestamp")))
                    if event_ts is None:
                        continue

                    info = as_json_object(payload.get("info"))
                    if info is None:
                        continue

                    total_usage = as_json_object(info.get("total_token_usage"))
                    last_usage = as_json_object(info.get("last_token_usage"))

                    delta_usage: TokenUsage | None = None
                    if total_usage is not None:
                        current_total_usage = extract_usage(total_usage)
                        delta_usage = diff_usage(
                            current_total_usage,
                            previous_total_usage,
                        )
                        previous_total_usage = current_total_usage
                    elif last_usage is not None:
                        delta_usage = extract_usage(last_usage).with_clamped_cached_input()

                    if delta_usage is None:
                        continue

                    if delta_usage.is_zero():
                        continue

                    events.append(
                        UsageEvent(
                            timestamp=event_ts,
                            input_tokens=delta_usage.input_tokens,
                            cached_input_tokens=delta_usage.cached_input_tokens,
                            output_tokens=delta_usage.output_tokens,
                            reasoning_output_tokens=delta_usage.reasoning_output_tokens,
                            total_tokens=delta_usage.total_tokens,
                        )
                    )
    except OSError:
        return SessionFileResult(thread_id=None, root_session_id=None, events=[])

    return SessionFileResult(
        thread_id=thread_id,
        root_session_id=root_session_id,
        events=events,
    )


def in_range(
    timestamp: datetime,
    since: datetime | None,
    until: datetime | None,
) -> bool:
    if since and timestamp < since:
        return False
    if until and timestamp > until:
        return False
    return True


def bucket_key(timestamp: datetime, by: BucketMode) -> str:
    if by == "day":
        return timestamp.strftime("%Y-%m-%d")
    if by == "month":
        return timestamp.strftime("%Y-%m")
    return "total"


def empty_row() -> AggregateRow:
    return AggregateRow()


def format_int(value: int) -> str:
    return f"{value:,}"


def aggregate_rows(rows: list[KeyedAggregateRow]) -> AggregateRow:
    total = empty_row()
    for row in rows:
        total.sessions += row.sessions
        total.input += row.input
        total.cached += row.cached
        total.output += row.output
        total.reasoning += row.reasoning
        total.total += row.total
    return total


def render_text(
    rows: list[KeyedAggregateRow],
    range_label: str,
    by: BucketMode,
    included_sessions: int,
    skipped_sessions: int,
) -> str:
    lines = [
        "Codex usage",
        f"Range: {range_label}",
        f"Sessions: {included_sessions} included, {skipped_sessions} skipped",
    ]

    if by == "none":
        row = rows[0]
        lines.extend(
            [
                "",
                f"Input:      {format_int(row.input)}",
                f"Cached:     {format_int(row.cached)}",
                f"Output:     {format_int(row.output)}",
                f"Reasoning:  {format_int(row.reasoning)}",
                f"Total:      {format_int(row.total)}",
            ]
        )
        return "\n".join(lines)

    totals = aggregate_rows(rows)
    totals_row = KeyedAggregateRow(
        key="total",
        sessions=included_sessions,
        input=totals.input,
        cached=totals.cached,
        output=totals.output,
        reasoning=totals.reasoning,
        total=totals.total,
    )
    display_rows = rows + [totals_row]

    key_width = max(len(row.key) for row in display_rows + [KeyedAggregateRow(by, 0, 0, 0, 0, 0, 0)])
    sessions_width = max(
        len("sessions"),
        *(len(format_int(row.sessions)) for row in display_rows),
    )
    input_width = max(
        len("input"),
        *(len(format_int(row.input)) for row in display_rows),
    )
    cached_width = max(
        len("cached"),
        *(len(format_int(row.cached)) for row in display_rows),
    )
    output_width = max(
        len("output"),
        *(len(format_int(row.output)) for row in display_rows),
    )
    reasoning_width = max(
        len("reasoning"),
        *(len(format_int(row.reasoning)) for row in display_rows),
    )
    total_width = max(
        len("total"),
        *(len(format_int(row.total)) for row in display_rows),
    )

    header = (
        f"{by:<{key_width}}  "
        f"{'sessions':>{sessions_width}}  "
        f"{'input':>{input_width}}  "
        f"{'cached':>{cached_width}}  "
        f"{'output':>{output_width}}  "
        f"{'reasoning':>{reasoning_width}}  "
        f"{'total':>{total_width}}"
    )
    separator = (
        f"{'-' * key_width}  "
        f"{'-' * sessions_width}  "
        f"{'-' * input_width}  "
        f"{'-' * cached_width}  "
        f"{'-' * output_width}  "
        f"{'-' * reasoning_width}  "
        f"{'-' * total_width}"
    )
    lines.extend(["", header, separator])

    def format_row(row: KeyedAggregateRow) -> str:
        return "  ".join(
            [
                f"{row.key:<{key_width}}",
                f"{format_int(row.sessions):>{sessions_width}}",
                f"{format_int(row.input):>{input_width}}",
                f"{format_int(row.cached):>{cached_width}}",
                f"{format_int(row.output):>{output_width}}",
                f"{format_int(row.reasoning):>{reasoning_width}}",
                f"{format_int(row.total):>{total_width}}",
            ]
        )

    for row in rows:
        lines.append(format_row(row))

    totals_separator = (
        f"{'=' * key_width}  "
        f"{'=' * sessions_width}  "
        f"{'=' * input_width}  "
        f"{'=' * cached_width}  "
        f"{'=' * output_width}  "
        f"{'=' * reasoning_width}  "
        f"{'=' * total_width}"
    )
    lines.append(totals_separator)
    lines.append(format_row(totals_row))

    return "\n".join(lines)


def main() -> int:
    args = parse_args()

    if args.past and (args.since or args.until):
        raise SystemExit("--past cannot be combined with --since or --until")

    now = datetime.now(timezone.utc)
    if args.past:
        since_dt = parse_past_duration(args.past, now=now)
        until_dt = now
        range_label = (
            f"past {args.past.upper()} "
            f"({since_dt.isoformat()} .. {until_dt.isoformat()})"
        )
    else:
        since_dt = parse_iso_date(args.since, end_of_day=False)
        until_dt = parse_iso_date(args.until, end_of_day=True)
        range_label = "all time"
        if args.since or args.until:
            range_label = f"{args.since or 'start'} .. {args.until or 'now'}"

    if since_dt and until_dt and since_dt > until_dt:
        raise SystemExit("--since must be earlier than or equal to --until")

    codex_root = Path(args.root).expanduser()
    sessions_root = codex_root / "sessions"
    archived_sessions_root = codex_root / "archived_sessions"
    if not sessions_root.exists() and not archived_sessions_root.exists():
        raise SystemExit(f"sessions directory not found: {sessions_root}")

    grouped: defaultdict[str, AggregateRow] = defaultdict(AggregateRow)
    bucket_sessions: dict[str, set[str]] = defaultdict(set)
    discovered_session_ids: set[str] = set()
    sessions_with_events: set[str] = set()
    included_session_ids: set[str] = set()
    seen_thread_ids: set[str] = set()

    for path in iter_session_files(codex_root, since=since_dt, until=until_dt):
        result = read_session_usage(path)
        # Subagent rollouts include a copy of their parent thread's token history.
        if result.root_session_id and result.thread_id != result.root_session_id:
            continue

        if result.thread_id and result.thread_id in seen_thread_ids:
            continue
        if result.thread_id:
            seen_thread_ids.add(result.thread_id)

        session_key = result.root_session_id or result.thread_id or str(path)
        discovered_session_ids.add(session_key)
        if not result.events:
            continue
        sessions_with_events.add(session_key)
        session_buckets: set[str] = set()
        session_included = False

        for usage in result.events:
            if not in_range(usage.timestamp, since_dt, until_dt):
                continue

            session_included = True
            key = bucket_key(usage.timestamp, args.by)
            session_buckets.add(key)
            row = grouped[key]
            row.input += usage.input_tokens
            row.cached += usage.cached_input_tokens
            row.output += usage.output_tokens
            row.reasoning += usage.reasoning_output_tokens
            row.total += usage.total_tokens

        if not session_included:
            continue

        included_session_ids.add(session_key)
        for key in session_buckets:
            bucket_sessions[key].add(session_key)

    included_sessions = len(included_session_ids)
    skipped_sessions = len(discovered_session_ids - sessions_with_events)
    for key, session_keys in bucket_sessions.items():
        grouped[key].sessions = len(session_keys)

    if not grouped and args.by == "none":
        grouped["total"] = empty_row()

    rows = [
        KeyedAggregateRow(
            key=key,
            sessions=values.sessions,
            input=values.input,
            cached=values.cached,
            output=values.output,
            reasoning=values.reasoning,
            total=values.total,
        )
        for key, values in sorted(grouped.items(), key=lambda item: item[0])
    ]

    if args.json:
        payload: JsonObject = {
            "root": str(codex_root),
            "sessions_root": str(sessions_root),
            "archived_sessions_root": str(archived_sessions_root),
            "range": {
                "since": args.since,
                "until": args.until,
                "past": args.past.upper() if args.past else None,
                "resolved_since": since_dt.isoformat() if since_dt else None,
                "resolved_until": until_dt.isoformat() if until_dt else None,
                "label": range_label,
            },
            "by": args.by,
            "included_sessions": included_sessions,
            "skipped_sessions": skipped_sessions,
            "rows": [asdict(row) for row in rows],
        }
        json.dump(payload, sys.stdout, indent=2)
        _ = sys.stdout.write("\n")
        return 0

    print(
        render_text(
            rows=rows,
            range_label=range_label,
            by=args.by,
            included_sessions=included_sessions,
            skipped_sessions=skipped_sessions,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
