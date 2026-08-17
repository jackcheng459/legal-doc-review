#!/usr/bin/env python3
"""Deterministic M1 review core. Standard library only."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import unquote

VERSION = "1.1.2"
LINE_COUNT_ALGORITHM_VERSION = "logical-lines-v1"
FINGERPRINT_ALGORITHM_VERSION = "endpoint-v1"
SOURCE_UNIT_VERSION = "source-unit-v1"
SAFE_ERROR_ZONES = {
    "prose", "heading", "list_item", "table_cell", "blockquote",
    "source_quote", "caption", "bibliography", "editor_note",
}
LINK_RE = re.compile(r"(?P<image>!)?\[(?P<label>[^\]]*)\]\((?P<target>[^)\n]+)\)")
HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
FENCE_RE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})(.*)$")
REPEATED_PUNCT_RE = re.compile(r"(，，|。。|；；|：：|？？|！！)")
HTTP_URL_RE = re.compile(r"""https?://[^\s<>()\[\]{}"'`]+""", re.IGNORECASE)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.write_bytes(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8") + b"\n")


def load_parser(script_dir: Path):
    path = script_dir / "parser_adapter.py"
    spec = importlib.util.spec_from_file_location("ldr_parser_adapter", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load parser_adapter.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def normalize_lf(text: str) -> str:
    if text.startswith("\ufeff"):
        text = text[1:]
    return text.replace("\r\n", "\n").replace("\r", "\n")


def normalize_issue_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r"\s+", " ", text).strip()


def logical_line_metrics(text: str) -> dict[str, Any]:
    breaks = len(re.findall(r"\r\n|\r|\n", text))
    ends_with_newline = text.endswith(("\r", "\n"))
    logical = 0 if text == "" else (breaks if ends_with_newline else breaks + 1)
    return {
        "newline_sequence_count": breaks,
        "logical_line_count": logical,
        "ends_with_newline": ends_with_newline,
        "line_count_algorithm_version": LINE_COUNT_ALGORITHM_VERSION,
    }


def issue_endpoint(file_path: str, heading_path: list[str], quote: str) -> list[Any]:
    normalized_path = Path(file_path.replace("\\", "/")).as_posix()
    quote_hash = sha256_bytes(normalize_issue_text(quote).encode("utf-8"))
    return [normalized_path, list(heading_path), quote_hash]


def issue_fingerprint(
    rule_id: str,
    file_path: str,
    heading_path: list[str],
    quote: str,
    counterpart: dict[str, Any] | None = None,
) -> str:
    endpoint = issue_endpoint(file_path, heading_path, quote)
    if counterpart is None:
        payload = [rule_id, endpoint]
    else:
        endpoints = [
            endpoint,
            issue_endpoint(
                counterpart["file_path"],
                counterpart.get("heading_path", []),
                counterpart.get("quote", ""),
            ),
        ]
        endpoints.sort(key=lambda row: canonical_json_bytes(row))
        payload = [rule_id, endpoints]
    return sha256_bytes(canonical_json_bytes(payload))


def issue_fingerprint_from_hash(
    rule_id: str,
    file_path: str,
    heading_path: list[str],
    quote_hash: str,
    counterpart_endpoint: list[Any] | None = None,
) -> str:
    endpoint = [Path(file_path.replace("\\", "/")).as_posix(), list(heading_path), quote_hash]
    if counterpart_endpoint is None:
        payload = [rule_id, endpoint]
    else:
        endpoints = [endpoint, counterpart_endpoint]
        endpoints.sort(key=lambda row: canonical_json_bytes(row))
        payload = [rule_id, endpoints]
    return sha256_bytes(canonical_json_bytes(payload))


def source_format(text: str) -> str:
    lf = text.count("\n") - text.count("\r\n")
    crlf = text.count("\r\n")
    cr = text.count("\r") - crlf
    kinds = sum(bool(n) for n in (lf, crlf, cr))
    if kinds > 1:
        return "MIXED"
    if crlf:
        return "CRLF"
    if cr:
        return "CR"
    return "LF"


def line_offsets(text: str) -> list[int]:
    offsets = [0]
    for match in re.finditer("\n", text):
        offsets.append(match.end())
    return offsets


def line_number(text: str, char_offset: int) -> int:
    return text.count("\n", 0, char_offset) + 1


def walk_blocks(blocks: Iterable[dict[str, Any]]) -> Iterable[dict[str, Any]]:
    for block in blocks:
        yield block
        yield from walk_blocks(block.get("children", []))


def leaf_blocks(blocks: Iterable[dict[str, Any]]) -> Iterable[dict[str, Any]]:
    for block in walk_blocks(blocks):
        if not block.get("children"):
            yield block


