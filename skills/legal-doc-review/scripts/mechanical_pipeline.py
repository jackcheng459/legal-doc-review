#!/usr/bin/env python3
"""CLI for deterministic M1 Pass 0/1."""
import argparse
import json
from pathlib import Path

from mechanical_core import run_pipeline


def parse_line_range(value):
    if value is None:
        return None
    try:
        start, end = (int(part) for part in value.split(":", 1))
    except (ValueError, TypeError):
        raise argparse.ArgumentTypeError("line range must be START:END")
    if start < 1 or end < start:
        raise argparse.ArgumentTypeError("line range must satisfy 1 <= START <= END")
    return start, end


def main():
    parser = argparse.ArgumentParser(description="M1 deterministic manuscript review")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--parser-config", required=True, type=Path)
    parser.add_argument("--profile", required=True, type=Path)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--line-range", type=parse_line_range)
    args = parser.parse_args()
    try:
        result = run_pipeline(
            args.input, args.output, args.parser_config, args.profile,
            args.root, args.line_range,
        )
    except Exception as exc:
        print(json.dumps({"status": "failed", "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
        return 2
    print(json.dumps({"status": "completed", **result}, ensure_ascii=False, indent=2))
    return 0 if result["coverage_gate"] == "pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
