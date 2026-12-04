# Project 062 — Data Quality Validation Engine

## Implemented scope

Implemented a standalone, declarative Python data-quality engine for bounded synthetic CSV and JSONL. A versioned field/rule configuration supports required checks, strict logical types, numeric ranges, enumerations, unique keys and cross-field comparisons. Complete configuration validation precedes dataset access. Exact counts, severity, absolute thresholds, bounded redacted samples and input/rules SHA-256 fingerprints appear in deterministic text/JSON reports with meaningful CLI statuses.

## Engineering decisions

Rules come from a fixed interpreter rather than executable expressions. CSV has explicit canonical conversions; JSONL preserves native types so booleans cannot silently become integers. Exact Decimal arithmetic supports numeric range/comparison checks. Missing/null/empty values remain separate reasons and typed-rule failures. Every row contributes to each rule's pass/fail accounting; sample caps do not change totals. Threshold equality is allowed, and warning-only excess returns WARN without blocking the process.

## Evidence and limits

Automated tests and actual subprocess demonstrations verify behavior, validation failures, source preservation, deterministic reports and resource limits. See `verification.md` for measured final results and `demo.txt` for captured output. This educational batch validator deliberately limits source size, rows, fields, rules and samples. It has no persistent state, external services or arbitrary code interface.

## Draft résumé evidence

Built a declarative Python data-quality engine with six fixed rule types, strict CSV/JSONL semantics, exact numeric comparisons, configurable thresholds, value-redacted bounded reports and automated input-preservation/CLI verification.

## Learning status

Personal documentation review, code walkthrough and independent practice remain pending. Bounded referential-integrity validation across two selected datasets is reserved and unimplemented. Publication and matching CI evidence are recorded by the release checkpoint.