def canonical_source_units(
    ir: dict[str, Any], file_path: str
) -> list[dict[str, Any]]:
    """Merge IR aliases that point to the same source-text endpoint."""
    normalized_path = Path(file_path.replace("\\", "/")).as_posix()
    units: list[dict[str, Any]] = []
    by_key: dict[tuple[Any, ...], dict[str, Any]] = {}
    for block in leaf_blocks(ir["blocks"]):
        raw_text = block["raw_text"]
        original_span = block["source_span"]
        span = {
            "line_start": original_span["line_start"],
            "line_end": original_span["line_end"],
            "char_start": original_span.get("char_start", 0),
            "char_end": original_span.get("char_end", len(raw_text)),
        }
        quote_hash = sha256_bytes(
            normalize_issue_text(raw_text).encode("utf-8")
        )
        key = (
            normalized_path,
            span["line_start"],
            span["line_end"],
            span["char_start"],
            span["char_end"],
            quote_hash,
        )
        unit = by_key.get(key)
        zone = block["zone"]
        if unit is None:
            unit = {
                "source_unit_id": f"SU-{len(units) + 1:05d}",
                "representative_block_id": block["block_id"],
                "source_block_ids": [block["block_id"]],
                "source_block_types": [block["type"]],
                "file_path": normalized_path,
                "raw_text": raw_text,
                "quote_hash": quote_hash,
                "source_span": dict(span),
                "zone": {
                    "primary_zone": zone["primary_zone"],
                    "zone_tags": sorted(set(zone.get("zone_tags", []))),
                    "zone_source": zone.get("zone_source", "ast"),
                    "zone_confidence": zone.get(
                        "zone_confidence", "high"
                    ),
                    "protected_spans": [
                        dict(item)
                        for item in zone.get("protected_spans", [])
                    ],
                },
            }
            by_key[key] = unit
            units.append(unit)
            continue
        unit["source_block_ids"].append(block["block_id"])
        if block["type"] not in unit["source_block_types"]:
            unit["source_block_types"].append(block["type"])
        unit["zone"]["zone_tags"] = sorted(
            {
                *unit["zone"]["zone_tags"],
                *zone.get("zone_tags", []),
            }
        )
        protected = {
            (
                item["char_start"],
                item["char_end"],
                item["zone"],
            ): item
            for item in unit["zone"]["protected_spans"]
        }
        for item in zone.get("protected_spans", []):
            protected.setdefault(
                (item["char_start"], item["char_end"], item["zone"]),
                dict(item),
            )
        unit["zone"]["protected_spans"] = [
            protected[item_key] for item_key in sorted(protected)
        ]
    return units


def in_range(line: int, selected: tuple[int, int] | None) -> bool:
    return selected is None or selected[0] <= line <= selected[1]


