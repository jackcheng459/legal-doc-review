#!/usr/bin/env python3
"""Deterministic M2 data foundations. Standard library only."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import mechanical_core as m1

VERSION = "2.2.0"
EVALUATION_ALGORITHM_VERSION = "evaluation-matching-v1"
SOURCE_UNIT_VERSION = m1.SOURCE_UNIT_VERSION
SOURCE_UNIT_KEY_FIELDS = (
    "file_path",
    "line_start",
    "line_end",
    "char_start",
    "char_end",
    "quote_hash",
)
FIVE_LAYERS = (
    "observed-events",
    "canonical-product-claims",
    "legal-source-registry",
    "editorial-policy",
    "unknown-or-unverified",
)
LAYER_ALLOWED_CLAIMS = {
    "observed-events": {"observed_behavior"},
    "canonical-product-claims": {"official_product_claim"},
    "legal-source-registry": {"normative_legal"},
    "editorial-policy": {"editorial_decision"},
    "unknown-or-unverified": {"historical_event", "author_recollection"},
}
MECHANICAL_TYPES = {"E1", "E2", "E3", "E4", "E5"}
SEMANTIC_ELIGIBLE_ZONES = {
    "prose", "heading", "list_item", "table_cell", "blockquote", "caption",
}
SEMANTIC_EXCLUDED_ZONES = {
    "source_quote", "prompt", "code", "command", "example_bad",
    "frontmatter", "bibliography", "unknown",
}
TERM_EXCLUDED_ZONES = {
    "code", "prompt", "command", "path", "ui_label", "source_quote",
    "example_bad", "frontmatter", "bibliography", "unknown",
}
if {"table_row", "table_cell"} & TERM_EXCLUDED_ZONES:
    raise RuntimeError("table text zones must remain terminology-eligible")
NUMBER_RE = re.compile(
    r"(?<![\w.])(?:[¥￥])?-?\d+(?:,\d{3})*(?:\.\d+)?"
    r"(?:%|元|万元|亿元|项|份|个|条|页|天|次|张|处)?"
)
DATE_RE = re.compile(
    r"(?:\d{4}[-/.年]\d{1,2}(?:[-/.月]\d{1,2}日?)?"
    r"|\d{1,2}月\d{1,2}日)"
)
VERSION_RE = re.compile(
    r"(?<![\w])(?:v)?\d+\.\d+(?:\.\d+)?(?:-[A-Za-z0-9.-]+)?",
    re.IGNORECASE,
)
REFERENCE_RE = re.compile(
    r"第\s*(?:[0-9]{1,3}|[一二三四五六七八九十百零两]+)\s*[章节条部分]"
)
COUNT_DECLARATION_RE = re.compile(
    r"(?:以下|共|一共)\s*([0-9]{1,3}|[一二三四五六七八九十百零两]+)\s*"
    r"(项|条|份|个|类|步|张|处)"
)
LIST_LINE_RE = re.compile(r"^\s*(?:[-+*]|\d+[.)、])\s+")


def _load_parser(script_dir: Path):
    path = script_dir / "parser_adapter.py"
    spec = importlib.util.spec_from_file_location("ldr_m2_parser_adapter", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load parser_adapter.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def canonical_source_units(
    ir: dict[str, Any], file_path: str
) -> list[dict[str, Any]]:
    return m1.canonical_source_units(ir, file_path)


def _sha_text(value: str) -> str:
    return m1.sha256_bytes(m1.normalize_issue_text(value).encode("utf-8"))


def _zone_view(block: dict[str, Any]) -> dict[str, Any]:
    zone = block["zone"]
    return {
        "primary_zone": zone["primary_zone"],
        "zone_tags": list(zone.get("zone_tags", [])),
        "zone_source": zone["zone_source"],
        "zone_confidence": zone["zone_confidence"],
    }


def _source_unit_for_line(
    source_units: Iterable[dict[str, Any]], line: int
) -> dict[str, Any] | None:
    candidates = [
        source_unit for source_unit in source_units
        if source_unit["source_span"]["line_start"] <= line
        <= source_unit["source_span"]["line_end"]
    ]
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda source_unit: (
            source_unit["source_span"]["line_end"]
            - source_unit["source_span"]["line_start"],
            source_unit["source_span"]["char_end"]
            - source_unit["source_span"]["char_start"],
        ),
    )


def build_anchor_index(
    ir: dict[str, Any], file_path: str
) -> tuple[dict[str, dict[str, Any]], dict[str, str], list[dict[str, Any]]]:
    source_units = canonical_source_units(ir, file_path)
    headings = m1.headings_from_ir(ir, None)
    hashes = [source_unit["quote_hash"] for source_unit in source_units]
    occurrence_counts: dict[str, int] = defaultdict(int)
    anchors: dict[str, dict[str, Any]] = {}
    quotes: dict[str, str] = {}
    for index, source_unit in enumerate(source_units):
        quote_hash = hashes[index]
        occurrence_counts[quote_hash] += 1
        span = source_unit["source_span"]
        anchors[source_unit["source_unit_id"]] = {
            "file_path": Path(file_path.replace("\\", "/")).as_posix(),
            "heading_path": m1.heading_path_for_line(
                headings, span["line_start"]
            ),
            "line_start": span["line_start"],
            "line_end": span["line_end"],
            "block_id": source_unit["representative_block_id"],
            "source_unit_id": source_unit["source_unit_id"],
            "representative_block_id": source_unit[
                "representative_block_id"
            ],
            "source_block_ids": list(source_unit["source_block_ids"]),
            "char_start": span["char_start"],
            "char_end": span["char_end"],
            "paragraph_hash": quote_hash,
            "quote_hash": quote_hash,
            "display_quote": m1.normalize_issue_text(
                source_unit["raw_text"]
            )[:120],
            "zone": _zone_view(source_unit),
            "previous_block_hash": hashes[index - 1] if index else None,
            "next_block_hash": (
                hashes[index + 1] if index + 1 < len(hashes) else None
            ),
            "occurrence_index": occurrence_counts[quote_hash],
        }
        quotes[source_unit["source_unit_id"]] = source_unit["raw_text"]
    return anchors, quotes, source_units


def _record(
    ledger_id: str,
    kind: str,
    value: str,
    normalized_value: str | None,
    anchor: dict[str, Any],
    *,
    source_pass: str = "pass2",
    status: str = "observed",
    requires_human: bool = False,
    metadata: dict[str, Any] | None = None,
    target_span: dict[str, int] | None = None,
    occurrence_index: int | None = None,
) -> dict[str, Any]:
    record = {
        "ledger_id": ledger_id,
        "record_kind": kind,
        "value": value,
        "normalized_value": normalized_value,
        "anchor": anchor,
        "source_pass": source_pass,
        "status": status,
        "requires_human": requires_human,
        "metadata": metadata or {},
    }
    if target_span is not None:
        record["target_span"] = target_span
    if occurrence_index is not None:
        record["occurrence_index"] = occurrence_index
    return record


def _target_span(
    source_unit: dict[str, Any], start: int, end: int
) -> dict[str, int]:
    base = source_unit["source_span"]["char_start"]
    return {"start": base + start, "end": base + end}


def _chinese_integer(value: str) -> int | None:
    if value.isdigit():
        return int(value)
    digits = {
        "零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
        "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
    }
    if value == "十":
        return 10
    if "百" in value:
        return None
    if "十" in value:
        left, right = value.split("十", 1)
        tens = digits.get(left, 1) if left else 1
        ones = digits.get(right, 0) if right else 0
        return tens * 10 + ones
    return digits.get(value)


def _following_list_count(lines: list[str], line_number: int) -> tuple[int, int | None]:
    index = line_number
    started = False
    count = 0
    first_line = None
    while index < len(lines):
        value = lines[index]
        if not value.strip() and not started:
            index += 1
            continue
        if LIST_LINE_RE.match(value):
            if first_line is None:
                first_line = index + 1
            started = True
            count += 1
            index += 1
            continue
        if started and (not value.strip() or value.startswith((" ", "\t"))):
            index += 1
            continue
        break
    return count, first_line


def build_ledgers(
    ir: dict[str, Any],
    text: str,
    file_path: str,
    run_id: str,
    source_sha256: str,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, str]]:
    anchors, quotes, source_units = build_anchor_index(ir, file_path)
    counters: dict[str, int] = defaultdict(int)
    match_occurrences: dict[tuple[str, str, str], int] = defaultdict(int)
    records: list[dict[str, Any]] = []

    def add(
        kind: str,
        prefix: str,
        value: str,
        source_unit: dict[str, Any],
        normalized: str | None = None,
        metadata: dict[str, Any] | None = None,
        *,
        relative_span: tuple[int, int] | None = None,
        absolute_span: tuple[int, int] | None = None,
    ) -> None:
        counters[prefix] += 1
        target_span = None
        occurrence_index = None
        if relative_span is not None:
            target_span = _target_span(source_unit, *relative_span)
        elif absolute_span is not None:
            target_span = {
                "start": absolute_span[0],
                "end": absolute_span[1],
            }
        if target_span is not None:
            occurrence_key = (
                source_unit["source_unit_id"],
                kind,
                value,
            )
            match_occurrences[occurrence_key] += 1
            occurrence_index = match_occurrences[occurrence_key]
        records.append(
            _record(
                f"{prefix}-{counters[prefix]:05d}",
                kind,
                value,
                normalized,
                anchors[source_unit["source_unit_id"]],
                metadata=metadata,
                target_span=target_span,
                occurrence_index=occurrence_index,
            )
        )

    for heading in m1.headings_from_ir(ir, None):
        source_unit = _source_unit_for_line(source_units, heading["line"])
        if source_unit:
            start = source_unit["raw_text"].find(heading["title"])
            add(
                "heading",
                "HEAD",
                heading["title"],
                source_unit,
                m1.normalize_issue_text(heading["title"]),
                {"level": heading["level"], "anchor": heading["anchor"]},
                relative_span=(
                    (start, start + len(heading["title"]))
                    if start >= 0 else None
                ),
            )

    for source_unit in source_units:
        raw = source_unit["raw_text"]
        for match in NUMBER_RE.finditer(raw):
            add(
                "number", "NUM", match.group(), source_unit,
                unicodedata.normalize("NFKC", match.group()).replace(",", ""),
                relative_span=match.span(),
            )
        for match in DATE_RE.finditer(raw):
            add(
                "date", "DATE", match.group(), source_unit,
                unicodedata.normalize("NFKC", match.group()),
                relative_span=match.span(),
            )
        for match in VERSION_RE.finditer(raw):
            add(
                "version", "VER", match.group(), source_unit,
                unicodedata.normalize("NFKC", match.group()).lower(),
                relative_span=match.span(),
            )
        for match in REFERENCE_RE.finditer(raw):
            add(
                "explicit_reference", "REF", match.group(), source_unit,
                re.sub(r"\s+", "", match.group()),
                relative_span=match.span(),
            )

    lines = text.split("\n")
    for source_unit in source_units:
        for match in COUNT_DECLARATION_RE.finditer(
            source_unit["raw_text"]
        ):
            expected = _chinese_integer(match.group(1))
            actual, first_line = _following_list_count(
                lines, source_unit["source_span"]["line_end"]
            )
            add(
                "list_count_declaration",
                "LIST",
                match.group(),
                source_unit,
                str(expected) if expected is not None else None,
                {
                    "unit": match.group(2),
                    "expected_count": expected,
                    "actual_count": actual if first_line is not None else None,
                    "first_list_line": first_line,
                },
                relative_span=match.span(),
            )

    inventory = m1.link_inventory(text)
    seen_links: set[tuple[str, int, int, str]] = set()
    for item in inventory:
        source_unit = _source_unit_for_line(source_units, item["line"])
        if not source_unit:
            continue
        key = (
            item["kind"],
            item["source_char_start"],
            item["source_char_end"],
            item["target"],
        )
        if key in seen_links:
            continue
        seen_links.add(key)
        add(
            item["kind"],
            "IMG" if item["kind"] == "image" else "LINK",
            item["target"],
            source_unit,
            item["target"].strip(),
            {"label": item["label"], "syntax": "markdown"},
            absolute_span=(
                item["source_char_start"],
                item["source_char_end"],
            ),
        )
    discovered_urls, _ = m1.discover_external_urls(
        ir, None, {"url_discovery": {"include_prompt_urls": False}}
    )
    for item in discovered_urls:
        key = (
            "link",
            item["source_char_start"],
            item["source_char_end"],
            item["url"],
        )
        if key in seen_links:
            continue
        source_unit = _source_unit_for_line(source_units, item["line"])
        if not source_unit:
            continue
        seen_links.add(key)
        add(
            "link",
            "LINK",
            item["url"],
            source_unit,
            item["url"].strip(),
            {"label": "", "syntax": item["syntax"]},
            absolute_span=(
                item["source_char_start"],
                item["source_char_end"],
            ),
        )

    records.sort(
        key=lambda row: (
            row["anchor"]["line_start"],
            row["record_kind"],
            row["ledger_id"],
        )
    )
    deterministic = {
        "schema_version": "2.0",
        "ledger_kind": "deterministic",
        "run_id": run_id,
        "source_sha256": source_sha256,
        "model_invoked": False,
        "records": records,
    }

    semantic_records = []
    sem_index = 0
    for source_unit in source_units:
        zone = source_unit["zone"]
        zones = {zone["primary_zone"], *zone.get("zone_tags", [])}
        if not (zones & SEMANTIC_ELIGIBLE_ZONES):
            continue
        if zones & SEMANTIC_EXCLUDED_ZONES:
            continue
        sem_index += 1
        semantic_records.append(
            _record(
                f"SEM-{sem_index:05d}",
                "semantic_preparation_block",
                source_unit["raw_text"],
                m1.normalize_issue_text(source_unit["raw_text"]),
                anchors[source_unit["source_unit_id"]],
                source_pass="m2-preparation",
                status="prepared",
                requires_human=True,
                metadata={
                    "extraction_status": "not_run",
                    "model_invoked": False,
                    "planned_object_types": [
                        "claim", "definition", "operation_step",
                        "risk_statement", "product_capability",
                        "legal_statement",
                    ],
                },
            )
        )
    semantic = {
        "schema_version": "2.0",
        "ledger_kind": "semantic_preparation",
        "run_id": run_id,
        "source_sha256": source_sha256,
        "model_invoked": False,
        "records": semantic_records,
    }
    return deterministic, semantic, quotes


def _term_pattern(value: str) -> re.Pattern[str]:
    escaped = re.escape(value)
    if re.fullmatch(r"[A-Za-z0-9_]+", value):
        return re.compile(
            rf"(?<![A-Za-z0-9_]){escaped}(?![A-Za-z0-9_])"
        )
    return re.compile(escaped)


def _term_occurrences(
    source_units: list[dict[str, Any]],
    anchors: dict[str, dict[str, Any]],
    value: str,
) -> dict[str, list[dict[str, Any]]]:
    included = []
    excluded = []
    pattern = _term_pattern(value)
    for source_unit in source_units:
        zones = {
            source_unit["zone"]["primary_zone"],
            *source_unit["zone"].get("zone_tags", []),
        }
        raw = source_unit["raw_text"]
        base = source_unit["source_span"]["char_start"]
        protected = [
            (
                span["char_start"] - base,
                span["char_end"] - base,
                span["zone"],
            )
            for span in source_unit["zone"].get("protected_spans", [])
        ]
        urls = [(*match.span(), "url") for match in m1.HTTP_URL_RE.finditer(raw)]
        block_reason = None
        for zone in sorted(zones):
            if zone in TERM_EXCLUDED_ZONES:
                block_reason = zone
                break
        for occurrence_index, match in enumerate(
            pattern.finditer(raw), 1
        ):
            reason = block_reason
            if reason is None:
                for left, right, span_zone in [*protected, *urls]:
                    if left < match.end() and match.start() < right:
                        reason = span_zone
                        break
            occurrence = {
                "form": value,
                "source_char_start": base + match.start(),
                "source_char_end": base + match.end(),
                "target_span": _target_span(
                    source_unit, match.start(), match.end()
                ),
                "occurrence_index": occurrence_index,
                "line": (
                    source_unit["source_span"]["line_start"]
                    + raw.count("\n", 0, match.start())
                ),
                "column_start": (
                    match.start()
                    - raw.rfind("\n", 0, match.start())
                ),
                "column_end": (
                    match.end()
                    - raw.rfind("\n", 0, match.start())
                ),
                "display_context": (
                    raw[max(0, match.start() - 45):match.start()]
                    + "【"
                    + raw[match.start():match.end()]
                    + "】"
                    + raw[match.end():match.end() + 45]
                ).replace("\n", " "),
                "location": anchors[source_unit["source_unit_id"]],
            }
            if reason is None:
                included.append(occurrence)
            else:
                occurrence["exclusion_reason"] = reason
                excluded.append(occurrence)
    return {"included": included, "excluded": excluded}


def build_drafts(
    ir: dict[str, Any],
    file_path: str,
    run_id: str,
    seeds: dict[str, Any] | None,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, list[dict[str, Any]]]]:
    seeds = seeds or {}
    anchors, _, source_units = build_anchor_index(ir, file_path)
    terminology_entries = []
    wordlist_entries = []
    term_locations: dict[str, list[dict[str, Any]]] = {}

    for index, seed in enumerate(seeds.get("terminology_candidates", []), 1):
        canonical = seed["canonical"]
        forms = [canonical, *seed.get("variants", [])]
        observed = []
        evidence = []
        evidence_occurrences = []
        excluded_occurrences = []
        for form in forms:
            scan = _term_occurrences(source_units, anchors, form)
            included = scan["included"]
            excluded = scan["excluded"]
            locations = [row["location"] for row in included]
            term_locations[form] = locations
            observed.append(
                {
                    "form": form,
                    "matching_source_unit_count": len(
                        {
                            row["location"]["source_unit_id"]
                            for row in included
                        }
                    ),
                    "occurrence_count": len(included),
                    "excluded_occurrence_count": len(excluded),
                }
            )
            evidence.extend(locations[:2])
            evidence_occurrences.extend(included[:5])
            excluded_occurrences.extend(excluded[:20])
        terminology_entries.append(
            {
                "draft_id": f"TERM-DRAFT-{index:04d}",
                "category": seed.get("category", "approved_term"),
                "proposed_value": canonical,
                "variants": list(seed.get("variants", [])),
                "canonical_ref": seed.get("canonical_ref"),
                "observed_forms": observed,
                "evidence_locations": evidence[:5],
                "evidence_occurrences": evidence_occurrences[:10],
                "excluded_occurrences": excluded_occurrences[:20],
                "rationale": seed.get("rationale", ""),
                "decision": seed.get("decision", "pending"),
                "activation_requirements": list(
                    seed.get("activation_requirements", [])
                ),
                "transform_to": seed.get("transform_to"),
            }
        )

    for index, seed in enumerate(seeds.get("wordlist_candidates", []), 1):
        value = seed["expression"]
        scan = _term_occurrences(source_units, anchors, value)
        included = scan["included"]
        excluded = scan["excluded"]
        locations = [row["location"] for row in included]
        wordlist_entries.append(
            {
                "draft_id": f"WORD-DRAFT-{index:04d}",
                "category": seed["category"],
                "proposed_value": value,
                "variants": list(seed.get("variants", [])),
                "canonical_ref": seed.get("canonical_ref"),
                "observed_forms": [
                    {
                        "form": value,
                        "matching_source_unit_count": len(
                            {
                                row["location"]["source_unit_id"]
                                for row in included
                            }
                        ),
                        "occurrence_count": len(included),
                        "excluded_occurrence_count": len(excluded),
                    }
                ],
                "evidence_locations": locations[:5],
                "evidence_occurrences": included[:5],
                "excluded_occurrences": excluded[:20],
                "rationale": seed.get("rationale", ""),
                "decision": seed.get("decision", "pending"),
                "activation_requirements": list(
                    seed.get("activation_requirements", [])
                ),
                "transform_to": seed.get("transform_to"),
            }
        )
    decisions = {
        row["decision"]
        for row in [*terminology_entries, *wordlist_entries]
    }
    draft_status = (
        "pending_user_confirmation"
        if decisions <= {"pending"}
        else "user_adjudicated_pending_independent_review"
    )
    terminology = {
        "schema_version": "2.2",
        "draft_kind": "terminology",
        "status": draft_status,
        "activated": False,
        "generated_from_run_id": run_id,
        "entries": terminology_entries,
    }
    wordlists = {
        "schema_version": "2.2",
        "draft_kind": "wordlists",
        "status": draft_status,
        "activated": False,
        "generated_from_run_id": run_id,
        "entries": wordlist_entries,
    }
    return terminology, wordlists, term_locations


def _candidate_fingerprint(
    rule_id: str,
    left: dict[str, Any],
    right: dict[str, Any],
) -> str:
    counterpart = [
        right["file_path"],
        list(right["heading_path"]),
        right["quote_hash"],
    ]
    return m1.issue_fingerprint_from_hash(
        rule_id,
        left["file_path"],
        left["heading_path"],
        left["quote_hash"],
        counterpart,
    )


def _candidate(
    rule_id: str,
    kind: str,
    relationship: str,
    left: dict[str, Any],
    right: dict[str, Any],
    reason: str,
    evidence_refs: list[str],
    confidence: str = "medium",
) -> dict[str, Any]:
    return {
        "candidate_id": "",
        "fingerprint": _candidate_fingerprint(rule_id, left, right),
        "rule_id": rule_id,
        "candidate_kind": kind,
        "relationship": relationship,
        "left": left,
        "right": right,
        "reason": reason,
        "evidence_refs": evidence_refs,
        "requires_human": True,
        "confidence": confidence,
        "source_pass": "pass5",
        "status": "pending",
    }


def _same_source_endpoint(
    left: dict[str, Any], right: dict[str, Any]
) -> bool:
    return all(
        left.get(field) == right.get(field)
        for field in (
            "file_path",
            "line_start",
            "line_end",
            "char_start",
            "char_end",
            "quote_hash",
        )
    )


def _source_anchor(
    record: dict[str, Any],
    text: str,
    source_units: list[dict[str, Any]],
    anchors: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    line_hint = record.get("line_hint")
    quote = record.get("quote")
    if line_hint is not None:
        source_unit = _source_unit_for_line(
            source_units, int(line_hint)
        )
        if source_unit is None:
            raise ValueError(
                f"source draft {record['source_id']} line_hint not found"
            )
        if quote and quote not in source_unit["raw_text"]:
            raise ValueError(
                f"source draft {record['source_id']} quote not found at line_hint"
            )
        return anchors[source_unit["source_unit_id"]]
    if quote:
        occurrence = int(record.get("occurrence_index", 1))
        start = -1
        cursor = 0
        for _ in range(occurrence):
            start = text.find(quote, cursor)
            if start < 0:
                raise ValueError(
                    f"source draft {record['source_id']} quote not found"
                )
            cursor = start + len(quote)
        line = text.count("\n", 0, start) + 1
        source_unit = _source_unit_for_line(source_units, line)
        if source_unit:
            return anchors[source_unit["source_unit_id"]]
    return None


def _nonempty(record: dict[str, Any], field: str) -> bool:
    value = record.get(field)
    return isinstance(value, str) and bool(value.strip())


def validate_source_record(
    record: dict[str, Any], layer: str
) -> list[str]:
    errors = []
    claim_kind = record.get("claim_kind")
    if layer not in LAYER_ALLOWED_CLAIMS:
        return [f"unknown source-of-truth layer: {layer}"]
    if claim_kind not in LAYER_ALLOWED_CLAIMS[layer]:
        errors.append(f"{claim_kind} is not allowed in layer {layer}")

    authority = record.get("authority_status")
    source_type = record.get("source_type")
    status = record.get("status")
    if claim_kind == "author_recollection":
        expected = {
            "authority_status": "recollection",
            "source_type": "author_recollection",
            "status": "unverified",
        }
        for field, value in expected.items():
            if record.get(field) != value:
                errors.append(f"author_recollection requires {field}={value}")
        notes = record.get("notes")
        if not isinstance(notes, str) or not notes.strip():
            errors.append("author_recollection requires non-empty notes")
        elif "凭记忆" not in notes or "未留档" not in notes:
            errors.append(
                "author_recollection notes must disclose 凭记忆 and 未留档"
            )
    elif claim_kind == "historical_event":
        if authority != "historical":
            errors.append(
                "historical_event requires authority_status=historical"
            )
        if source_type != "historical_record":
            errors.append(
                "historical_event requires source_type=historical_record"
            )
    elif claim_kind == "observed_behavior":
        if authority != "observed":
            errors.append(
                "observed_behavior requires authority_status=observed"
            )
        if source_type != "product_observation":
            errors.append(
                "observed_behavior requires source_type=product_observation"
            )
        for field in ("platform", "product_version", "as_of_date"):
            if not _nonempty(record, field):
                errors.append(f"observed_behavior requires non-empty {field}")
    elif claim_kind == "editorial_decision":
        if source_type != "user_decision":
            errors.append(
                "editorial_decision requires source_type=user_decision"
            )
        if status == "active" and authority != "user_confirmed":
            errors.append(
                "active editorial_decision requires authority_status=user_confirmed"
            )
        if (
            status == "pending_user_confirmation"
            and authority != "unverified"
        ):
            errors.append(
                "pending editorial_decision requires authority_status=unverified"
            )
    elif claim_kind in {"official_product_claim", "normative_legal"}:
        if source_type != "official_publication":
            errors.append(
                f"{claim_kind} requires source_type=official_publication"
            )
        if status == "unverified" and authority != "unverified":
            errors.append(
                f"unverified {claim_kind} requires authority_status=unverified"
            )
        if status == "active" and authority != "official":
            errors.append(
                f"active {claim_kind} requires authority_status=official"
            )
    return errors


def build_source_catalogs(
    ir: dict[str, Any],
    text: str,
    file_path: str,
    source_drafts: dict[str, Any] | None,
) -> dict[str, dict[str, Any]]:
    source_drafts = source_drafts or {"records": []}
    anchors, _, source_units = build_anchor_index(ir, file_path)
    catalogs = {
        layer: {
            "schema_version": "2.0",
            "layer": layer,
            "review_status": "author_side_complete_pending_independent_review",
            "records": [],
        }
        for layer in FIVE_LAYERS
    }
    for draft in source_drafts.get("records", []):
        layer = draft["layer"]
        if layer not in catalogs:
            raise ValueError(f"unknown source-of-truth layer: {layer}")
        record = {
            key: draft.get(key)
            for key in (
                "source_id", "claim_kind", "subject_key", "claim_value",
                "claim_text", "authority_status", "source_ref", "source_type",
                "platform", "product_version", "as_of_date", "valid_from",
                "valid_to", "conditions", "evidence_refs", "status", "notes",
            )
        }
        record["conditions"] = list(record.get("conditions") or [])
        record["evidence_refs"] = list(record.get("evidence_refs") or [])
        errors = validate_source_record(record, layer)
        if errors:
            raise ValueError(
                f"invalid source record {record.get('source_id')}: "
                + "; ".join(errors)
            )
        record["anchor"] = _source_anchor(
            draft, text, source_units, anchors
        )
        catalogs[layer]["records"].append(record)
    for catalog in catalogs.values():
        catalog["records"].sort(key=lambda row: row["source_id"])
    return catalogs


def source_truth_conflicts(
    catalogs: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    official = catalogs["canonical-product-claims"]["records"]
    observed = catalogs["observed-events"]["records"]
    candidates = []
    for left in official:
        for right in observed:
            if left["subject_key"] != right["subject_key"]:
                continue
            if left["claim_value"] == right["claim_value"]:
                continue
            if not left["anchor"] or not right["anchor"]:
                continue
            candidates.append(
                _candidate(
                    "m2-source-truth-official-vs-observed",
                    "source_truth_conflict",
                    "unresolved",
                    left["anchor"],
                    right["anchor"],
                    "官方产品表述与指定版本实测记录不一致；两者保留并交人工判断原因。",
                    [
                        f"source-of-truth:{left['source_id']}",
                        f"source-of-truth:{right['source_id']}",
                    ],
                    "high",
                )
            )
    return candidates


def build_conflict_candidates(
    deterministic: dict[str, Any],
    semantic: dict[str, Any],
    terminology: dict[str, Any],
    term_locations: dict[str, list[dict[str, Any]]],
    catalogs: dict[str, dict[str, Any]],
    *,
    limit: int = 200,
) -> dict[str, Any]:
    candidates: list[dict[str, Any]] = []
    for entry in terminology["entries"]:
        canonical = entry["proposed_value"]
        for variant in entry["variants"]:
            left_locations = term_locations.get(canonical, [])
            right_locations = term_locations.get(variant, [])
            if not left_locations or not right_locations:
                continue
            candidates.append(
                _candidate(
                    "m2-term-variant-cluster",
                    "term_variant_cluster",
                    "unresolved",
                    left_locations[0],
                    right_locations[0],
                    f"同一术语草稿同时观察到“{canonical}”与“{variant}”，需用户确认口径。",
                    [f"draft:{entry['draft_id']}"],
                )
            )

    duplicate_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in semantic["records"]:
        value = record["normalized_value"] or ""
        if len(value) >= 80:
            duplicate_groups[record["anchor"]["quote_hash"]].append(record)
    for group in duplicate_groups.values():
        if len(group) < 2:
            continue
        first = group[0]
        for other in group[1:]:
            if _same_source_endpoint(first["anchor"], other["anchor"]):
                continue
            candidates.append(
                _candidate(
                    "m2-exact-duplicate-block",
                    "exact_duplicate_block",
                    "unresolved",
                    first["anchor"],
                    other["anchor"],
                    "两个语义候选块的完整规范化文本相同，需人工判断是否为必要重复。",
                    [
                        f"ledger:{first['ledger_id']}",
                        f"ledger:{other['ledger_id']}",
                    ],
                    "high",
                )
            )

    label_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in deterministic["records"]:
        if record["record_kind"] != "link":
            continue
        label = m1.normalize_issue_text(record["metadata"].get("label", ""))
        if label:
            label_groups[label].append(record)
    for label, group in label_groups.items():
        by_target: dict[str, dict[str, Any]] = {}
        for record in group:
            by_target.setdefault(record["normalized_value"] or "", record)
        values = list(by_target.values())
        if len(values) > 1:
            candidates.append(
                _candidate(
                    "m2-reference-target-variance",
                    "reference_target_variance",
                    "unresolved",
                    values[0]["anchor"],
                    values[1]["anchor"],
                    f"相同链接标签“{label}”指向不同目标，需人工确认是否为作用域差异。",
                    [
                        f"ledger:{values[0]['ledger_id']}",
                        f"ledger:{values[1]['ledger_id']}",
                    ],
                )
            )

    for record in deterministic["records"]:
        if record["record_kind"] != "list_count_declaration":
            continue
        expected = record["metadata"].get("expected_count")
        actual = record["metadata"].get("actual_count")
        if expected is None or actual is None or expected == actual:
            continue
        candidates.append(
            _candidate(
                "m2-declared-count-mismatch-candidate",
                "declared_count_mismatch",
                "unresolved",
                record["anchor"],
                record["anchor"],
                f"声明数量为 {expected}，紧邻列表机械计数为 {actual}，需人工确认列表边界。",
                [f"ledger:{record['ledger_id']}"],
            )
        )

    candidates.extend(source_truth_conflicts(catalogs))
    unique = {}
    for candidate in candidates:
        unique.setdefault(candidate["fingerprint"], candidate)
    ordered = sorted(unique.values(), key=lambda row: row["fingerprint"])
    truncated = len(ordered) > limit
    ordered = ordered[:limit]
    for index, candidate in enumerate(ordered, 1):
        candidate["candidate_id"] = f"CONFLICT-{index:05d}"
    return {
        "schema_version": "2.0",
        "run_id": deterministic["run_id"],
        "candidate_count": len(ordered),
        "truncated": truncated,
        "candidates": ordered,
    }


def _issue_rows(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, list):
        return value
    if isinstance(value, dict) and isinstance(value.get("issues"), list):
        return value["issues"]
    raise ValueError("issue input must be an array or an object with issues")


def _dedupe_issues(
    rows: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[str]]:
    seen = {}
    duplicates = []
    for row in rows:
        fingerprint = row["fingerprint"]
        if fingerprint in seen:
            duplicates.append(fingerprint)
            continue
        seen[fingerprint] = row
    return list(seen.values()), sorted(set(duplicates))


def _mechanical_key(row: dict[str, Any]) -> tuple[Any, ...]:
    location = row["location"]
    return (
        row["rule_id"],
        Path(location["file_path"].replace("\\", "/")).as_posix(),
        location["line_start"],
        location["line_end"],
    )


def _semantic_potentials(
    row: dict[str, Any], references: list[dict[str, Any]]
) -> list[str]:
    location = row["location"]
    potentials = []
    for reference in references:
        ref_location = reference["location"]
        same_file = (
            Path(location["file_path"].replace("\\", "/")).as_posix()
            == Path(ref_location["file_path"].replace("\\", "/")).as_posix()
        )
        overlaps = not (
            location["line_end"] < ref_location["line_start"]
            or ref_location["line_end"] < location["line_start"]
        )
        same_claim = bool(
            set(row.get("evidence_refs", []))
            & set(reference.get("evidence_refs", []))
        )
        if same_file and (overlaps or same_claim):
            potentials.append(reference["issue_id"])
    return potentials


def evaluation_match(
    system_value: Any,
    reference_value: Any | None,
) -> dict[str, Any]:
    system_rows, system_duplicates = _dedupe_issues(
        _issue_rows(system_value)
    )
    if reference_value is None:
        return {
            "schema_version": "2.0",
            "algorithm_version": EVALUATION_ALGORITHM_VERSION,
            "execution_status": "not_run",
            "not_run_reason": "reference_set_not_provided",
            "matching_mode": "mechanical_auto_semantic_manual_one_to_one",
            "duplicate_system_fingerprints": system_duplicates,
            "duplicate_reference_fingerprints": [],
            "auto_matches": [],
            "manual_queue": [],
            "unmatched_system_issue_ids": [
                row["issue_id"] for row in system_rows
            ],
            "unmatched_reference_issue_ids": [],
            "metrics": {
                "system_unique": len(system_rows),
                "reference_unique": None,
                "auto_matches": 0,
                "manual_queue": 0,
            },
        }

    reference_rows, reference_duplicates = _dedupe_issues(
        _issue_rows(reference_value)
    )
    reference_by_key: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for row in reference_rows:
        if row.get("type") in MECHANICAL_TYPES:
            reference_by_key[_mechanical_key(row)].append(row)

    used_reference_ids = set()
    auto_matches = []
    manual_queue = []
    matched_system_ids = set()
    for row in system_rows:
        if row.get("type") in MECHANICAL_TYPES:
            available = [
                reference for reference in reference_by_key[_mechanical_key(row)]
                if reference["issue_id"] not in used_reference_ids
            ]
            if len(available) == 1:
                reference = available[0]
                used_reference_ids.add(reference["issue_id"])
                matched_system_ids.add(row["issue_id"])
                auto_matches.append(
                    {
                        "system_issue_id": row["issue_id"],
                        "reference_issue_id": reference["issue_id"],
                        "match_basis": "rule_id+file_path+line_start+line_end",
                        "confidence": "exact",
                    }
                )
            continue
        potentials = _semantic_potentials(row, reference_rows)
        manual_queue.append(
            {
                "system_issue_id": row["issue_id"],
                "potential_reference_issue_ids": potentials,
                "required_checks": [
                    "same_paragraph_or_claim",
                    "same_substantive_defect",
                    "materially_same_evidence_and_reason",
                    "one_to_one",
                ],
                "status": "pending",
            }
        )

    return {
        "schema_version": "2.0",
        "algorithm_version": EVALUATION_ALGORITHM_VERSION,
        "execution_status": "completed",
        "not_run_reason": None,
        "matching_mode": "mechanical_auto_semantic_manual_one_to_one",
        "duplicate_system_fingerprints": system_duplicates,
        "duplicate_reference_fingerprints": reference_duplicates,
        "auto_matches": auto_matches,
        "manual_queue": manual_queue,
        "unmatched_system_issue_ids": [
            row["issue_id"] for row in system_rows
            if row["issue_id"] not in matched_system_ids
        ],
        "unmatched_reference_issue_ids": [
            row["issue_id"] for row in reference_rows
            if row["issue_id"] not in used_reference_ids
        ],
        "metrics": {
            "system_unique": len(system_rows),
            "reference_unique": len(reference_rows),
            "auto_matches": len(auto_matches),
            "manual_queue": len(manual_queue),
        },
    }


def _package_hash(root: Path) -> str:
    files = sorted(
        path for path in root.rglob("*")
        if path.is_file()
        and "__pycache__" not in path.parts
        and path.suffix != ".pyc"
    )
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _input_descriptor(
    path: Path | None, approved_root: Path
) -> dict[str, Any]:
    if path is None:
        return {"provided": False, "logical_id": None, "sha256": None}
    resolved = path.resolve()
    try:
        logical_id = resolved.relative_to(approved_root).as_posix()
    except ValueError:
        logical_id = resolved.name
    return {
        "provided": True,
        "logical_id": logical_id,
        "sha256": m1.sha256_bytes(resolved.read_bytes()),
    }


def _artifact_hashes(output_dir: Path) -> dict[str, str]:
    return {
        path.relative_to(output_dir).as_posix(): m1.sha256_bytes(
            path.read_bytes()
        )
        for path in sorted(output_dir.rglob("*"))
        if path.is_file() and path.name != "m2-run-manifest.json"
    }


def build_source_units_document(
    ir: dict[str, Any],
    file_path: str,
    run_id: str,
    source_sha256: str,
) -> dict[str, Any]:
    units = canonical_source_units(ir, file_path)
    alias_groups = [
        unit for unit in units if len(unit["source_block_ids"]) > 1
    ]
    return {
        "schema_version": "1.0",
        "source_unit_version": SOURCE_UNIT_VERSION,
        "run_id": run_id,
        "source_sha256": source_sha256,
        "grouping_key_fields": list(SOURCE_UNIT_KEY_FIELDS),
        "metrics": {
            "canonical_source_units": len(units),
            "merged_alias_groups": len(alias_groups),
            "removed_alias_records": sum(
                len(unit["source_block_ids"]) - 1
                for unit in alias_groups
            ),
        },
        "units": units,
    }


def _coverage_scope(
    coverage_document: dict[str, Any], check_id: str
) -> tuple[int, str | None]:
    matches = [
        row for row in coverage_document.get("checks", [])
        if row.get("check_id") == check_id
    ]
    if len(matches) != 1:
        raise ValueError(
            f"coverage check {check_id!r} must occur exactly once"
        )
    row = matches[0]
    scope_total = row.get("scope_total")
    if not isinstance(scope_total, int) or scope_total < 0:
        raise ValueError(f"coverage check {check_id!r} has invalid scope")
    return scope_total, row.get("scope_unit")


def build_m22_comparison(
    ir: dict[str, Any],
    text: str,
    file_path: str,
    source_units: dict[str, Any],
    deterministic: dict[str, Any],
    semantic: dict[str, Any],
    conflicts: dict[str, Any],
    baseline_coverage: dict[str, Any],
    current_coverage: dict[str, Any],
) -> dict[str, Any]:
    """Reconcile the legacy leaf-block view with source-unit-v1."""
    leaf_blocks = list(m1.leaf_blocks(ir["blocks"]))

    def semantic_eligible(block: dict[str, Any]) -> bool:
        zone = block["zone"]
        zones = {zone["primary_zone"], *zone.get("zone_tags", [])}
        return bool(zones & SEMANTIC_ELIGIBLE_ZONES) and not bool(
            zones & SEMANTIC_EXCLUDED_ZONES
        )

    before_by_kind: dict[str, int] = {
        "heading": len(m1.headings_from_ir(ir, None)),
        "number": 0,
        "date": 0,
        "version": 0,
        "explicit_reference": 0,
        "list_count_declaration": 0,
        "image": 0,
        "link": 0,
    }
    patterns = {
        "number": NUMBER_RE,
        "date": DATE_RE,
        "version": VERSION_RE,
        "explicit_reference": REFERENCE_RE,
        "list_count_declaration": COUNT_DECLARATION_RE,
    }
    for block in leaf_blocks:
        raw = block["raw_text"]
        for kind, pattern in patterns.items():
            before_by_kind[kind] += sum(1 for _ in pattern.finditer(raw))

    legacy_seen_links: set[tuple[str, int, str]] = set()
    for item in m1.link_inventory(text):
        key = (item["kind"], item["line"], item["target"])
        if key in legacy_seen_links:
            continue
        legacy_seen_links.add(key)
        before_by_kind[item["kind"]] += 1
    discovered_urls, _ = m1.discover_external_urls(
        ir, None, {"url_discovery": {"include_prompt_urls": False}}
    )
    for item in discovered_urls:
        key = ("link", item["line"], item["url"])
        if key in legacy_seen_links:
            continue
        legacy_seen_links.add(key)
        before_by_kind["link"] += 1

    after_by_kind: dict[str, int] = defaultdict(int)
    for record in deterministic["records"]:
        after_by_kind[record["record_kind"]] += 1
    all_kinds = tuple(before_by_kind)
    deterministic_by_kind = {
        kind: {
            "before": before_by_kind[kind],
            "after": after_by_kind[kind],
            "difference": before_by_kind[kind] - after_by_kind[kind],
        }
        for kind in all_kinds
    }

    alias_removed_by_kind: dict[str, int] = {
        "number": 0,
        "date": 0,
        "version": 0,
        "explicit_reference": 0,
    }
    alias_distribution: dict[int, int] = defaultdict(int)
    for unit in source_units["units"]:
        removed_aliases = len(unit["source_block_ids"]) - 1
        if removed_aliases <= 0:
            continue
        alias_distribution[removed_aliases] += 1
        for kind in alias_removed_by_kind:
            alias_removed_by_kind[kind] += (
                sum(1 for _ in patterns[kind].finditer(unit["raw_text"]))
                * removed_aliases
            )

    legacy_semantic = [block for block in leaf_blocks if semantic_eligible(block)]
    duplicate_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for block in legacy_semantic:
        normalized = m1.normalize_issue_text(block["raw_text"])
        if len(normalized) >= 80:
            duplicate_groups[_sha_text(block["raw_text"])].append(block)
    legacy_duplicate_candidates: dict[
        str, tuple[dict[str, Any], dict[str, Any]]
    ] = {}
    normalized_path = Path(file_path.replace("\\", "/")).as_posix()
    headings = m1.headings_from_ir(ir, None)
    for quote_hash, group in duplicate_groups.items():
        if len(group) < 2:
            continue
        first = group[0]
        first_span = first["source_span"]
        first_anchor = {
            "file_path": normalized_path,
            "heading_path": m1.heading_path_for_line(
                headings, first_span["line_start"]
            ),
            "line_start": first_span["line_start"],
            "line_end": first_span["line_end"],
            "char_start": first_span.get("char_start", 0),
            "char_end": first_span.get("char_end", len(first["raw_text"])),
            "quote_hash": quote_hash,
        }
        for other in group[1:]:
            other_span = other["source_span"]
            other_anchor = {
                "file_path": normalized_path,
                "heading_path": m1.heading_path_for_line(
                    headings, other_span["line_start"]
                ),
                "line_start": other_span["line_start"],
                "line_end": other_span["line_end"],
                "char_start": other_span.get("char_start", 0),
                "char_end": other_span.get(
                    "char_end", len(other["raw_text"])
                ),
                "quote_hash": quote_hash,
            }
            fingerprint = _candidate_fingerprint(
                "m2-exact-duplicate-block",
                first_anchor,
                other_anchor,
            )
            legacy_duplicate_candidates.setdefault(
                fingerprint, (first_anchor, other_anchor)
            )
    exact_before = len(legacy_duplicate_candidates)
    same_endpoint_before = sum(
        1
        for left, right in legacy_duplicate_candidates.values()
        if _same_source_endpoint(left, right)
    )

    exact_after_rows = [
        row for row in conflicts["candidates"]
        if row["candidate_kind"] == "exact_duplicate_block"
    ]
    same_endpoint_after = sum(
        1 for row in exact_after_rows
        if _same_source_endpoint(row["left"], row["right"])
    )
    removed_alias_total = source_units["metrics"]["removed_alias_records"]
    alias_distribution_total = sum(
        removed_count * group_count
        for removed_count, group_count in alias_distribution.items()
    )
    deterministic_difference = sum(before_by_kind.values()) - sum(
        after_by_kind.values()
    )
    deterministic_alias_difference = sum(alias_removed_by_kind.values())
    semantic_before = len(legacy_semantic)
    semantic_after = len(semantic["records"])
    coverage_checks = {
        "typography": "E2-repeated-punctuation",
        "external_url_discovery": "external-url-discovery",
        "heading": "E1-heading-level",
        "table": "E5-table-shape",
    }
    coverage_scopes: dict[str, dict[str, Any]] = {}
    for label, check_id in coverage_checks.items():
        before, before_unit = _coverage_scope(baseline_coverage, check_id)
        after, after_unit = _coverage_scope(current_coverage, check_id)
        coverage_scopes[label] = {
            "check_id": check_id,
            "before": before,
            "after": after,
            "before_scope_unit": before_unit,
            "after_scope_unit": after_unit,
        }
    assertions = {
        "six_field_grouping_key": (
            source_units["grouping_key_fields"] == list(SOURCE_UNIT_KEY_FIELDS)
        ),
        "source_alias_distribution_reconciled": (
            alias_distribution_total == removed_alias_total
        ),
        "deterministic_difference_reconciled": (
            deterministic_difference == deterministic_alias_difference
            and all(
                deterministic_by_kind[kind]["difference"]
                == alias_removed_by_kind[kind]
                for kind in alias_removed_by_kind
            )
        ),
        "semantic_one_record_per_source_unit": (
            len(
                {
                    row["anchor"]["source_unit_id"]
                    for row in semantic["records"]
                }
            )
            == semantic_after
        ),
        "semantic_difference_reconciled": (
            semantic_before - semantic_after == removed_alias_total
        ),
        "same_endpoint_candidates_eliminated": same_endpoint_after == 0,
        "structural_scope_unchanged": (
            coverage_scopes["heading"]["before"]
            == coverage_scopes["heading"]["after"]
            and coverage_scopes["table"]["before"]
            == coverage_scopes["table"]["after"]
        ),
    }
    assertions["passed"] = all(assertions.values())
    return {
        "schema_version": "1.0",
        "view_transition": {
            "before": "leaf-block-v1",
            "after": SOURCE_UNIT_VERSION,
        },
        "source_units": {
            "leaf_block_records": len(leaf_blocks),
            "canonical_source_units": source_units["metrics"][
                "canonical_source_units"
            ],
            "merged_alias_groups": source_units["metrics"][
                "merged_alias_groups"
            ],
            "removed_alias_records": removed_alias_total,
            "grouping_key_fields": list(SOURCE_UNIT_KEY_FIELDS),
            "alias_group_removed_record_distribution": {
                str(key): value
                for key, value in sorted(alias_distribution.items())
            },
            "distribution_removed_total": alias_distribution_total,
        },
        "coverage": {
            "source_text": {
                "typography": {
                    **coverage_scopes["typography"],
                },
                "external_url_discovery": {
                    **coverage_scopes["external_url_discovery"],
                },
            },
            "structural": {
                "heading": {**coverage_scopes["heading"]},
                "table": {**coverage_scopes["table"]},
            },
        },
        "semantic_preparation": {
            "before": semantic_before,
            "after": semantic_after,
            "difference": semantic_before - semantic_after,
        },
        "conflicts": {
            "exact_duplicate": {
                "before": exact_before,
                "after": len(exact_after_rows),
            },
            "same_endpoint": {
                "before": same_endpoint_before,
                "after": same_endpoint_after,
            },
        },
        "deterministic": {
            "before": sum(before_by_kind.values()),
            "after": sum(after_by_kind.values()),
            "difference": deterministic_difference,
            "by_kind": deterministic_by_kind,
            "alias_removed_by_kind": alias_removed_by_kind,
            "alias_removed_total": deterministic_alias_difference,
        },
        "assertions": assertions,
    }


def _report(
    run_id: str,
    source_units: dict[str, Any],
    deterministic: dict[str, Any],
    semantic: dict[str, Any],
    conflicts: dict[str, Any],
    catalogs: dict[str, dict[str, Any]],
    terminology: dict[str, Any],
    wordlists: dict[str, Any],
    matching: dict[str, Any],
    comparison: dict[str, Any],
) -> str:
    counts: dict[str, int] = defaultdict(int)
    for record in deterministic["records"]:
        counts[record["record_kind"]] += 1
    lines = [
        "# M2.2 数据基础运行报告",
        "",
        "- 状态：`author_side_complete_pending_independent_review`",
        f"- run_id：`{run_id}`",
        "- 网络：`disabled`",
        "- LLM 调用：`false`",
        "- M3 语义审校：`not_run`",
        (
            "- source unit："
            f"`{source_units['source_unit_version']}`"
        ),
        (
            "- canonical source units："
            f"{source_units['metrics']['canonical_source_units']}"
        ),
        (
            "- merged alias groups："
            f"{source_units['metrics']['merged_alias_groups']}"
        ),
        (
            "- removed alias records："
            f"{source_units['metrics']['removed_alias_records']}"
        ),
        f"- 确定性台账记录：{len(deterministic['records'])}",
        f"- 语义台账准备块：{len(semantic['records'])}",
        f"- 冲突候选：{conflicts['candidate_count']}",
        f"- 术语草稿：{len(terminology['entries'])}",
        f"- 词表草稿：{len(wordlists['entries'])}",
        "",
        "## 修改范围与运行断言",
        "",
        "- 引入 `source-unit-v1`，仅合并六字段 endpoint 全部一致的 IR alias。",
        "- 将 source-text coverage、确定性台账、语义准备、术语证据与冲突候选对齐 canonical source units。",
        "- 保留 heading、table 等 structural view，不修改 Frozen Corpus，不激活 profile，不运行 M3。",
        (
            "- 运行时对账断言："
            f"`{'passed' if comparison['assertions']['passed'] else 'failed'}`"
        ),
        "",
        "## M2.1 → M2.2 数量变化",
        "",
        "| 指标 | before | after | difference |",
        "|---|---:|---:|---:|",
        (
            "| deterministic ledger | "
            f"{comparison['deterministic']['before']} | "
            f"{comparison['deterministic']['after']} | "
            f"{comparison['deterministic']['difference']} |"
        ),
        (
            "| semantic preparation | "
            f"{comparison['semantic_preparation']['before']} | "
            f"{comparison['semantic_preparation']['after']} | "
            f"{comparison['semantic_preparation']['difference']} |"
        ),
        (
            "| exact duplicate candidate | "
            f"{comparison['conflicts']['exact_duplicate']['before']} | "
            f"{comparison['conflicts']['exact_duplicate']['after']} | "
            f"{comparison['conflicts']['exact_duplicate']['before'] - comparison['conflicts']['exact_duplicate']['after']} |"
        ),
        (
            "| same-endpoint candidate | "
            f"{comparison['conflicts']['same_endpoint']['before']} | "
            f"{comparison['conflicts']['same_endpoint']['after']} | "
            f"{comparison['conflicts']['same_endpoint']['before'] - comparison['conflicts']['same_endpoint']['after']} |"
        ),
        "",
        "## Coverage 双视图",
        "",
        "| check | view | before | after |",
        "|---|---|---:|---:|",
        (
            "| typography | source-text | "
            f"{comparison['coverage']['source_text']['typography']['before']} | "
            f"{comparison['coverage']['source_text']['typography']['after']} |"
        ),
        (
            "| external-url-discovery | source-text | "
            f"{comparison['coverage']['source_text']['external_url_discovery']['before']} | "
            f"{comparison['coverage']['source_text']['external_url_discovery']['after']} |"
        ),
        (
            "| heading | structural | "
            f"{comparison['coverage']['structural']['heading']['before']} | "
            f"{comparison['coverage']['structural']['heading']['after']} |"
        ),
        (
            "| table | structural | "
            f"{comparison['coverage']['structural']['table']['before']} | "
            f"{comparison['coverage']['structural']['table']['after']} |"
        ),
        "",
        "## 差额对账",
        "",
        (
            "- source alias："
            f"{comparison['source_units']['leaf_block_records']} - "
            f"{comparison['source_units']['canonical_source_units']} = "
            f"{comparison['source_units']['removed_alias_records']}；"
            "与 merged group 分布加总一致。"
        ),
        (
            "- deterministic："
            f"{comparison['deterministic']['before']} - "
            f"{comparison['deterministic']['after']} = "
            f"{comparison['deterministic']['difference']}；"
            "与 table-cell alias 引起的 number/date/version/explicit_reference "
            f"移除总数 {comparison['deterministic']['alias_removed_total']} 一致。"
        ),
        (
            "- semantic preparation："
            f"{comparison['semantic_preparation']['before']} - "
            f"{comparison['semantic_preparation']['after']} = "
            f"{comparison['semantic_preparation']['difference']}；"
            "等于 removed alias records。"
        ),
        "",
        "## 确定性台账",
        "",
        "| record_kind | count |",
        "|---|---:|",
    ]
    for kind in (
        "number", "date", "version", "heading", "explicit_reference",
        "list_count_declaration", "image", "link",
    ):
        lines.append(f"| {kind} | {counts[kind]} |")
    lines.extend(
        [
            "",
            "## Source of truth 五层",
            "",
            "| layer | records |",
            "|---|---:|",
        ]
    )
    for layer in FIVE_LAYERS:
        lines.append(f"| {layer} | {len(catalogs[layer]['records'])} |")
    lines.extend(
        [
            "",
            "## Evaluation matching",
            "",
            f"- execution_status：`{matching['execution_status']}`",
            f"- not_run_reason：`{matching['not_run_reason']}`",
            "",
            "## 边界",
            "",
            "- 语义台账只登记待抽取块，不含任何 LLM 生成 claim。",
            "- 冲突候选不等于实质矛盾，全部待人工裁决。",
            "- 术语与词表裁决均未激活，须先完成 M2.2 独立复审。",
            "- official 与 observed 分库存放，任何冲突都不自动覆盖。",
            "",
            "## 未解决事项",
            "",
            "- M2.2 尚待独立增量复审与用户终裁。",
            "- reference issue set 未提供，evaluation matching 保持 `not_run`。",
            "- profile update diff 未生成，M3 未启动。",
            "",
        ]
    )
    return "\n".join(lines)


def run_m2_pipeline(
    input_path: Path,
    output_dir: Path,
    parser_config_path: Path,
    root: Path,
    *,
    source_drafts_path: Path | None = None,
    draft_seeds_path: Path | None = None,
    system_issues_path: Path | None = None,
    reference_issues_path: Path | None = None,
    baseline_coverage_path: Path,
    current_coverage_path: Path,
) -> dict[str, Any]:
    started = datetime.now(timezone.utc).isoformat()
    source = input_path.resolve()
    approved_root = root.resolve()
    source.relative_to(approved_root)
    output_dir.mkdir(parents=True, exist_ok=True)
    raw = source.read_bytes()
    text = raw.decode("utf-8")
    normalized = m1.normalize_lf(text)
    source_hash = m1.sha256_bytes(raw)
    run_id = (
        f"m2-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-"
        f"{source_hash[:8]}"
    )
    parser_config = m1.read_json(parser_config_path)
    baseline_coverage = m1.read_json(baseline_coverage_path)
    current_coverage = m1.read_json(current_coverage_path)
    parser = _load_parser(Path(__file__).parent)
    file_path = m1.display_path(source, approved_root)
    ir = parser.parse_document(
        text,
        file_path=file_path,
        config=parser_config,
        source_sha256=source_hash,
    )
    if ir["coverage"]["execution_status"] != "completed":
        raise RuntimeError(
            ir["coverage"].get("degraded_reason") or "parser did not complete"
        )

    source_units = build_source_units_document(
        ir, file_path, run_id, source_hash
    )
    deterministic, semantic, _ = build_ledgers(
        ir, normalized, file_path, run_id, source_hash
    )
    seeds = (
        m1.read_json(draft_seeds_path) if draft_seeds_path else None
    )
    terminology, wordlists, term_locations = build_drafts(
        ir, file_path, run_id, seeds
    )
    source_drafts = (
        m1.read_json(source_drafts_path) if source_drafts_path else None
    )
    catalogs = build_source_catalogs(
        ir, normalized, file_path, source_drafts
    )
    conflicts = build_conflict_candidates(
        deterministic, semantic, terminology, term_locations, catalogs
    )
    comparison = build_m22_comparison(
        ir,
        normalized,
        file_path,
        source_units,
        deterministic,
        semantic,
        conflicts,
        baseline_coverage,
        current_coverage,
    )
    system_value = (
        m1.read_json(system_issues_path)
        if system_issues_path
        else {"issues": []}
    )
    reference_value = (
        m1.read_json(reference_issues_path)
        if reference_issues_path
        else None
    )
    matching = evaluation_match(system_value, reference_value)

    m1.write_json(
        output_dir / "canonical-source-units.json", source_units
    )
    m1.write_json(output_dir / "deterministic-ledger.json", deterministic)
    m1.write_json(output_dir / "semantic-ledger-preparation.json", semantic)
    m1.write_json(output_dir / "conflict-candidates.json", conflicts)
    m1.write_json(output_dir / "m2.1-to-m2.2-comparison.json", comparison)
    m1.write_json(output_dir / "terminology-draft.json", terminology)
    m1.write_json(output_dir / "wordlists-draft.json", wordlists)
    m1.write_json(output_dir / "evaluation-matching.json", matching)
    source_dir = output_dir / "source-of-truth"
    source_dir.mkdir(parents=True, exist_ok=True)
    for layer, catalog in catalogs.items():
        m1.write_json(source_dir / f"{layer}.json", catalog)

    report_path = output_dir / "report.md"
    report_path.write_text(
        _report(
            run_id, source_units, deterministic, semantic, conflicts, catalogs,
            terminology, wordlists, matching, comparison,
        ),
        encoding="utf-8",
    )
    ended = datetime.now(timezone.utc).isoformat()
    manifest = {
        "schema_version": "2.2",
        "run_id": run_id,
        "phase": "M2.2",
        "execution_status": "completed",
        "review_status": "author_side_complete_pending_independent_review",
        "input_hash": source_hash,
        "input_path": file_path,
        "parser_config_hash": m1.sha256_bytes(
            m1.canonical_json_bytes(parser_config)
        ),
        "inputs": {
            "manuscript": _input_descriptor(source, approved_root),
            "parser_config": _input_descriptor(
                parser_config_path, approved_root
            ),
            "source_drafts": _input_descriptor(
                source_drafts_path, approved_root
            ),
            "draft_seeds": _input_descriptor(
                draft_seeds_path, approved_root
            ),
            "system_issues": _input_descriptor(
                system_issues_path, approved_root
            ),
            "reference_issues": _input_descriptor(
                reference_issues_path, approved_root
            ),
            "baseline_coverage": _input_descriptor(
                baseline_coverage_path, approved_root
            ),
            "current_coverage": _input_descriptor(
                current_coverage_path, approved_root
            ),
        },
        "skill_version": VERSION,
        "source_unit_version": SOURCE_UNIT_VERSION,
        "skill_hash": _package_hash(Path(__file__).parent.parent),
        "network_mode": "disabled",
        "model_invoked": False,
        "m3_semantic_review": "not_run",
        "started_at": started,
        "ended_at": ended,
        "python_version": __import__("sys").version.split()[0],
        "line_metrics": m1.logical_line_metrics(text),
        "outputs": {
            "canonical_source_units": source_units["metrics"][
                "canonical_source_units"
            ],
            "merged_alias_groups": source_units["metrics"][
                "merged_alias_groups"
            ],
            "removed_alias_records": source_units["metrics"][
                "removed_alias_records"
            ],
            "deterministic_records": len(deterministic["records"]),
            "semantic_preparation_records": len(semantic["records"]),
            "conflict_candidates": conflicts["candidate_count"],
            "source_truth_records": sum(
                len(catalog["records"]) for catalog in catalogs.values()
            ),
            "terminology_drafts": len(terminology["entries"]),
            "wordlist_drafts": len(wordlists["entries"]),
            "evaluation_status": matching["execution_status"],
        },
        "output_artifacts": _artifact_hashes(output_dir),
    }
    m1.write_json(output_dir / "m2-run-manifest.json", manifest)
    return manifest
