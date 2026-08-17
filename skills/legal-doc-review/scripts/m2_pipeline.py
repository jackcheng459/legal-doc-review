#!/usr/bin/env python3
"""CLI for the deterministic M2 data foundation."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from m2_core import run_m2_pipeline


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build M2 ledgers, source catalogs, drafts, and matching"
    )
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--parser-config", required=True, type=Path)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--source-drafts", type=Path)
    parser.add_argument("--draft-seeds", type=Path)
    parser.add_argument("--system-issues", type=Path)
    parser.add_argument("--reference-issues", type=Path)
    parser.add_argument("--baseline-coverage", required=True, type=Path)
    parser.add_argument("--current-coverage", required=True, type=Path)
    args = parser.parse_args()
    try:
        manifest = run_m2_pipeline(
            args.input,
            args.output,
            args.parser_config,
            args.root,
            source_drafts_path=args.source_drafts,
            draft_seeds_path=args.draft_seeds,
            system_issues_path=args.system_issues,
            reference_issues_path=args.reference_issues,
            baseline_coverage_path=args.baseline_coverage,
            current_coverage_path=args.current_coverage,
        )
    except Exception as exc:
        print(
            json.dumps(
                {
                    "status": "failed",
                    "error": f"{type(exc).__name__}: {exc}",
                },
                ensure_ascii=False,
            )
        )
        return 2
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
