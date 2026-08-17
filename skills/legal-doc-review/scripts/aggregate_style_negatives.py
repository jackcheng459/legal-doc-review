#!/usr/bin/env python3
"""Aggregate three independent E10 difficult-negative runs."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", required=True, type=Path)
    parser.add_argument("--run", required=True, action="append", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if len(args.run) != 3:
        raise SystemExit("exactly three --run values are required")
    fixture = json.loads(args.fixture.read_text(encoding="utf-8"))
    expected_ids = [row["id"] for row in fixture["examples"]]
    votes = {item_id: [] for item_id in expected_ids}
    run_ids = []
    for path in args.run:
        value = json.loads(path.read_text(encoding="utf-8"))
        run_ids.append(value["run_id"])
        rows = {row["id"]: row for row in value["results"]}
        if set(rows) != set(expected_ids):
            raise ValueError("negative example ids differ")
        for item_id in expected_ids:
            votes[item_id].append(bool(rows[item_id]["flagged"]))
    results = [
        {
            "id": item_id,
            "flagged_votes": sum(votes[item_id]),
            "consensus_false_positive": sum(votes[item_id]) >= 2,
        }
        for item_id in expected_ids
    ]
    output = {
        "schema_version": "1.0",
        "execution_status": "completed",
        "run_ids": run_ids,
        "negative_example_count": len(results),
        "false_positive_count": sum(
            row["consensus_false_positive"] for row in results
        ),
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(output, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"false_positive_count": output["false_positive_count"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
