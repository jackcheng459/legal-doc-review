# Evaluation Matching

M2 establishes matching mechanics without running semantic evaluation.

## Mechanical issues

Automatically match only when all four fields are equal:

- `rule_id`
- normalized POSIX `file_path`
- `line_start`
- `line_end`

Matching is one-to-one. Each system issue and each reference issue can participate in at most one match. Duplicate fingerprints are removed before matching and reported separately.

## Semantic issues

E6 through E10 are never auto-matched in M2. Put potentially related items into a manual queue. A future reviewer must confirm all of the following:

1. the same paragraph or the same claim is identified;
2. the same substantive defect is identified;
3. the evidence and reason are materially the same;
4. the match is one-to-one.

A broad issue cannot absorb several narrow reference issues. The reference set must be independently prepared; when it is absent, report `execution_status=not_run`, not zero findings.
