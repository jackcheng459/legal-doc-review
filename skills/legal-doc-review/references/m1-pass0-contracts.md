# M1.1.1 frozen contracts

## Logical line count

Use algorithm version `logical-lines-v1`.

1. Decode the UTF-8 source.
2. Count each `CRLF`, `CR`, or `LF` sequence once as `newline_sequence_count`.
3. Set `logical_line_count` to zero for an empty file.
4. For a non-empty file ending in `CR` or `LF`, set `logical_line_count` equal to `newline_sequence_count`.
5. Otherwise set it to `newline_sequence_count + 1`.
6. Record `ends_with_newline` separately.

Do not use `count("\n") + 1` because it counts the empty fragment after a terminal newline.

## Fingerprint endpoint algorithm

Use algorithm version `endpoint-v1`, matching project plan v0.2.2 section 10.2.

1. Normalize issue text with Unicode NFKC.
2. Normalize newlines to LF.
3. Collapse consecutive whitespace to one space and trim both ends.
4. Do not normalize punctuation.
5. Build each endpoint as `(POSIX path, heading_path, SHA-256(full normalized quote))`.
6. For one endpoint, hash the canonical representation of `rule_id + endpoint`.
7. For paired issues, sort the two complete endpoint tuples before hashing.
8. Use only the first 120 normalized characters for `display_quote`.

Use the complete normalized quote for `quote_hash` and fingerprint. Never hash the truncated display text.

## E9 human review

Every issue with `type=E9` must set `requires_human=true`, regardless of whether its channel is `error`, `warning`, or `candidate`. This is both a generator rule and an Issue Schema condition. Do not generalize this rule to non-E9 error issues.

## Zero-scope coverage

Use exact scope counts.

1. If `scope_total=0`, set both `scope_checked=0` and `scope_skipped=0`.
2. Require `scope_checked>=1` for `completed` only when `scope_total>=1`.
3. Require `scope_skipped>=1` for `not_run`, `degraded`, or `error` only when `scope_total>=1`.
4. Never use `max(1, ...)` to manufacture a scope.
5. If no URL is discovered, report that there is no reachability target; do not describe the URL as unverified.
