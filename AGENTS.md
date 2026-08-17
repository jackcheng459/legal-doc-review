# Development rules

- Python baseline: 3.11 or later.
- Run: `python3 -m unittest discover -s tests -p 'test_*.py'`.
- Validate the Skill: `skills-ref validate skills/legal-doc-review`.
- Do not edit vendored packages in place. Update them through the recorded vendoring process.
- Do not add private corpus text, product-specific rules, absolute user paths, credentials, or real issue sets.
- Preserve no-network defaults, machine-readable failure envelopes, source-hash binding, coverage disclosure, and human final adjudication.
- Do not claim semantic value or automatic legal correctness from development fixtures or private production evidence.
