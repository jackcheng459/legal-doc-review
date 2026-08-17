# Public script map

## Deterministic entry points

| Script | Purpose | Network | Model | Main outputs |
|---|---|---:|---:|---|
| `scripts/mechanical_pipeline.py` | Pass 0/1 orchestration | no | no | freeze, issues, coverage, report, manifest |
| `scripts/m2_pipeline.py` | deterministic M2 data foundation | no | no | ledgers, source catalogs, drafts, matching, manifest |
| `scripts/evaluation_matching.py` | exact mechanical matching and semantic review queue | no | no | evaluation-matching JSON |
| `scripts/m3_pipeline.py` | validate and aggregate three bounded raw responses | no | no | issues, coverage, extraction, lane report, manifest |
| `scripts/aggregate_style_negatives.py` | aggregate difficult-negative E10 results | no | no | false-positive summary |

## Mechanical modules

- `scripts/parser_adapter.py`: the only Markdown-parser coupling point.
- `scripts/mechanical_core.py`: deterministic rules, issue construction, coverage, and pipeline core.
- `scripts/check_structure.py`: heading and structural checks.
- `scripts/check_links.py`: local path checks plus external URL discovery.
- `scripts/check_anchors.py`: local anchor checks.
- `scripts/check_tables.py`: Markdown table-shape checks.
- `scripts/check_typography.py`: bounded typography checks.
- `scripts/make_coverage_report.py`: coverage aggregation.
- `scripts/make_report.py`: coverage-first human report rendering.
- `scripts/freeze.py`: compatibility entry point for Pass 0 through the mechanical pipeline.

## Data modules

- `scripts/m2_core.py`: canonical source units, ledgers, conflict candidates, source authority, terminology evidence, and matching.
- `scripts/m3_pipeline.py`: endpoint fingerprints, three-run aggregation, two-lane separation, and schema-bound outputs.

Files not listed here are not part of the public v1.0 capability surface. In particular, manuscript-specific M4/M4.5 scripts and evaluation data are intentionally excluded.
