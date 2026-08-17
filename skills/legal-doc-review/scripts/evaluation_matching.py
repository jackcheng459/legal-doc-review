#!/usr/bin/env python3
"""CLI for M2 evaluation matching."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import mechanical_core as m1
from m2_core import evaluation_match


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Match mechanical issues and queue semantic issues"
    )
    parser.add_argument("--system", required=True, type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = evaluation_match(
        m1.read_json(args.system),
        m1.read_json(args.reference) if args.reference else None,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    m1.write_json(args.output, result)
    print(json.dumps(result["metrics"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
