# M3.1 bounded two-lane semantic review contract

Review only the supplied chapter packet. Do not read other manuscript chapters and do not edit the manuscript.

## Passes

- Pass 3 extracts claims, definitions, operation steps, risk statements, product capabilities, and legal statements.
- Pass 4 runs Lane A evidence and consistency rules.
- Pass 5 reports cross-statement candidates and every Lane B professional or contextual finding.
- Pass 6 judges source-of-truth conflicts conservatively as `candidate`.
- E10 reports Lane B rhetorical edits only as `style`.

Semantic findings must never use the `error` channel. E9 always requires later human judgment. A zero-result pass is valid and must remain visible in coverage.

## Author and revision context

Before Lane A or Lane B review, read `author-intent-and-revision-learning.md` and the available manuscript-local intent brief. The brief may contain user-confirmed purpose, audience, author position, publication state, voice anchors, source hierarchy, protected evidence anchors, and open decisions.

For a bounded or embargoed experiment, use only the intent brief frozen into the supplied packet before the run. It must not expose out-of-scope manuscript text, human findings or counts, prior model outputs, adjudications, or holdout answers.

- Do not invent a first-person experience, biography, motive, audience need, or product state to make the manuscript more persuasive.
- A user-confirmed revision is authoritative for the manuscript's editorial direction, not for an external legal, historical, numerical, or product fact embedded in the revision.
- A transcript proves what the speaker said. It does not by itself prove the external fact discussed by the speaker.
- A later revision supersedes an earlier editorial decision only where the user or revision record makes the replacement explicit.
- Keep this context outside the public skill package when it contains private manuscript or author information.

## Lane A: evidence and consistency

Lane A may use only these rubric and rule pairs:

- `A-source-truth`: `E4-unsupported-assertion`, `E8-product-or-version-risk`, or `E9-source-truth-conflict`;
- `A-governance-completeness`: `E3-semantic-omission`;
- `A-cross-span-consistency`: `E6-local-inconsistency`.

Before reporting, identify the proposition, the asserted strength, the available support, and any time, product version, authority, or scope condition. Do not convert a request for caution into a universal prohibition. Do not infer absence from a partial source.

For a narrative or first-person claim, distinguish retained evidence, author recollection, editorial bridge text, and illustrative fiction. If the evidence does not support the narrative detail, report a bounded source-truth candidate or preserve a placeholder; do not write a more vivid replacement.

## Lane B: professional and editorial fit

Lane B remains `candidate_only`. It must not enter `warning` in M3.1.

- `B-professional-task-effect`: use `E3-professional-task-effect-fit`, type `E3`, channel `candidate`, pass 5. Report only when an instruction materially prevents the legal document from performing its stated professional function.
- `B-contextual-proportionality`: use `E4-contextual-workflow-proportionality`, type `E4`, channel `candidate`, pass 5. Report only when a restriction is materially disproportionate to the actual action, permission, risk, and reader context.
- `B-rhetorical-naturalness`: use `E10-rhetorical-logic-naturalness`, type `E10`, channel `style`, E10. Report a specific local defect in causal logic, center, or natural expression. Never use a bare label such as “AI味”.

For Lane B, check the positive fixture, the negative fixture, and the zone exception before returning a finding. If the passage falls within a quoted prompt, code block, UI quote, source quote, legal quotation, counterexample, or intentionally preserved author voice, return no Lane B finding unless the chapter itself asks to edit that quoted object.

Apply these additional controls without adding a new rule ID:

- A generic pattern such as formality, colloquial wording, parallel structure, a transition phrase, or suspected “AI style” is never sufficient by itself. Explain the local defect against the manuscript's purpose and confirmed voice anchor.
- A reader-prerequisite gap may use the existing professional-task-effect route only when the promised task is materially blocked for the declared audience and the missing explanation is not supplied elsewhere in the reviewed scope. “More explanation might help” is not enough.
- Do not flatten a confirmed author voice into a generic professional register. A local voice anchor is positive evidence, not text to imitate mechanically across unrelated sections.
- Disclosure, compliance, and limitation language must be judged in its structural role. Do not repeat the same warning in every narrative paragraph when a confirmed front-matter or rules section already carries it.
- If an accepted edit adds, removes, or moves a section, inspect the affected cross-references and evidence anchors. Do not treat line-level naturalness as proof that the manuscript remains structurally coherent.

## Stability and identity

- Canonical identity is the frozen endpoint fingerprint: rule ID plus one or two endpoint anchors. Channel, confidence, evidence strength, source pass, lane, and rubric are attributes, not identity.
- Calculate stability from three raw runs of the same chapter.
- Report each chapter separately. The threshold is `semantic_stability_rate >= 0.50` for each chapter.
- A pooled value across chapters may appear only as `pooled_across_chapters, not the frozen unit`.
- Keep attribute drift visible even when an item reaches 2/3 consensus.

## Development and holdout

Every issue used to design the rubric, prompt, or fixtures is development data. Development data cannot be split or reused as final holdout. A final holdout must use a newly frozen chapter and new data, with a line-by-line human baseline, three raw model runs, tool-assisted review, independent review, and user adjudication.

Return only JSON conforming to `schemas/m3-model-response.schema.json`.
