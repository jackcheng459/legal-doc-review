#!/usr/bin/env python3
"""Aggregate three bounded M3.1 model runs into two-lane review artifacts."""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

import mechanical_core as m1

VERSION = "3.1.0"
PROMPT_VERSION = "m3-semantic-v1.1"
STABILITY_THRESHOLD = 0.50

RUBRIC_RULES = {
    "A-source-truth": {
        "lane": "A",
        "rule_ids": {
            "E4-unsupported-assertion",
            "E8-product-or-version-risk",
            "E9-source-truth-conflict",
        },
    },
    "A-governance-completeness": {
        "lane": "A",
        "rule_ids": {"E3-semantic-omission"},
    },
    "A-cross-span-consistency": {
        "lane": "A",
        "rule_ids": {"E6-local-inconsistency"},
    },
    "B-professional-task-effect": {
        "lane": "B",
        "rule_ids": {"E3-professional-task-effect-fit"},
    },
    "B-contextual-proportionality": {
        "lane": "B",
        "rule_ids": {"E4-contextual-workflow-proportionality"},
    },
    "B-rhetorical-naturalness": {
        "lane": "B",
        "rule_ids": {"E10-rhetorical-logic-naturalness"},
    },
}


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    m1.write_json(path, value)


def _validate_rubric(finding: dict) -> None:
    rubric_id = finding["rubric_id"]
    if rubric_id not in RUBRIC_RULES:
        raise ValueError("unknown M3.1 rubric")
    rubric = RUBRIC_RULES[rubric_id]
    if finding["lane"] != rubric["lane"]:
        raise ValueError("finding lane differs from rubric lane")
    if finding["rule_id"] not in rubric["rule_ids"]:
        raise ValueError("rule id differs from rubric contract")
    if finding["lane"] == "B" and finding["channel"] == "warning":
        raise ValueError("Lane B is candidate-only and cannot enter warning")
    if rubric_id in {"B-professional-task-effect", "B-contextual-proportionality"}:
        if finding["channel"] != "candidate" or finding["source_pass"] != "pass5":
            raise ValueError("Lane B professional/context findings must be pass5 candidates")
    if rubric_id == "B-rhetorical-naturalness":
        if finding["type"] != "E10" or finding["channel"] != "style" or finding["source_pass"] != "e10":
            raise ValueError("Lane B rhetorical findings must remain E10 style suggestions")


def validate_raw(value: dict, chapter_id: str, valid_units: set[str]) -> None:
    required = {
        "schema_version", "chapter_id", "run_id", "model_id",
        "prompt_version", "semantic_objects", "findings",
    }
    if set(value) != required:
        raise ValueError(f"raw response fields differ: {sorted(set(value) ^ required)}")
    if value["schema_version"] != "1.1" or value["chapter_id"] != chapter_id:
        raise ValueError("raw response identity differs")
    if value["prompt_version"] != PROMPT_VERSION:
        raise ValueError("prompt version differs")
    for obj in value["semantic_objects"]:
        if obj["source_unit_id"] not in valid_units:
            raise ValueError("semantic object is outside chapter scope")
    for finding in value["findings"]:
        if finding["source_unit_id"] not in valid_units:
            raise ValueError("finding is outside chapter scope")
        counterpart_id = finding.get("counterpart_source_unit_id")
        if counterpart_id is not None and counterpart_id not in valid_units:
            raise ValueError("counterpart is outside chapter scope")
        if finding["channel"] == "error":
            raise ValueError("semantic finding cannot enter error")
        if finding["type"] == "E10" and finding["channel"] != "style":
            raise ValueError("E10 must use style")
        if finding["channel"] == "style" and finding["type"] != "E10":
            raise ValueError("style channel is reserved for E10")
        if finding["type"] == "E9" and finding["channel"] != "candidate":
            raise ValueError("E9 must use candidate")
        _validate_rubric(finding)


def canonical_finding_fingerprint(finding: dict, anchor_map: dict[str, dict]) -> str:
    anchor = anchor_map[finding["source_unit_id"]]
    counterpart_id = finding.get("counterpart_source_unit_id")
    counterpart_endpoint = None
    if counterpart_id:
        other = anchor_map[counterpart_id]
        counterpart_endpoint = [
            Path(other["file_path"]).as_posix(),
            other["heading_path"],
            other["quote_hash"],
        ]
    return m1.issue_fingerprint_from_hash(
        finding["rule_id"],
        anchor["file_path"],
        anchor["heading_path"],
        anchor["quote_hash"],
        counterpart_endpoint,
    )


