# M2 Data Contracts

M2 implements deterministic data preparation only.

## Boundary

- Pass 2 inventories numbers, dates, versions, headings, explicit references, list-count declarations, images, and links.
- The semantic ledger only registers eligible IR blocks for later Pass 3 processing. It does not extract claims and always records `model_invoked=false`.
- Pass 5 may emit deterministic conflict candidates. Every candidate remains `pending` and `requires_human=true`.
- Terminology and wordlist outputs remain `activated=false`. User decisions may be frozen as `accepted_not_activated`, `deferred`, `rejected`, or `transformed_not_activated`; none updates an active profile.
- M2 does not invoke an LLM, perform Pass 3, 4, 6, or 7 adjudication, run E10, or modify the manuscript.

## Stable anchors

Every ledger record uses the M1.1.1 endpoint foundation:

1. Normalize text with Unicode NFKC.
2. Normalize line endings to LF.
3. Collapse consecutive whitespace to one space.
4. Keep punctuation unchanged.
5. Hash the complete normalized quote.

The anchor also records `paragraph_hash`, `previous_block_hash`, `next_block_hash`, and `occurrence_index` for later relocation. The first 120 characters are display-only and never participate in hashing.

Record kinds are independent inventories. A version or date can also contain numeric tokens and may therefore produce records in more than one ledger kind. Counts must not be added across kinds and described as unique facts.

HTTP(S) discovery includes Markdown links, autolinks, reference definitions, and bare URLs. A discovered URL is a ledger observation, not a defect and not proof of reachability.

## Five catalogs and six claim kinds

The five private catalog files are:

1. `observed-events.json`
2. `canonical-product-claims.json`
3. `legal-source-registry.json`
4. `editorial-policy.json`
5. `unknown-or-unverified.json`

They preserve all six `claim_kind` values from v0.2.2:

- `normative_legal`
- `official_product_claim`
- `observed_behavior`
- `editorial_decision`
- `historical_event`
- `author_recollection`

The file count must not be used to collapse or rename the claim kinds.

## Draft activation

Generated terminology and wordlist entries distinguish `matching_block_count`, included `occurrence_count`, and `excluded_occurrence_count`. Standalone technical terms exclude URL spans and IR zones or protected spans for path, code, prompt, command, UI labels, source quotes, bad examples, frontmatter, bibliography, and unknown text.

A downstream profile may consume an accepted entry only after M2.1 independent review passes and a separate profile update diff receives user final approval. M2.1 never writes the active profile.

## Reproducibility

`m2-run-manifest.json` records provided state, logical ID, and raw SHA-256 for manuscript, parser configuration, source drafts, draft seeds, system issues, and reference issues. It also records SHA-256 for every generated artifact except the manifest itself.
