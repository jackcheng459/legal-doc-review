# Review Action and Delivery Contract

This contract strengthens the v1.0 workflow without adding a detection rule, issue field, semantic activation, or automatic editing capability.

## 1. Whole-manuscript context before findings

- Freeze the declared input and build its IR before generating findings.
- Bind every downstream finding and report to the same source hash, parser configuration, and IR scope.
- A line range or chapter packet is a bounded input. Report its exact scope and never describe it as a whole-manuscript review.
- Do not use scattered excerpts as evidence that an omitted part of the manuscript was reviewed or contained no issue.
- If parsing or scope coverage is incomplete, preserve `not_run`, `degraded`, `error`, or `unknown` rather than inferring a clean result.

The existing `input-freeze.json`, document IR, run manifest, and coverage artifacts are the source of this context. Do not create a parallel manuscript parser or context inventory.

Before semantic or style review, also prepare the manuscript-local control note described in `author-intent-and-revision-learning.md`. It records user-confirmed editorial context and does not replace the IR, create coverage, or add an issue field.

## 2. Findings and actions are separate

An issue is a review finding, not permission to alter text.

- `error` records a confirmed deterministic defect.
- `warning` and `candidate` require human review.
- `style` is a non-defect suggestion.
- A proposed replacement remains advisory until the user records an accepted resolution.
- Rejected, unresolved, unreviewed, or merely repeated findings must never enter a patch or delivery artifact.

Use the existing issue fields, including `channel`, `suggested_action`, `requires_human`, `status`, and `resolution`. This routing does not add a fifth channel or a new issue schema.

## 3. Protected content uses verification routing

The following content is protected by default:

- facts, figures, dates, names, identifiers, and event descriptions;
- legal authorities, legal effect, validity, and quotations from authority;
- verbatim quotations, source quotations, and intentionally preserved author voice;
- author opinions, professional judgments, and litigation strategy;
- product capabilities, interface behavior, versions, permissions, and observation dates.

For protected content:

1. Preserve the original text.
2. Create a verification or comment candidate only when the applicable rule and evidence support it.
3. Keep `requires_human=true` for semantic, factual, legal, product, and editorial judgment.
4. Cite the source-of-truth record or disclose that verification has not been performed.
5. Do not convert missing evidence into a factual correction.

A user may later accept a precise change after checking the source. Acceptance must identify the intended text and does not activate a general replacement rule.

## 4. Conditional activation reuses IR zones and coverage

- Determine applicability from the frozen input, existing IR zone data, and the declared run scope.
- Consume the same IR zone data for exclusions such as code, prompt, UI quote, source quote, legal quotation, link destination, or other protected regions.
- Do not maintain a second set of regex-only zone decisions for the same content.
- If a check is applicable and has no target in scope, report completed coverage with `scope_total=0`, `scope_checked=0`, and `scope_skipped=0`.
- If a check cannot execute, use the truthful execution status and reason. Do not disguise unavailable execution as zero scope.
- A conditional check that is not activated must not produce an issue merely to satisfy an issue-count target.

## 5. Delivery is isolated and adjudication-bound

A delivery component is downstream of review and user adjudication.

It must:

- consume only findings with an explicit user-accepted resolution;
- verify the source hash, file identity, location, and expected original text before applying a change;
- fail closed on a missing, ambiguous, duplicated, or drifted target;
- create a new artifact and leave the source manuscript unchanged;
- preserve the issue ID and evidence link for every delivered change;
- report accepted findings that were not applied and the exact reason;
- avoid changing facts, legal meaning, quotations, or author opinions beyond the accepted text;
- remain idempotent for the same source, accepted ledger, and configuration.

The delivery component must not discover issues, change channels or severity, infer acceptance, expand a local edit, or claim that a successful write proves semantic correctness.

## v1.0 boundary

v1.0 may produce JSON, review reports, human-review sheets, and accepted-only patch artifacts already supported by the package. It does not produce DOCX tracked changes or DOCX comments. That adapter is a clean-room v1.1 backlog item and requires separate implementation, complex-document tests, independent review, and user adjudication.