def finding_attributes(finding: dict) -> dict:
    return {
        "lane": finding["lane"],
        "rubric_id": finding["rubric_id"],
        "type": finding["type"],
        "channel": finding["channel"],
        "source_pass": finding["source_pass"],
        "confidence": finding["confidence"],
        "evidence_strength": finding["evidence_strength"],
    }


def anchor_to_location(anchor: dict) -> dict:
    return {
        "file_path": anchor["file_path"],
        "heading_path": anchor["heading_path"],
        "line_start": anchor["line_start"],
        "line_end": anchor["line_end"],
        "block_id": anchor["block_id"],
        "paragraph_hash": anchor["paragraph_hash"],
        "quote_hash": anchor["quote_hash"],
        "display_quote": anchor["display_quote"],
        "zone": anchor["zone"],
        "target_span": None,
        "protected_span_refs": [],
    }


def normalize_issue(
    finding: dict,
    anchor_map: dict[str, dict],
    run_id: str,
    model_ids: list[str],
    fingerprint: str,
) -> dict:
    anchor = anchor_map[finding["source_unit_id"]]
    counterpart_id = finding.get("counterpart_source_unit_id")
    counterpart = anchor_to_location(anchor_map[counterpart_id]) if counterpart_id else None
    identity = hashlib.sha256(
        f"{finding['rule_id']}|{fingerprint}".encode("utf-8")
    ).hexdigest()[:8].upper()
    channel = finding["channel"]
    return {
        "issue_id": f"LDR-{finding['type']}-{identity}",
        "fingerprint": fingerprint,
        "run_id": run_id,
        "rule_id": finding["rule_id"],
        "channel": channel,
        "issue_kind": "style_suggestion" if channel == "style" else "risk",
        "severity": "style" if channel == "style" else (
            "major" if finding["type"] in {"E4", "E8", "E9"} else "minor"
        ),
        "type": finding["type"],
        "defect_class": None,
        "location": anchor_to_location(anchor),
        "counterpart": counterpart,
        "context": {"platform": None, "product_version": None, "as_of_date": None, "conditions": []},
        "reason": finding["reason"],
        "evidence_refs": finding["evidence_refs"],
        "suggested_action": finding["suggested_action"],
        "requires_human": True,
        "confidence": finding["confidence"],
        "evidence_strength": finding["evidence_strength"],
        "source_pass": finding["source_pass"],
        "model_id": "consensus:" + ",".join(model_ids),
        "prompt_version": PROMPT_VERSION,
        "status": "pending",
        "resolution": None,
        "reviewer": None,
        "reviewed_at": None,
    }


def changed_chars(before: str, after: str) -> int:
    total = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(
        None, before, after
    ).get_opcodes():
        if tag != "equal":
            total += max(i2 - i1, j2 - j1)
    return total


def coverage(check_id: str, total: int, findings: int) -> dict:
    return {
        "check_id": check_id,
        "execution_status": "completed",
        "finding_status": "findings" if findings else "clean",
        "findings_count": findings,
        "scope_total": total,
        "scope_checked": total,
        "scope_skipped": 0,
        "scope_unit": "source-unit-v1",
        "fallback_used": False,
        "degraded_reason": None,
        "tool": "bounded-semantic-review",
        "version": VERSION,
    }


def _metric_for_fingerprints(
    fingerprints: list[str], occurrences: dict[str, dict[str, dict]]
) -> dict:
    unique_count = len(fingerprints)
    repeatable = [fp for fp in fingerprints if len(occurrences[fp]) >= 2]
    strict = [fp for fp in fingerprints if len(occurrences[fp]) == 3]
    drift = []
    variable = []
    for fp in fingerprints:
        by_run = occurrences[fp]
        attributes = {json.dumps(finding_attributes(value), sort_keys=True) for value in by_run.values()}
        has_drift = len(by_run) >= 2 and len(attributes) > 1
        if has_drift:
            drift.append(fp)
        if len(by_run) != 3 or has_drift:
            variable.append({
                "fingerprint": fp,
                "run_occurrences": len(by_run),
                "attribute_drift": has_drift,
                "attributes_by_run": {
                    run_id: finding_attributes(value)
                    for run_id, value in sorted(by_run.items())
                },
            })
    stability_rate = round(len(repeatable) / unique_count, 8) if unique_count else 0.0
    strict_rate = round(len(strict) / unique_count, 8) if unique_count else 0.0
    drift_rate = round(len(drift) / len(repeatable), 8) if repeatable else 0.0
    return {
        "unique_fingerprint_union": unique_count,
        "repeatable_at_least_two_count": len(repeatable),
        "semantic_stability_rate": stability_rate,
        "strict_all_three_count": len(strict),
        "strict_all_three_rate": strict_rate,
        "repeatable_fingerprint_attribute_drift_count": len(drift),
        "repeatable_fingerprint_attribute_drift_rate": drift_rate,
        "threshold": STABILITY_THRESHOLD,
        "threshold_status": "PASS" if stability_rate >= STABILITY_THRESHOLD else "FAIL",
        "variable_fingerprints": variable,
    }