def display_path(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.name


def slugify_heading(title: str) -> str:
    title = re.sub(r"[`*_~]", "", title.strip()).lower()
    title = re.sub(r"[^\w\u4e00-\u9fff \-]", "", title)
    return re.sub(r"\s+", "-", title).strip("-")


def parse_target(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("<") and ">" in raw:
        return raw[1:raw.index(">")]
    match = re.match(r"""(?:"([^"]+)"|'([^']+)'|(\S+))""", raw)
    if not match:
        return raw
    return next(group for group in match.groups() if group is not None)


def link_inventory(text: str, selected: tuple[int, int] | None = None) -> list[dict[str, Any]]:
    inventory = []
    for match in LINK_RE.finditer(text):
        line = line_number(text, match.start())
        if not in_range(line, selected):
            continue
        target = parse_target(match.group("target"))
        target_offset = match.group("target").find(target)
        target_start = match.start("target") + max(0, target_offset)
        inventory.append({
            "kind": "image" if match.group("image") else "link",
            "label": match.group("label"),
            "target": target,
            "line": line,
            "source_char_start": target_start,
            "source_char_end": target_start + len(target),
        })
    return inventory


def _url_syntax(raw: str, start: int, end: int) -> str:
    prefix = raw[max(0, start - 160):start]
    if start > 0 and raw[start - 1:start] == "<" and raw[end:end + 1] == ">":
        return "autolink"
    current_line = raw[raw.rfind("\n", 0, start) + 1:start]
    if re.match(r"^\s*\[[^\]]+\]:\s*$", current_line):
        return "reference_definition"
    if re.search(r"\]\(\s*$", prefix):
        return "markdown_inline"
    return "bare"


def discover_external_urls(
    ir: dict[str, Any],
    selected: tuple[int, int] | None,
    profile: dict[str, Any],
) -> tuple[list[dict[str, Any]], int]:
    """Discover HTTP(S) URLs from canonical source units."""
    include_prompt = bool(
        profile.get("url_discovery", {}).get("include_prompt_urls", False)
    )
    discovered = []
    seen = set()
    eligible_blocks = 0
    for block in canonical_source_units(ir, ir["meta"]["file_path"]):
        line_start = block["source_span"]["line_start"]
        line_end = block["source_span"]["line_end"]
        if selected is not None and (line_end < selected[0] or line_start > selected[1]):
            continue
        zone = block["zone"]
        zones = {zone["primary_zone"], *zone.get("zone_tags", [])}
        if "code" in zones or "example_bad" in zones:
            continue
        if "prompt" in zones and not include_prompt:
            continue
        eligible_blocks += 1
        raw = block["raw_text"]
        base = block["source_span"]["char_start"]
        protected = [
            (span["char_start"] - base, span["char_end"] - base)
            for span in zone.get("protected_spans", [])
            if span.get("zone") == "code"
        ]
        for match in HTTP_URL_RE.finditer(raw):
            start, end = match.span()
            if any(left < end and start < right for left, right in protected):
                continue
            url = match.group().rstrip(".,;:!?，。；：！？）】》〉」』")
            end = start + len(url)
            line = line_start + raw.count("\n", 0, start)
            if not in_range(line, selected):
                continue
            key = (base + start, base + end, url)
            if key in seen:
                continue
            seen.add(key)
            discovered.append({
                "url": url,
                "syntax": _url_syntax(raw, start, end),
                "line": line,
                "source_char_start": base + start,
                "source_char_end": base + end,
                "block_id": block["representative_block_id"],
                "zone": {
                    "primary_zone": zone["primary_zone"],
                    "zone_tags": list(zone.get("zone_tags", [])),
                    "zone_source": zone["zone_source"],
                    "zone_confidence": zone["zone_confidence"],
                },
            })
    return discovered, eligible_blocks


def headings_from_ir(ir: dict[str, Any], selected: tuple[int, int] | None) -> list[dict[str, Any]]:
    rows = []
    for block in walk_blocks(ir["blocks"]):
        if block["type"] != "heading":
            continue
        line = block["source_span"]["line_start"]
        if not in_range(line, selected):
            continue
        match = HEADING_RE.match(block["raw_text"].splitlines()[0])
        if match:
            rows.append({
                "block_id": block["block_id"],
                "line": line,
                "level": len(match.group(1)),
                "title": match.group(2).strip(),
                "anchor": slugify_heading(match.group(2)),
            })
    return rows


def issue(
    check_id: str,
    category: str,
    channel: str,
    message: str,
    file: str,
    line_start: int,
    line_end: int | None = None,
    excerpt: str = "",
    suggestion: str = "",
    block_id: str | None = None,
    confidence: str = "high",
    severity: str | None = None,
) -> dict[str, Any]:
    if channel == "error":
        issue_kind, requires_human = "defect", False
    elif channel in {"warning", "candidate"}:
        issue_kind, requires_human = "risk", True
    elif channel == "style":
        issue_kind, requires_human = "style_suggestion", True
    else:
        raise ValueError(f"invalid channel: {channel}")
    if channel == "error" and confidence == "low":
        raise ValueError("error channel cannot have low confidence")
    if severity is None:
        if channel == "style":
            severity = "style"
        elif category in {"link", "terminology", "count", "table"}:
            severity = "major"
        else:
            severity = "minor"
    if severity not in {"critical", "major", "minor", "style"}:
        raise ValueError(f"invalid severity: {severity}")
    issue_type_match = re.match(r"^(E(?:10|[1-9]))", check_id)
    issue_type = issue_type_match.group(1) if issue_type_match else "E5"
    if issue_type == "E9":
        requires_human = True
    normalized_quote = normalize_issue_text(excerpt)
    quote_hash = sha256_bytes(normalized_quote.encode("utf-8"))
    fingerprint = issue_fingerprint_from_hash(
        check_id, file, [], quote_hash
    )
    identity = f"{check_id}|{file}|{line_start}|{fingerprint}".encode("utf-8")
    return {
        "issue_id": f"LDR-{issue_type}-{hashlib.sha256(identity).hexdigest()[:8].upper()}",
        "fingerprint": fingerprint,
        "run_id": "unbound-fixture",
        "rule_id": check_id,
        "channel": channel,
        "issue_kind": issue_kind,
        "severity": severity,
        "type": issue_type,
        "defect_class": None,
        "location": {
            "file_path": Path(file.replace("\\", "/")).as_posix(),
            "heading_path": [],
            "line_start": line_start,
            "line_end": line_end or line_start,
            "block_id": block_id or "unknown",
            "paragraph_hash": quote_hash,
            "quote_hash": quote_hash,
            "display_quote": normalized_quote[:120],
            "zone": {
                "primary_zone": "unknown",
                "zone_tags": [],
                "zone_source": "ast",
                "zone_confidence": "low",
            },
            "target_span": None,
            "protected_span_refs": [],
        },
        "counterpart": None,
        "context": {
            "platform": None,
            "product_version": None,
            "as_of_date": None,
            "conditions": [],
        },
        "reason": message,
        "evidence_refs": [],
        "suggested_action": suggestion,
        "confidence": confidence,
        "requires_human": requires_human,
        "evidence_strength": (
            "strong" if channel == "error"
            else "partial" if channel in {"warning", "candidate"}
            else "weak"
        ),
        "source_pass": "pass1",
        "model_id": None,
        "prompt_version": None,
        "status": "pending",
        "resolution": None,
        "reviewer": None,
        "reviewed_at": None,
    }


def heading_path_for_line(headings: list[dict[str, Any]], line: int) -> list[str]:
    stack: list[tuple[int, str]] = []
    for heading in headings:
        if heading["line"] > line:
            break
        level = heading["level"]
        stack = [row for row in stack if row[0] < level]
        stack.append((level, heading["title"]))
    return [title for _, title in stack]


def enrich_issues(
    issues: list[dict[str, Any]],
    ir: dict[str, Any],
    headings: list[dict[str, Any]],
    run_id: str,
) -> None:
    blocks = list(walk_blocks(ir["blocks"]))
    by_id = {block["block_id"]: block for block in blocks}
    leaves = list(leaf_blocks(ir["blocks"]))
    for row in issues:
        location = row["location"]
        block = by_id.get(location["block_id"])
        if block is None:
            candidates = [
                item for item in leaves
                if item["source_span"]["line_start"] <= location["line_start"]
                <= item["source_span"]["line_end"]
            ]
            if candidates:
                block = min(
                    candidates,
                    key=lambda item: (
                        item["source_span"]["line_end"] - item["source_span"]["line_start"],
                        item["source_span"]["char_end"] - item["source_span"]["char_start"],
                    ),
                )
        if block is not None:
            zone = block["zone"]
            location["block_id"] = block["block_id"]
            location["paragraph_hash"] = sha256_bytes(
                normalize_issue_text(block["raw_text"]).encode("utf-8")
            )
            location["zone"] = {
                "primary_zone": zone["primary_zone"],
                "zone_tags": list(zone.get("zone_tags", [])),
                "zone_source": zone["zone_source"],
                "zone_confidence": zone["zone_confidence"],
            }
        location["heading_path"] = heading_path_for_line(
            headings, location["line_start"]
        )
        row["fingerprint"] = issue_fingerprint_from_hash(
            row["rule_id"],
            location["file_path"],
            location["heading_path"],
            location["quote_hash"],
        )
        row["run_id"] = run_id


def coverage(
    check_id: str,
    issues: list[dict[str, Any]],
    total: int,
    checked: int,
    *,
    tool: str,
    not_applicable: bool = False,
    not_run_reason: str | None = None,
) -> dict[str, Any]:
    scope_unit = (
        "source-unit-v1"
        if check_id in {
            "E2-repeated-punctuation",
            "E5-forbidden-literal",
            "external-url-discovery",
            "external-url-reachability",
        }
        else "leaf-block-v1"
    )
    if not_run_reason is not None or (not_applicable and total == 0):
        return {
            "check_id": check_id,
            "execution_status": "not_run",
            "finding_status": "not_applicable" if not_applicable else "unknown",
            "findings_count": 0,
            "scope_total": total,
            "scope_checked": 0,
            "scope_skipped": total,
            "scope_unit": scope_unit,
            "fallback_used": False,
            "degraded_reason": not_run_reason,
            "tool": tool,
            "version": VERSION,
        }
    return {
        "check_id": check_id,
        "execution_status": "completed",
        "finding_status": "findings" if issues else "clean",
        "findings_count": len(issues),
        "scope_total": total,
        "scope_checked": checked,
        "scope_skipped": max(0, total - checked),
        "scope_unit": scope_unit,
        "fallback_used": False,
        "degraded_reason": None,
        "tool": tool,
        "version": VERSION,
    }


def check_headings(rows: list[dict[str, Any]], file: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    findings = []
    previous = None
    for row in rows:
        if previous is not None and row["level"] > previous["level"] + 1:
            findings.append(issue(
                "E1-heading-level", "structure", "error",
                f"标题层级从 H{previous['level']} 跳到 H{row['level']}",
                file, row["line"], excerpt=row["title"],
                suggestion="补齐中间标题层级或调整当前标题级别",
                block_id=row["block_id"],
            ))
        previous = row
    return findings, coverage("E1-heading-level", findings, len(rows), len(rows), tool="mechanical-heading")


def check_fences(text: str, file: str, selected: tuple[int, int] | None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    stack: tuple[str, int] | None = None
    findings = []
    lines = text.splitlines()
    start, end = selected or (1, len(lines))
    for number in range(start, min(end, len(lines)) + 1):
        match = FENCE_RE.match(lines[number - 1])
        if not match:
            continue
        marker = match.group(1)
        if stack is None:
            stack = (marker, number)
        elif marker[0] == stack[0][0] and len(marker) >= len(stack[0]):
            stack = None
    if stack is not None:
        findings.append(issue(
            "E1-fence-balance", "structure", "error",
            "代码围栏未闭合", file, stack[1], excerpt=lines[stack[1] - 1],
            suggestion="补充匹配的结束围栏",
        ))
    return findings, coverage("E1-fence-balance", findings, 1, 1, tool="mechanical-fence")


def check_typography(ir: dict[str, Any], file: str, selected: tuple[int, int] | None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    findings = []
    checked = 0
    seen = set()
    for block in canonical_source_units(ir, file):
        line = block["source_span"]["line_start"]
        if not in_range(line, selected):
            continue
        zone = block["zone"]["primary_zone"]
        if zone not in SAFE_ERROR_ZONES:
            continue
        checked += 1
        for match in REPEATED_PUNCT_RE.finditer(block["raw_text"]):
            key = (line_number(block["raw_text"], match.start()) + line - 1, match.group())
            if key in seen:
                continue
            seen.add(key)
            hit_line = key[0]
            findings.append(issue(
                "E2-repeated-punctuation", "typography", "error",
                f"发现连续重复标点“{match.group()}”", file, hit_line,
                excerpt=block["raw_text"].splitlines()[hit_line - line][:240],
                suggestion="核对并删除多余标点",
                block_id=block["representative_block_id"],
            ))
    return findings, coverage("E2-repeated-punctuation", findings, checked or 1, checked or 1, tool="mechanical-typography")


def check_forbidden_literals(
    ir: dict[str, Any],
    file: str,
    selected: tuple[int, int] | None,
    literals: list[str],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not literals:
        return [], coverage(
            "E5-forbidden-literal", [], 0, 0, tool="profile-forbidden-literal",
            not_applicable=True, not_run_reason="profile list is empty",
        )
    findings = []
    checked = 0
    seen = set()
    for block in canonical_source_units(ir, file):
        line = block["source_span"]["line_start"]
        if not in_range(line, selected):
            continue
        if block["zone"]["primary_zone"] not in SAFE_ERROR_ZONES:
            continue
        checked += 1
        for literal in literals:
            for match in re.finditer(re.escape(literal), block["raw_text"]):
                hit_line = line_number(block["raw_text"], match.start()) + line - 1
                key = (hit_line, literal)
                if key in seen:
                    continue
                seen.add(key)
                findings.append(issue(
                    "E5-forbidden-literal", "terminology", "error",
                    f"发现 profile 禁用字面量“{literal}”", file, hit_line,
                    excerpt=literal, suggestion="按已批准术语表替换",
                    block_id=block["representative_block_id"],
                ))
    return findings, coverage("E5-forbidden-literal", findings, checked or 1, checked or 1, tool="profile-forbidden-literal")


def selected_text(text: str, selected: tuple[int, int] | None) -> str:
    if selected is None:
        return text
    lines = text.splitlines(keepends=True)
    return "".join(lines[selected[0] - 1:selected[1]])


def check_exact_wording(
    text: str,
    file: str,
    selected: tuple[int, int] | None,
    literals: list[str],
    *,
    check_id: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not literals:
        return [], coverage(
            check_id, [], 0, 0, tool="profile-exact-wording",
            not_applicable=True, not_run_reason="profile list is empty",
        )
    scope = selected_text(text, selected)
    base_line = 1 if selected is None else selected[0]
    findings = []
    for literal in literals:
        for match in re.finditer(re.escape(literal), scope):
            hit_line = base_line + scope.count("\n", 0, match.start())
            findings.append(issue(
                check_id, "terminology", "error",
                f"发现 profile 标记的过时表述“{literal}”", file, hit_line,
                excerpt=literal, suggestion="按已批准产品口径替换",
            ))
    return findings, coverage(check_id, findings, len(literals), len(literals), tool="profile-exact-wording")


def check_anchored_counts(
    text: str,
    file: str,
    selected: tuple[int, int] | None,
    rules: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not rules:
        return [], coverage(
            "E5-anchored-count", [], 0, 0, tool="profile-anchored-count",
            not_applicable=True, not_run_reason="profile rules are empty",
        )
    scope = selected_text(text, selected)
    findings = []
    for rule in rules:
        literal = rule["literal"]
        expected = int(rule["expected"])
        actual = scope.count(literal)
        if actual != expected:
            findings.append(issue(
                "E5-anchored-count", "count", "error",
                f"锚定计数不一致：{rule.get('id', literal)} 期望 {expected}，实际 {actual}",
                file, 1 if selected is None else selected[0], excerpt=literal,
                suggestion="核对 profile 口径与手稿中的精确出现次数",
            ))
    return findings, coverage("E5-anchored-count", findings, len(rules), len(rules), tool="profile-anchored-count")


def resolve_local_target(source: Path, root: Path, target: str) -> tuple[str, Path | None, str | None]:
    decoded = unquote(target.split("#", 1)[0])
    if not decoded:
        return "anchor", source, None
    candidate_text = decoded.replace("\\", "/")
    if Path(candidate_text).is_absolute():
        return "unsafe", None, "absolute path"
    candidate = source.parent / candidate_text
    try:
        resolved = candidate.resolve(strict=False)
        resolved.relative_to(root.resolve())
    except (ValueError, OSError):
        return "unsafe", None, "path escapes approved root"
    if candidate.exists() and candidate.is_symlink():
        try:
            candidate.resolve(strict=True).relative_to(root.resolve())
        except (ValueError, OSError):
            return "unsafe", None, "symlink escapes approved root"
    return "local", candidate, None


def check_links(
    inventory: list[dict[str, Any]],
    source: Path,
    root: Path,
    headings: list[dict[str, Any]],
    file: str,
    obsolete_files: list[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    image_findings = []
    link_findings = []
    anchors = {row["anchor"] for row in headings}
    obsolete = {item.replace("\\", "/") for item in (obsolete_files or [])}
    for row in inventory:
        target = row["target"]
        if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", target) or target.startswith("//"):
            continue
        status, candidate, reason = resolve_local_target(source, root, target)
        target_file, hashmark, fragment = target.partition("#")
        collection = image_findings if row["kind"] == "image" else link_findings
        check_id = "E5-local-image" if row["kind"] == "image" else "E5-internal-link"
        normalized_target_file = unquote(target_file).replace("\\", "/")
        if normalized_target_file and (
            normalized_target_file in obsolete
            or Path(normalized_target_file).name in obsolete
        ):
            collection.append(issue(
                "E5-obsolete-file-link", "link", "error",
                "引用了 profile 标记的过时文件", file, row["line"],
                excerpt=target, suggestion="替换为当前批准文件",
            ))
            continue
        if status == "unsafe":
            collection.append(issue(
                check_id, "link", "warning",
                f"本地引用未读取：{reason}", file, row["line"],
                excerpt=target, suggestion="改为批准根目录内的相对路径",
            ))
            continue
        if candidate is not None and target_file and not candidate.exists():
            collection.append(issue(
                check_id, "link", "error",
                "本地引用目标不存在", file, row["line"], excerpt=target,
                suggestion="修正路径或补齐目标文件",
            ))
            continue
        if row["kind"] == "link" and fragment and (not target_file or candidate == source):
            if unquote(fragment).lower() not in anchors:
                collection.append(issue(
                    check_id, "anchor", "error",
                    "文内锚点不存在", file, row["line"], excerpt=target,
                    suggestion="修正锚点或标题",
                ))
    return image_findings, link_findings


def check_tables(ir: dict[str, Any], file: str, selected: tuple[int, int] | None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    findings = []
    tables = []
    for block in walk_blocks(ir["blocks"]):
        if block["type"] == "table" and in_range(block["source_span"]["line_start"], selected):
            tables.append(block)
    for table in tables:
        counts = []
        for line in table["raw_text"].splitlines():
            stripped = line.strip()
            if not stripped or "|" not in stripped:
                continue
            content = stripped.strip("|")
            cells = re.split(r"(?<!\\)\|", content)
            counts.append(len(cells))
        if counts and len(set(counts)) > 1:
            findings.append(issue(
                "E5-table-shape", "table", "error",
                f"Markdown 表格列数不一致：{counts}", file,
                table["source_span"]["line_start"],
                table["source_span"]["line_end"],
                excerpt=table["raw_text"].splitlines()[0],
                suggestion="统一表头、分隔行和数据行的列数",
                block_id=table["block_id"],
            ))
    return findings, coverage(
        "E5-table-shape", findings, len(tables), len(tables),
        tool="mechanical-table", not_applicable=not tables,
        not_run_reason="no Markdown table in selected scope" if not tables else None,
    )


def table_matrix(raw_text: str) -> list[list[str]]:
    matrix = []
    for line in raw_text.splitlines():
        stripped = line.strip()
        if not stripped or "|" not in stripped:
            continue
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", stripped.strip("|"))]
        if cells and all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
            continue
        matrix.append(cells)
    return matrix


def check_profile_tables(
    ir: dict[str, Any],
    file: str,
    selected: tuple[int, int] | None,
    rules: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not rules:
        return [], coverage(
            "E5-table-profile", [], 0, 0, tool="profile-table",
            not_applicable=True, not_run_reason="profile rules are empty",
        )
    tables = [
        block for block in walk_blocks(ir["blocks"])
        if block["type"] == "table" and in_range(block["source_span"]["line_start"], selected)
    ]
    findings = []
    for rule in rules:
        index = int(rule["table_index"]) - 1
        if index < 0 or index >= len(tables):
            findings.append(issue(
                "E5-table-profile", "table", "error",
                f"配置表格不存在：{rule.get('id', index + 1)}", file,
                1 if selected is None else selected[0],
                suggestion="核对 table_index 与手稿表格顺序",
            ))
            continue
        table = tables[index]
        matrix = table_matrix(table["raw_text"])
        headers = matrix[0] if matrix else []
        for required in rule.get("required_headers", []):
            if required not in headers:
                findings.append(issue(
                    "E5-table-profile", "table", "error",
                    f"表格缺少必需列“{required}”", file,
                    table["source_span"]["line_start"],
                    excerpt=" | ".join(headers),
                    suggestion="补齐 profile 规定的表头",
                    block_id=table["block_id"],
                ))
        unique_key = rule.get("unique_key")
        if unique_key and unique_key in headers:
            column = headers.index(unique_key)
            values = [
                row[column] for row in matrix[1:]
                if len(row) > column and row[column]
            ]
            duplicates = sorted({value for value in values if values.count(value) > 1})
            if duplicates:
                findings.append(issue(
                    "E5-table-profile", "table", "error",
                    f"唯一键列“{unique_key}”存在重复值：{duplicates}", file,
                    table["source_span"]["line_start"],
                    excerpt=", ".join(duplicates),
                    suggestion="核对重复行或修改唯一键",
                    block_id=table["block_id"],
                ))
    return findings, coverage(
        "E5-table-profile", findings, len(rules), len(rules), tool="profile-table"
    )


def freeze_input(
    source: Path,
    root: Path,
    raw: bytes,
    text: str,
    normalized: str,
    ir: dict[str, Any],
    inventory: list[dict[str, Any]],
    external_urls: list[dict[str, Any]],
    headings: list[dict[str, Any]],
    selected: tuple[int, int] | None,
) -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "source": display_path(source, root),
        "source_sha256": sha256_bytes(raw),
        "normalized_sha256": sha256_bytes(normalized.encode("utf-8")),
        "encoding": "UTF-8",
        "original_newlines": source_format(text),
        "selection": None if selected is None else {"line_start": selected[0], "line_end": selected[1]},
        **logical_line_metrics(text),
        "non_whitespace_chars": len(re.sub(r"\s", "", normalized)),
        "line_offsets": line_offsets(normalized),
        "chapter_tree": headings,
        "references": inventory,
        "external_urls": external_urls,
        "parser": {
            "name": ir["meta"]["parser"],
            "version": ir["meta"]["parser_version"],
            "coverage": ir["coverage"],
        },
    }


def aggregate_coverage(entries: list[dict[str, Any]]) -> dict[str, Any]:
    optional_not_run = {"external-url-reachability", "E10-style"}
    blocking = [
        row["check_id"] for row in entries
        if row["execution_status"] in {"degraded", "error"}
        or (
            row["finding_status"] == "unknown"
            and row["check_id"] not in optional_not_run
        )
    ]
    return {
        "schema_version": "1.0",
        "gate": "pass" if not blocking else "fail",
        "blocking_checks": blocking,
        "optional_not_run": sorted(optional_not_run),
        "summary": {
            state: sum(1 for row in entries if row["execution_status"] == state)
            for state in ("completed", "not_run", "degraded", "error")
        },
        "checks": entries,
    }


def make_report(
    source_display: str,
    coverage_doc: dict[str, Any],
    issues: list[dict[str, Any]],
    selected: tuple[int, int] | None,
    line_metrics: dict[str, Any],
    external_urls: list[dict[str, Any]],
) -> str:
    syntax_counts = {
        syntax: sum(row["syntax"] == syntax for row in external_urls)
        for syntax in ("markdown_inline", "autolink", "reference_definition", "bare")
    }
    lines = [
        "# M1.1.1 机械层审校报告",
        "",
        "- 状态：`author_side_complete_pending_independent_review`",
        f"- 输入：`{source_display}`",
        f"- 范围：{'全书' if selected is None else f'第 {selected[0]} 至 {selected[1]} 行'}",
        f"- logical line count：{line_metrics['logical_line_count']}",
        f"- line count algorithm：`{line_metrics['line_count_algorithm_version']}`",
        f"- coverage gate：`{coverage_doc['gate']}`",
        f"- issue 总数：{len(issues)}",
        "",
        "## Coverage 首屏",
        "",
        "| check_id | execution | finding | count | checked/total | 说明 |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for row in coverage_doc["checks"]:
        lines.append(
            f"| {row['check_id']} | {row['execution_status']} | {row['finding_status']} | "
            f"{row['findings_count']} | {row['scope_checked']}/{row['scope_total']} | "
            f"{row['degraded_reason'] or ''} |"
        )
    lines.extend([
        "",
        "## URL 范围",
        "",
        f"- discovery：completed，共发现 {len(external_urls)} 个 HTTP(S) URL。",
        f"- 语法分布：Markdown inline {syntax_counts['markdown_inline']}，"
        f"autolink {syntax_counts['autolink']}，reference definition "
        f"{syntax_counts['reference_definition']}，裸 URL {syntax_counts['bare']}。",
        (
            "- reachability：no-network，未验证 URL 可达性。"
            if external_urls
            else "- reachability：未发现 URL，无可达性检查对象。"
        ),
    ])
    for title, channels in (
        ("A. 确认缺陷", {"error"}),
        ("B. 风险与候选", {"warning", "candidate"}),
        ("C. 风格建议", {"style"}),
    ):
        lines.extend(["", f"## {title}", ""])
        selected_issues = [row for row in issues if row["channel"] in channels]
        if not selected_issues:
            lines.append("无。")
            continue
        for row in selected_issues:
            location = row["location"]
            lines.append(
                f"- `{row['rule_id']}` `{row['channel']}` 第 {location['line_start']} 行："
                f"{row['reason']}。摘录：`{location['display_quote']}`"
            )
    lines.extend([
        "",
        "## 结论边界",
        "",
        "- `not_run`、`degraded`、`error`、`unknown` 不得解释为未发现问题。",
        "- M1 未运行中文 AI 味词表、二元对比判定和表格摘要自动推断。",
        "- 本报告只覆盖机械层，不替代法律判断和人工编辑裁决。",
        "",
    ])
    return "\n".join(lines)


def run_pipeline(
    input_path: Path,
    output_dir: Path,
    parser_config_path: Path,
    profile_path: Path,
    root: Path,
    selected: tuple[int, int] | None = None,
) -> dict[str, Any]:
    started = datetime.now(timezone.utc).isoformat()
    output_dir.mkdir(parents=True, exist_ok=True)
    source = input_path.resolve()
    approved_root = root.resolve()
    source.relative_to(approved_root)
    raw = source.read_bytes()
    text = raw.decode("utf-8")
    normalized = normalize_lf(text)
    line_metrics = logical_line_metrics(text)
    selection_key = "full" if selected is None else f"{selected[0]}-{selected[1]}"
    run_id = (
        f"m111-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-"
        f"{sha256_bytes(raw)[:8]}-{selection_key}"
    )
    parser_config = read_json(parser_config_path)
    profile = read_json(profile_path)
    parser = load_parser(Path(__file__).parent)
    ir = parser.parse_document(
        text,
        file_path=display_path(source, approved_root),
        config=parser_config,
        source_sha256=sha256_bytes(raw),
    )
    if ir["coverage"]["execution_status"] != "completed":
        raise RuntimeError(ir["coverage"]["degraded_reason"] or "parser did not complete")
    source_display = display_path(source, approved_root)
    all_headings = headings_from_ir(ir, None)
    headings = [row for row in all_headings if in_range(row["line"], selected)]
    inventory = link_inventory(normalized, selected)
    external_urls, url_scope_total = discover_external_urls(ir, selected, profile)
    freeze = freeze_input(
        source, approved_root, raw, text, normalized, ir, inventory,
        external_urls, headings, selected
    )
    write_json(output_dir / "input-freeze.json", freeze)

    all_issues = []
    checks = [ir["coverage"]]
    input_cov = coverage("pass0-input-freeze", [], 1, 1, tool="freeze")
    checks.append(input_cov)
    heading_issues, heading_cov = check_headings(headings, source_display)
    fence_issues, fence_cov = check_fences(normalized, source_display, selected)
    typo_issues, typo_cov = check_typography(ir, source_display, selected)
    literal_issues, literal_cov = check_forbidden_literals(
        ir, source_display, selected, profile.get("forbidden_literal", [])
    )
    table_issues, table_cov = check_tables(ir, source_display, selected)
    profile_table_issues, profile_table_cov = check_profile_tables(
        ir, source_display, selected, profile.get("table_rules", [])
    )
    image_issues, link_issues = check_links(
        inventory, source, approved_root, all_headings, source_display,
        profile.get("obsolete_files", []),
    )
    obsolete_link_issues = [
        row for row in image_issues + link_issues
        if row["rule_id"] == "E5-obsolete-file-link"
    ]
    image_issues = [row for row in image_issues if row["rule_id"] != "E5-obsolete-file-link"]
    link_issues = [row for row in link_issues if row["rule_id"] != "E5-obsolete-file-link"]
    images = [row for row in inventory if row["kind"] == "image" and not re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", row["target"])]
    internal_links = [row for row in inventory if row["kind"] == "link" and not re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", row["target"])]
    image_cov = coverage(
        "E5-local-image", image_issues, len(images), len(images), tool="local-path-check",
        not_applicable=not images, not_run_reason="no local image reference in selected scope" if not images else None,
    )
    link_cov = coverage(
        "E5-internal-link", link_issues, len(internal_links), len(internal_links), tool="local-path-check",
        not_applicable=not internal_links, not_run_reason="no internal link in selected scope" if not internal_links else None,
    )
    discovery_cov = {
        "check_id": "external-url-discovery",
        "execution_status": "completed",
        "finding_status": (
            "findings" if external_urls
            else "not_applicable" if url_scope_total == 0
            else "clean"
        ),
        "findings_count": len(external_urls),
        "scope_total": url_scope_total,
        "scope_checked": url_scope_total,
        "scope_skipped": 0,
        "scope_unit": "source-unit-v1",
        "fallback_used": False,
        "degraded_reason": None,
        "tool": "ir-zone-url-discovery",
        "version": VERSION,
    }
    reachability_cov = {
        "check_id": "external-url-reachability",
        "execution_status": "not_run",
        "finding_status": "unknown" if external_urls else "not_applicable",
        "findings_count": 0,
        "scope_total": len(external_urls),
        "scope_checked": 0,
        "scope_skipped": len(external_urls),
        "scope_unit": "source-unit-v1",
        "fallback_used": False,
        "degraded_reason": "no-network" if external_urls else "no URL discovered",
        "tool": "disabled",
        "version": VERSION,
    }
    style_cov = coverage(
        "E10-style", [], 0, 0, tool="not-in-M1", not_applicable=True,
        not_run_reason="scheduled for M4.5",
    )
    obsolete_wording_issues, obsolete_wording_cov = check_exact_wording(
        normalized, source_display, selected, profile.get("obsolete_wording", []),
        check_id="E5-obsolete-wording",
    )
    anchored_count_issues, anchored_count_cov = check_anchored_counts(
        normalized, source_display, selected, profile.get("anchored_counts", [])
    )
    obsolete_link_cov = coverage(
        "E5-obsolete-file-link", obsolete_link_issues,
        len(profile.get("obsolete_files", [])),
        len(profile.get("obsolete_files", [])),
        tool="profile-obsolete-file",
        not_applicable=not profile.get("obsolete_files", []),
        not_run_reason="profile list is empty" if not profile.get("obsolete_files", []) else None,
    )
    all_issues.extend(
        heading_issues + fence_issues + typo_issues + literal_issues
        + obsolete_wording_issues + anchored_count_issues + table_issues
        + profile_table_issues
        + image_issues + link_issues + obsolete_link_issues
    )
    checks.extend([
        heading_cov, fence_cov, typo_cov, literal_cov, obsolete_wording_cov,
        anchored_count_cov, obsolete_link_cov, table_cov, profile_table_cov,
        image_cov, link_cov, discovery_cov, reachability_cov, style_cov,
    ])
    enrich_issues(all_issues, ir, all_headings, run_id)
    all_issues.sort(key=lambda row: (
        row["location"]["line_start"], row["rule_id"], row["issue_id"]
    ))
    coverage_doc = aggregate_coverage(checks)
    write_json(output_dir / "issues.json", {"schema_version": "1.0", "issues": all_issues})
    write_json(output_dir / "coverage.json", coverage_doc)
    (output_dir / "report.md").write_text(
        make_report(
            source_display, coverage_doc, all_issues, selected,
            line_metrics, external_urls
        ),
        encoding="utf-8",
    )
    skill_files = sorted(
        p for p in Path(__file__).parent.parent.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    )
    skill_hash = sha256_bytes(b"".join(
        p.relative_to(Path(__file__).parent.parent).as_posix().encode("utf-8") + b"\0" + p.read_bytes()
        for p in skill_files
    ))
    ended = datetime.now(timezone.utc).isoformat()
    manifest = {
        "run_id": run_id,
        "phase": "M1.1.1",
        "status": "completed",
        "input_hashes": {source_display: sha256_bytes(raw)},
        "manuscript_order": [source_display],
        "profile_hash": sha256_bytes(canonical_json_bytes(profile)),
        "skill_version": VERSION,
        "skill_hash": skill_hash,
        "prompt_version": None,
        "prompt_hash": None,
        "model": "deterministic-local",
        "settings": {"parser_config_hash": sha256_bytes(canonical_json_bytes(parser_config))},
        "chunk_strategy": {
            "mode": "full_document" if selected is None else "line_range",
            "selection": None if selected is None else [selected[0], selected[1]],
        },
        "network_mode": "disabled",
        "tool_versions": {"python": os.sys.version.split()[0], "mechanical_core": VERSION},
        "vendor_versions": {"markdown-it-py": ir["meta"]["parser_version"]},
        "started_at": started,
        "ended_at": ended,
        "token_usage": 0,
        "cost": 0,
        "roles": {"executor": "Codex", "reviewer": "pending-independent-review", "adjudicator": "user"},
        "input_metrics": line_metrics,
    }
    write_json(output_dir / "run-manifest.json", manifest)
    return {
        "run_id": run_id,
        "coverage_gate": coverage_doc["gate"],
        "issues": len(all_issues),
        "errors": sum(row["channel"] == "error" for row in all_issues),
        "warnings": sum(row["channel"] == "warning" for row in all_issues),
        "candidates": sum(row["channel"] == "candidate" for row in all_issues),
        "styles": sum(row["channel"] == "style" for row in all_issues),
    }
