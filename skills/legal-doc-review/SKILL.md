---
name: legal-doc-review
description: Reviews Markdown legal and compliance manuscripts with deterministic structure, link, table, typography, coverage, provenance, and bounded candidate-only semantic checks. Use for local-first pre-publication QA, frozen-source review ledgers, source-of-truth preparation, three-run semantic aggregation, human-review routing, and accepted-only delivery preparation. Do not use for contract merits, legal advice, litigation strategy, legal-source validity, factual adjudication, automatic rewriting, or DOCX tracked changes.
license: LicenseRef-MITNC-1.0. See LICENSE.txt for original materials and THIRD_PARTY_NOTICES.md for dependencies.
compatibility: Requires Python 3.11 or later. Runs locally with no network by default and is designed for Agent Skills clients including Codex and Claude Code.
---

# Legal Document Review

Run deterministic checks and build review data foundations before semantic or style review. The skill produces review evidence and candidates; a lawyer, author, or editor remains the final adjudicator.

## Public v1.0 cutline

- Pass 0/1 and M2 are deterministic local capabilities.
- M3 accepts externally produced, schema-valid model responses and aggregates exactly three independent runs. All semantic outputs remain `warning`, `candidate`, or `style`; they never enter `error`.
- M4 and M4.5 validation informed the workflow contracts, but manuscript-specific scripts, prompts, issue sets, and source text are intentionally absent from this public package.
- Semantic value evidence is not established. Do not claim stable recall, superiority over human review, or safe automatic rewriting.
- Read `references/v1.0-capability-and-limitations.md` before describing the skill publicly.

## Workflow

1. Keep manuscript content and client profiles outside this public skill package.
2. Freeze input order, source hashes, parser profile hash, and run metadata in Pass 0.
3. Run Pass 1 through `scripts/mechanical_pipeline.py`.
4. Read `coverage.json` before reading issues. Do not infer clean results from checks marked `not_run`, `degraded`, `error`, or `unknown`.
5. Treat `error` as confirmed mechanical defects, `warning` and `candidate` as risks requiring human review, and `style` as non-defect suggestions.
6. Do not run E10 style checks in M1.
7. Do not access the network. Do not follow absolute paths, parent traversal, or symlink escapes.
8. Read `references/m1-pass0-contracts.md` when producing or auditing line counts, issue fingerprints, E9 human-review routing, or zero-scope coverage.
9. For M2, build Pass 2 ledgers and Pass 5 conflict candidates with `scripts/m2_pipeline.py`.
10. Keep the semantic ledger at preparation status only. M2 must record `model_invoked=false` and must not extract, judge, or rewrite semantic claims.
11. Keep terminology and wordlist drafts inactive. A user decision may be recorded as `accepted_not_activated`, but activation requires a separately reviewed profile update diff.
12. Store private manuscript ledgers, product observations, official claims, editorial decisions, and unverified items outside this public skill package.
13. Read `references/m2-data-contracts.md`, `references/source-authority-policy.md`, and `references/evaluation-matching.md` before producing or auditing M2 artifacts.
14. In M2.2, merge IR aliases only when all six fields match: `file_path`, `line_start`, `line_end`, `char_start`, `char_end`, and `quote_hash`. Never merge by text hash alone.
15. Use `source-unit-v1` for source-text coverage, deterministic inventory, semantic preparation, terminology evidence, and duplicate candidates. Keep heading and table coverage on the structural view.
16. Preserve distinct target spans and 1-based `occurrence_index` values for true repeated matches inside one source unit. A source unit may produce at most one semantic-preparation record.
17. Before M3, read `references/m3-semantic-review.md` and `references/m3.1-experiment-protocol.md`. Run only frozen chapter packets and never route semantic findings to `error`.
18. For an A-group chapter, keep every system finding embargoed until the human-only issue list has a non-null freeze timestamp. Do not reveal counts or summaries early.
19. Aggregate exactly three distinct semantic runs. Keep variable finding keys visible and require human judgment for every E9 item.
20. E10 is suggestion-only. Never apply style text automatically and always run the difficult negative examples.
21. Keep Lane A evidence and consistency separate from Lane B professional and editorial fit. Lane B remains candidate-only until new-chapter holdout evidence, independent review, and user adjudication support activation.
22. Calculate semantic stability from the canonical fingerprint union of three raw runs of the same chapter. Report and judge every chapter separately; pooled cross-chapter values are descriptive only.
23. Treat every issue used to design a rubric, prompt, or fixture as development data. Do not split or reuse development data as final holdout.
24. Read `references/review-action-delivery-contract.md` before generating issues, proposing changes, or producing a delivery artifact.
25. Generate findings only from the frozen input and its matching IR. A bounded excerpt may support a bounded result, but never a whole-manuscript completion claim.
26. Keep review findings separate from actions. Route facts, legal authorities, quotations, author opinions, and product or version claims to verification or comment candidates; do not rewrite them automatically.
27. Activate conditional checks from the existing IR zones and declared scope. Reuse those zones for exclusions and report genuine zero scope as `0/0/0`; do not create a second zone classifier.
28. A delivery step may consume only user-accepted findings bound to the same source hash and location. It must not create, reclassify, or silently broaden findings, and it must never overwrite the source manuscript.
29. v1.0 delivery remains JSON, reports, and accepted-only patches. DOCX tracked changes and comments are not a v1.0 capability.
30. Before semantic or style review, read `references/author-intent-and-revision-learning.md` and build a manuscript-local intent brief from user-confirmed sources. Do not infer the author's identity, origin story, target reader, publication state, or product facts.
31. Treat revision notes as provenance-bearing evidence. Classify each change as a fact correction, editorial decision, voice anchor, source-backed addition, audience-prerequisite change, product-version update, or publication packaging decision.
32. Use user-confirmed passages as manuscript-local voice anchors. They outrank generic style preferences for that manuscript, but they do not prove external facts or activate a general wordlist.
33. After an accepted structural or narrative change, audit downstream references, headings, numbering, evidence IDs, source claims, prerequisites, and time-sensitive product statements before calling the revision complete.
34. Keep every lesson from one manuscript local by default. General activation still requires repeated evidence, a reviewed profile update diff, and user adjudication.
35. Read `references/script-map.md` before selecting a script. Do not infer a public capability from a private milestone name or from a file that is not in this package.