def aggregate(packet: dict, ledger: dict, runs: list[dict], output: Path) -> dict:
    chapter_id = packet["chapter_id"]
    records = [
        row for row in ledger["records"]
        if row["anchor"]["line_end"] >= packet["line_start"]
        and row["anchor"]["line_start"] <= packet["line_end"]
    ]
    anchor_map = {row["anchor"]["source_unit_id"]: row["anchor"] for row in records}
    valid_units = set(anchor_map)
    if len(valid_units) != packet["semantic_unit_count"]:
        raise ValueError("semantic unit guard differs")
    for run in runs:
        validate_raw(run, chapter_id, valid_units)
    if len({run["run_id"] for run in runs}) != 3:
        raise ValueError("three distinct run ids are required")

    occurrences: dict[str, dict[str, dict]] = {}
    for run in runs:
        seen_in_run: set[str] = set()
        for finding in run["findings"]:
            fingerprint = canonical_finding_fingerprint(finding, anchor_map)
            if fingerprint in seen_in_run:
                raise ValueError("duplicate canonical fingerprint inside one raw run")
            seen_in_run.add(fingerprint)
            occurrences.setdefault(fingerprint, {})[run["run_id"]] = finding

    fingerprints = sorted(occurrences)
    consensus_fingerprints = [fp for fp in fingerprints if len(occurrences[fp]) >= 2]
    model_ids = sorted({run["model_id"] for run in runs})
    aggregate_run_id = f"m3.1-{chapter_id.lower()}-{packet['source_sha256'][:8]}"

    representative: dict[str, dict] = {
        fp: occurrences[fp][sorted(occurrences[fp])[0]] for fp in consensus_fingerprints
    }
    issues = [
        normalize_issue(representative[fp], anchor_map, aggregate_run_id, model_ids, fp)
        for fp in consensus_fingerprints
    ]
    channels = {name: [] for name in ["error", "warning", "candidate", "style"]}
    for issue in issues:
        channels[issue["channel"]].append(issue)
    for values in channels.values():
        values.sort(key=lambda row: (row["location"]["line_start"], row["rule_id"]))

    counts = [len(run["findings"]) for run in runs]
    overall_metric = _metric_for_fingerprints(fingerprints, occurrences)
    overall_metric.update({
        "run_count": 3,
        "finding_count_mean": round(sum(counts) / 3, 4),
        "finding_count_min": min(counts),
        "finding_count_max": max(counts),
        "consensus_finding_count": len(consensus_fingerprints),
        "frozen_evaluation_unit": "same_chapter",
    })

    lane_fingerprints = {
        lane: [fp for fp in fingerprints if next(iter(occurrences[fp].values()))["lane"] == lane]
        for lane in ["A", "B"]
    }
    lane_metrics = {
        lane: _metric_for_fingerprints(lane_fingerprints[lane], occurrences)
        for lane in ["A", "B"]
    }
    for lane in ["A", "B"]:
        lane_metrics[lane].update({
            "raw_finding_total": sum(
                1 for run in runs for finding in run["findings"] if finding["lane"] == lane
            ),
            "consensus_finding_count": sum(
                1 for fp in consensus_fingerprints if representative[fp]["lane"] == lane
            ),
            "activation_status": "candidate_only" if lane == "B" else "rule_bounded_warning_or_candidate",
        })

    extraction = {
        "schema_version": "1.1",
        "chapter_id": chapter_id,
        "prompt_version": PROMPT_VERSION,
        "runs": [
            {
                "run_id": run["run_id"],
                "model_id": run["model_id"],
                "semantic_objects": run["semantic_objects"],
            }
            for run in runs
        ],
        "stability": overall_metric,
    }

    pass_counts = Counter(issue["source_pass"] for issue in issues)
    lane_consensus = Counter(representative[fp]["lane"] for fp in consensus_fingerprints)
    coverage_value = {
        "schema_version": "1.0",
        "checks": [
            coverage("pass3-semantic-extraction", len(valid_units), sum(len(run["semantic_objects"]) for run in runs)),
            coverage("pass4-local-review", len(valid_units), pass_counts["pass4"]),
            coverage("pass5-candidate-discovery", len(valid_units), pass_counts["pass5"]),
            coverage("pass6-contradiction-judgment", len(valid_units), pass_counts["pass6"]),
            coverage("E10-style", len(valid_units), pass_counts["e10"]),
            coverage("m3.1-lane-A", len(valid_units), lane_consensus["A"]),
            coverage("m3.1-lane-B", len(valid_units), lane_consensus["B"]),
        ],
    }
    conflict_value = {
        "schema_version": "1.0",
        "chapter_id": chapter_id,
        "candidate_count": len(channels["candidate"]),
        "candidates": channels["candidate"],
    }
    lane_assignments = [
        {
            "fingerprint": fp,
            "lane": representative[fp]["lane"],
            "rubric_id": representative[fp]["rubric_id"],
            "delivery_channel": representative[fp]["channel"],
            "activation_status": "candidate_only" if representative[fp]["lane"] == "B" else "active_bounded",
        }
        for fp in consensus_fingerprints
    ]
    lane_report = {
        "schema_version": "m3.1-lane-report/v1",
        "chapter_id": chapter_id,
        "prompt_version": PROMPT_VERSION,
        "frozen_evaluation_unit": "same_chapter",
        "lanes": lane_metrics,
        "assignments": lane_assignments,
        "coverage_guard": {
            "source_unit_total": len(valid_units),
            "lane_A_scope_checked": len(valid_units),
            "lane_B_scope_checked": len(valid_units),
            "output_suppression_used": False,
        },
    }

    style_changes = 0
    for fp in consensus_fingerprints:
        row = representative[fp]
        if row["channel"] == "style" and row.get("suggested_text"):
            style_changes += changed_chars(
                anchor_map[row["source_unit_id"]]["display_quote"],
                row["suggested_text"],
            )
    e10 = {
        "changed_character_ratio": round(
            style_changes / packet["character_count_including_newlines"], 8
        ),
        "rejected_for_voice_count": None,
        "negative_example_false_positives": None,
    }

    write(output / "issues.json", {"schema_version": "3.0", "run_id": aggregate_run_id, "channels": channels})
    write(output / "coverage.json", coverage_value)
    write(output / "semantic-extraction.json", extraction)
    write(output / "conflict-candidates.json", conflict_value)
    write(output / "lane-report.json", lane_report)
    artifacts = {}
    for path in sorted(output.glob("*.json")):
        artifacts[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest = {
        "schema_version": "3.1",
        "phase": "M3.1",
        "chapter_id": chapter_id,
        "execution_status": "completed",
        "review_status": "author_side_complete_pending_independent_review",
        "source_sha256": packet["source_sha256"],
        "line_range": [packet["line_start"], packet["line_end"]],
        "character_count_including_newlines": packet["character_count_including_newlines"],
        "semantic_unit_count": len(valid_units),
        "run_ids": [run["run_id"] for run in runs],
        "model_ids": model_ids,
        "prompt_version": PROMPT_VERSION,
        "stability": overall_metric,
        "lane_summary": {
            lane: {
                "semantic_stability_rate": lane_metrics[lane]["semantic_stability_rate"],
                "threshold_status": lane_metrics[lane]["threshold_status"],
                "consensus_finding_count": lane_metrics[lane]["consensus_finding_count"],
                "activation_status": lane_metrics[lane]["activation_status"],
            }
            for lane in ["A", "B"]
        },
        "e10": e10,
        "output_artifacts": artifacts,
    }
    write(output / "run-manifest.json", manifest)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--packet", required=True, type=Path)
    parser.add_argument("--semantic-ledger", required=True, type=Path)
    parser.add_argument("--run", required=True, type=Path, action="append")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    if len(args.run) != 3:
        raise SystemExit("exactly three --run inputs are required")
    manifest = aggregate(
        read(args.packet), read(args.semantic_ledger),
        [read(path) for path in args.run], args.output,
    )
    if not args.quiet:
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
