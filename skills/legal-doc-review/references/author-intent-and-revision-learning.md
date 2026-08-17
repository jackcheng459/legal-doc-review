# Author Intent and Revision Learning Contract

Use this contract for semantic or style review when author instructions, revision notes, transcripts, prior versions, or user-approved passages are available. It improves context control without adding a mechanical rule, issue field, active profile entry, or automatic rewrite.

## 1. Build a manuscript-local intent brief

Record only confirmed information needed for the current review:

- document purpose and present state, such as internal draft, handout, manual, book, course material, or release candidate;
- target readers and the knowledge or tools they are expected to have;
- author identity, professional position, disclosure level, and any expressly excluded credentials;
- core promise, non-goals, and the professional task the document must help the reader perform;
- source hierarchy for facts, legal claims, product observations, author recollections, and editorial decisions;
- user-confirmed passages that serve as positive voice anchors;
- protected anchors such as section numbers, evidence IDs, material IDs, cross-references, and frozen quotations;
- time-sensitive statements about products, interfaces, prices, URLs, permissions, versions, or laws;
- unresolved decisions, placeholders, and content the reviewer is not authorized to add.

The brief is a private review control note. It does not replace Pass 0, the IR, source-of-truth catalogs, coverage, or the issue schema. If a field is unknown, record it as unknown instead of inferring it from the prose.

For a blind, bounded, or embargoed evaluation, freeze the allowed brief into the input packet before any model run. Exclude human findings and counts, prior outputs, adjudications, holdout answers, and out-of-scope manuscript content.

## 2. Classify revision evidence

Classify each revision instruction before learning from it:

| class | meaning | allowed effect |
|---|---|---|
| fact correction | a claim, date, number, identity, quotation, or product fact is corrected | update only after appropriate source or explicit fact adjudication |
| editorial decision | the user chooses naming, structure, disclosure placement, scope, or publication status | supersede the earlier manuscript-local decision and retain provenance |
| voice anchor | the user writes or confirms a passage as representative of the desired voice | use as positive local style evidence, not a phrase template |
| source-backed addition | new content is authorized and tied to a transcript, record, or other source | keep authoring separate from copyediting and cite the source boundary |
| audience prerequisite | the user identifies knowledge needed before the promised task can be performed | test the functional gap across the relevant scope before proposing an addition |
| product-version update | a UI, mode, price, URL, permission, or connector statement changes by version or date | preserve the time chain and verify the current source before release |
| publication packaging | a statement belongs in front matter, a disclaimer, an author page, metadata, or release packaging | do not repeat it mechanically inside narrative sections |

Do not treat an accepted revision as proof that every rationale in its revision note is factually correct.

## 3. Review against intent, not generic polish

- Test whether the manuscript sounds like the confirmed author, not whether it sounds uniformly formal.
- Prefer concrete facts over unsupported self-description, but do not add a number merely to replace an adjective.
- Flag a vivid first-person story when its material facts are inferred or contradicted by retained evidence. Preserve a placeholder or request author confirmation instead of inventing a better story.
- Do not expand one clear sentence into a mini-essay. Do not compress a necessary instruction merely because brevity is preferred elsewhere.
- Place a disclosure where its structural function is served. A confirmed front-matter statement may make paragraph-by-paragraph repetition unnecessary.
- Treat a source quote and intentionally retained author voice as protected unless the user asks to edit it.
- Do not turn one author's dislike of a phrase into a universal forbidden-word rule.

## 4. Check reader prerequisites proportionally

A prerequisite issue exists only when all of these are true:

1. the target audience is confirmed;
2. the document promises a task or outcome;
3. the missing concept, setup, or definition materially prevents that audience from reaching it;
4. the explanation is not already supplied elsewhere in the reviewed scope;
5. the proposed remedy fits the document's structure and does not overwhelm the main task.

Prefer a short orientation, glossary, cross-reference, or separate starter guide according to the size of the gap. Do not keep enlarging the main manuscript when a companion asset is the clearer boundary.

## 5. Preserve provenance and version time

- Distinguish author recollection, recorded speech, retained operational evidence, official publication, observed product behavior, and editorial bridge text.
- A transcript can replace invented wording with the author's actual position, but legal and product claims inside the transcript retain their own verification requirements.
- Bind product observations to platform, product version, observation date, permissions, and test conditions.
- When an older guide and a newer observation conflict, keep both with dates and route the conflict. Do not silently rewrite history as if the older statement had always been wrong.
- A user may choose to publish a dated price or product statement. Record the date limitation and retain a release-time verification task.

## 6. Run a change-impact audit

After an accepted revision changes a narrative spine, heading, section, document label, audience assumption, or product statement, check:

- downstream callbacks to the removed or replaced narrative;
- table of contents, headings, numbering, section links, and appendix references;
- evidence IDs, issue anchors, material IDs, and frozen line-based references;
- terminology affected by publication state, such as manual versus book or distribution versus publication;
- repeated product claims, dates, prices, URLs, screenshots, and version labels;
- newly introduced claims, placeholders, and source citations;
- whether added explanation creates a new contradiction or makes a companion document stale.

A locally natural paragraph is not enough. Completion requires the affected dependency chain to remain coherent.

## 7. Generalization gate

Revision learning is manuscript-local by default.

Do not activate a general rule, forbidden word, density threshold, terminology mapping, or profile entry from one manuscript or one author's preference. Generalization requires:

1. repeated evidence across suitable documents or tasks;
2. positive and negative examples, including protected zones and author-voice exceptions;
3. a written explanation of false-positive risk and scope;
4. a reviewed profile update diff;
5. explicit user adjudication.

Until then, keep the lesson as a manuscript-local decision or a v1.1 research candidate.

## v1.0 boundary

This contract uses existing issue routes and human adjudication. It does not add a new rule ID, activate Lane B, alter the issue schema, change the active profile, run a new model experiment, or authorize automatic edits.
