# Verification

Tests exercise all six supported rule kinds, all declared types, threshold equality/excess, missing/null/empty/zero semantics, duplicate handling, syntax and configuration failures, deterministic output, byte/record/row bounds, redacted sample caps, source bytes/mtimes, and actual CLI processes. Decimal overflow and valid Unicode line-separator characters are regression cases. No mocks substitute for the actual parser/rule evaluator.

The release process records actual final test counts, statement/branch coverage, dependency audit, source/wheel builds and clean installed-wheel execution here and in `docs/quality.json`. The demonstration runs `scripts/demo.py` with real subprocesses and checks JSONL and CSV failures, a valid PASS, warning-only WARN, exit codes 0/1/2, configuration-first rejection, unchanged fixture hashes/mtimes and cleanup of the uniquely owned temporary directory.

This application has no third-party runtime dependencies, databases, containers, background services or network endpoints. Image scanning is not applicable. Vulnerability auditing applies to locked development tools. No performance improvement, production scalability or privacy certification is claimed; redaction prevents values from entering the generated violation samples, while callers still own the files they select.

Use README commands to reproduce. Personal learning remains pending; cross-dataset referential integrity remains reserved and unimplemented.

## Recorded authoring verification — 2026-12-03 (America/New_York)

The full quality runner passed: Ruff lint and format, pytest, dependency consistency, hash-locked dependency audit, source/wheel builds, and a clean installed-wheel demonstration.

- Tests: 97 collected, 0 failures, 0 errors, 0 skipped.
- Statements: 292/303 (96.37%).
- Branches: 157/166 (94.58%).
- Combined coverage: 95.74%.
- Dependency audit: 39 distributions, 0 known findings at audit time.
- Installed wheel: verified package import from isolated environment; real synthetic demo passed; temporary wheel environment removed.

Machine-readable measurements: [quality.json](quality.json). Actual captured demonstration: [demo.txt](demo.txt). This authoring evidence is distinct from Linux GitHub Actions; the batch release checkpoint records the matching published SHA and successful CI run. Dependency audit coverage does not constitute a complete native-library or container image security assessment. Personal documentation review, code walkthrough and independent practice remain pending.
