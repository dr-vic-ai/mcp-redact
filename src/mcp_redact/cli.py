"""Command line entry point: read JSON/JSONL on stdin, write redacted JSON."""

from __future__ import annotations

import argparse
import json
import sys
from typing import IO, Sequence

from .patterns import PatternError, PatternSet, load_patterns
from .redactor import Redactor

PROGRAM = "mcp-redact"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROGRAM,
        description=(
            "Redact secrets from JSON/JSONL server responses read on stdin. "
            "Matching is lexical (regex on JSON keys and string values)."
        ),
    )
    parser.add_argument(
        "--config",
        default="rules.yaml",
        metavar="PATH",
        help="path to the YAML rules file (default: rules.yaml)",
    )
    parser.add_argument(
        "--format",
        dest="format",
        choices=("json", "jsonl"),
        default="json",
        help="input/output format (default: json)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="validate the config and report matches without modifying output",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="print redaction counts per record on stdout",
    )
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    stdin: IO[str] | None = None,
    stdout: IO[str] | None = None,
    stderr: IO[str] | None = None,
) -> int:
    """Run the CLI. Returns a process exit code."""
    stdin = stdin if stdin is not None else sys.stdin
    stdout = stdout if stdout is not None else sys.stdout
    stderr = stderr if stderr is not None else sys.stderr

    args = build_parser().parse_args(list(argv) if argv is not None else None)

    try:
        pattern_set: PatternSet = load_patterns(args.config)
    except PatternError as exc:
        print(f"{PROGRAM}: config error: {exc}", file=stderr)
        return 2

    redactor = Redactor(pattern_set)
    raw = stdin.read()

    try:
        if args.format == "json":
            return _run_json(raw, redactor, args, stdout, stderr)
        return _run_jsonl(raw, redactor, args, stdout, stderr)
    except BrokenPipeError:  # pragma: no cover - downstream closed the pipe
        return 0


def _run_json(raw: str, redactor: Redactor, args, stdout: IO[str], stderr: IO[str]) -> int:
    if not raw.strip():
        return 0

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"{PROGRAM}: invalid JSON input: {exc}", file=stderr)
        return 1

    if args.dry_run:
        count = redactor.count_matches(payload)
        output = payload
        if args.verbose:
            print(
                f"record 1: {count} match(es) detected "
                "(dry-run, output unchanged)",
                file=stdout,
            )
    else:
        output, count = redactor.redact(payload)
        if args.verbose:
            print(f"record 1: {count} redaction(s)", file=stdout)

    stdout.write(json.dumps(output, indent=2, ensure_ascii=False) + "\n")
    return 0


def _run_jsonl(raw: str, redactor: Redactor, args, stdout: IO[str], stderr: IO[str]) -> int:
    records = 0
    total = 0

    for lineno, line in enumerate(raw.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            print(f"{PROGRAM}: line {lineno}: invalid JSON: {exc}", file=stderr)
            return 1

        if args.dry_run:
            count = redactor.count_matches(payload)
            output = payload
        else:
            output, count = redactor.redact(payload)

        total += count
        records += 1

        if args.verbose:
            label = (
                "match(es) detected (dry-run, output unchanged)"
                if args.dry_run
                else "redaction(s)"
            )
            print(f"record {records}: {count} {label}", file=stdout)

        stdout.write(json.dumps(output, ensure_ascii=False) + "\n")

    if args.verbose:
        print(f"{records} record(s), {total} redaction(s)", file=stdout)

    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