## Inputs, dependencies, and side effects

- Inputs are UTF-8 Markdown, JSON parser/profile files, and optional JSON evidence stored outside the skill directory.
- Python 3.11 or later is required. The Markdown parser and its only dependency are vendored; no package installation is required.
- The default mechanical and M2 paths do not access the network or invoke a model.
- Commands write only to the declared output directory. They do not overwrite the source manuscript.
- A model run, legal-source lookup, URL reachability check, external transmission, or accepted patch application requires a separate task-specific action and authorization.
- Dependency provenance is recorded in `SBOM.json`, `VENDORING.md`, `LICENSES/`, and `THIRD_PARTY_NOTICES.md`.

## Command

```bash
python3 scripts/mechanical_pipeline.py \
  --input ./manuscript/book.md \
  --output ./runs/m1 \
  --parser-config ./profile/parser-config.json \
  --profile ./profile/mechanical-profile.json \
  --root ./manuscript
```

Use `--line-range START:END` for representative sample runs. Run the complete manuscript only after three sample runs satisfy the coverage gate and all `error` findings are manually confirmed.

## M2 Command

```bash
python3 scripts/m2_pipeline.py \
  --input ./manuscript/book.md \
  --output ./runs/m2 \
  --parser-config ./profile/parser-config.json \
  --root ./manuscript \
  --source-drafts ./decisions/source-drafts.json \
  --draft-seeds ./decisions/draft-seeds.json \
  --system-issues ./runs/m1/issues.json \
  --baseline-coverage ./baselines/m1/coverage.json \
  --current-coverage ./runs/m1/coverage.json
```

Omit `--reference-issues` until an independently prepared reference set exists. The resulting evaluation artifact must say `not_run` rather than treating a missing reference set as an empty gold set.

## M3 Commands

Prepare a frozen, bounded chapter packet outside this public package, then obtain three independent JSON responses under `schemas/m3-model-response.schema.json`. Do not send manuscript text externally without task-specific authorization. Aggregate one chapter with:

```bash
python3 scripts/m3_pipeline.py \
  --packet ./runs/m3/model-input/chapter-a.json \
  --semantic-ledger ./runs/m2/semantic-ledger-preparation.json \
  --run ./runs/m3/raw/chapter-a-run1.json \
  --run ./runs/m3/raw/chapter-a-run2.json \
  --run ./runs/m3/raw/chapter-a-run3.json \
  --output ./runs/m3/chapter-a
```

Keep every holdout output in a separately embargoed directory until the same-chapter human baseline is frozen. M3 does not authorize full-book E10, automatic edits, Lane B warning activation, or any manuscript-specific Pass 7 and later workflow.

## Outputs

- `input-freeze.json`: source and normalized hashes, offsets, chapter tree, link inventory
- `issues.json`: four-channel machine-readable findings
- `coverage.json`: execution and finding axes
- `report.md`: coverage-first human report
- `run-manifest.json`: reproducibility metadata

M2 additionally produces:

- `canonical-source-units.json`: six-field endpoint groups and complete alias provenance
- `deterministic-ledger.json`: Pass 2 inventory with IR anchors
- `semantic-ledger-preparation.json`: eligible blocks only, with semantic extraction explicitly not run
- `conflict-candidates.json`: deterministic candidate pairs requiring human review
- `source-of-truth/*.json`: five private catalogs preserving all six `claim_kind` values
- `terminology-draft.json` and `wordlists-draft.json`: occurrence-based evidence plus inactive user decisions
- `evaluation-matching.json`: exact mechanical matching and semantic manual-review preparation
- `m2.1-to-m2.2-comparison.json`: before/after counts and alias-removal reconciliation
- `m2-run-manifest.json`: hashes all provided inputs and output artifacts, and records zero network, zero model invocation, and pending independent review

In M1.1.1, report `external-url-discovery` separately from `external-url-reachability`. Discovery must complete in no-network mode; reachability must remain `not_run`. Record a genuinely empty scope as `scope_total=0`, `scope_checked=0`, and `scope_skipped=0`.

For a quick local trial, copy `assets/parser-config.example.json` and `assets/mechanical-profile.example.json` into a private profile directory, then run the mechanical command against `assets/manuscript.example.md` with a temporary output directory.
