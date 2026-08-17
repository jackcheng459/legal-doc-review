# Contributing

This release candidate is not yet open for public contribution.

When contribution opens:

1. Keep runtime logic generic and keep manuscript-specific data outside the repository.
2. Add deterministic positive and negative fixtures for mechanical rules.
3. Route semantic findings to human review only; never activate them as `error`.
4. Do not add network access, external transmission, source overwrite, or automatic publication as an implicit side effect.
5. Run the public smoke tests, vendor hash verification, leakage scan, and `skills-ref validate` before submitting a change.
6. Record third-party code or content in the SBOM and notices before distribution.

Final adjudication of legal, editorial, and publication decisions remains with the user.
