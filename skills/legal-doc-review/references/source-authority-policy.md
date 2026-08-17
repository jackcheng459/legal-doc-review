# Source Authority Policy

Authority is selected by `claim_kind`; there is no single global ranking.

| claim_kind | authority rule |
|---|---|
| normative_legal | Current effective legal text and official publication govern. Keep this catalog isolated from product observations. |
| official_product_claim | Records what an official product source promises. A disagreement with observed behavior never overwrites either record. |
| observed_behavior | Records what happened on a named platform, product version, and observation date. |
| editorial_decision | A current user-confirmed editorial decision supersedes older marketing wording. Pending drafts are not decisions. |
| historical_event | Preserve time and source for retrospective use. |
| author_recollection | Lowest authority. Mark as unverified and label it as recollection without retained records. |

The runtime validator and JSON Schema enforce the same contract:

- `observed_behavior` uses `observed-events`, `observed`, and `product_observation`, with non-empty platform, product version, and observation date.
- `official_product_claim` and `normative_legal` use `official_publication`. Unverified records retain both unverified authority and unverified status.
- `editorial_decision` uses `user_decision`. Active records require `user_confirmed`; pending records require `unverified`.
- `historical_event` uses `unknown-or-unverified`, `historical`, and `historical_record`.
- `author_recollection` uses `unknown-or-unverified`, `recollection`, `author_recollection`, and `unverified`, with notes disclosing both memory reliance and no retained record.

Allowed conflict relationships are:

- `contradicts`
- `scope_differs`
- `implementation_gap`
- `possibly_stale`
- `supersedes`
- `unresolved`

An official claim and an observation may differ because of stale documentation, a bug, gradual rollout, permissions, platform differences, or an invalid test environment. M2 emits a candidate and leaves the cause unresolved.

## Editorial evidence distinctions

- A current user-confirmed revision decision is an `editorial_decision` for that manuscript. It may govern naming, disclosure placement, audience, structure, publication state, and preferred voice.
- A user-written or user-approved passage may serve as a manuscript-local voice anchor. It is style evidence only and does not establish the truth of legal, historical, numerical, biographical, or product claims inside the passage.
- A transcript or recording supports what the speaker said and when it was said. External claims mentioned in it still require the authority appropriate to their `claim_kind`.
- A revision note marked pending is not a confirmed editorial decision unless it records a separate, explicit user adjudication.
- A later revision supersedes an earlier decision only for the stated field or passage. Preserve the earlier record and the replacement relation rather than erasing provenance.
- Publication labels such as draft, handout, manual, book, course, or public release are editorial decisions. Do not normalize them without confirming the document's current state.
- Product interface, price, URL, permission, connector, and version statements require an observation date or official source even when the user accepts the wording.
- When two project materials conflict, retain both claims and route the conflict for human adjudication. Do not choose the more detailed or newer-looking wording without authority evidence.
