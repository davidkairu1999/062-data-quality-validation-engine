# 062 — Data Quality Validation Engine

A bounded, standalone Python 3.12 validator for synthetic CSV and JSONL. Versioned JSON rules select six fixed rule types: required, logical type, numeric range, enumeration, uniqueness and cross-field comparison. Reports retain exact counts and small value-redacted samples. No expression language, executable plugins or arbitrary code is supported.

## Install and run

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements-dev.txt
.venv/bin/python -m pip install --no-deps --no-build-isolation -e .
.venv/bin/quality validate --input fixtures/records.jsonl --format jsonl --rules fixtures/rules.json --report json
.venv/bin/quality validate --input fixtures/records.csv --format csv --rules fixtures/rules.json --report text
.venv/bin/python scripts/demo.py
```

The included datasets intentionally fail some rules: the first two commands exit **1**. CLI exit **0** means PASS or warning-only WARN, **1** means an error-severity rule exceeded its threshold, and **2** means invalid configuration, input, format or usage. There is no database or server. Original files are read only; reports go to stdout and controlled errors to stderr.

## Configuration and input contracts

`fixtures/rules.json` is a complete example. The root contains exactly `version: 1`, `fields`, `sample_limit`, and `rules`. Field names and rule IDs match `[A-Za-z][A-Za-z0-9_]{0,63}`. Declare 1–20 fields and 1–50 rules. Each rule requires `id`, `kind`, `field`, `severity` (`error` or `warning`) and `max_failures` (0–10,000). Unknown options and undeclared fields fail before the dataset is opened.

| Rule kind | Additional options | Behavior |
| --- | --- | --- |
| `required` | None | Reject missing, JSON null and empty string |
| `type` | None | Validate the field's declared logical type |
| `range` | `min`, `max`, or both | Inclusive bounds for integer/number fields |
| `enum` | `values` | 1–100 distinct values matching the declared type |
| `unique` | None | First valid logical value passes; later occurrences fail |
| `compare` | `other_field`, `operator` | Same-type fields; `eq`, `ne`, `lt`, `le`, `gt`, `ge` |

Types are `string`, `integer`, `number`, `boolean`, `date`, and `timestamp`. JSONL requires native numeric/boolean values; strings that look like numbers remain strings. CSV contains strings and parses canonical integers, decimal numbers and lowercase `true`/`false` according to the declared type. Leading plus signs, integer leading zeroes and CSV numeric exponents are rejected. JSON numeric exponent notation is accepted within the same numeric precision/magnitude limits. Numbers use Decimal, not binary floating-point. Integer/number magnitudes are at most 10^15; numbers support at most nine fractional places. Strings are at most 1,024 characters.

Dates require real calendar `YYYY-MM-DD` values. Timestamps require second-resolution ISO timestamps with explicit `Z` or `±HH:MM` offsets, normalized to UTC; fractional seconds and naive times are rejected. Enumerated timestamps and unique timestamps compare equivalent UTC instants. Boolean comparison supports `eq` and `ne` only; strings compare by Unicode code-point order.

CSV headers must be unique declared field names. Missing declared columns are permitted so rules can report missing fields. Unknown columns, wrong row width and malformed syntax fail the whole input. JSONL requires one object per LF-delimited line, allows CRLF and one terminal newline, and rejects blank lines, duplicate JSON keys, nonfinite numbers, invalid encoding and unpaired surrogates. Unknown fields are fatal; absent declared fields remain distinguishable from JSON null, empty string and valid zero. Each source is at most 4 MiB and 10,000 rows. Each record's normalized JSON serialization is at most 4,096 bytes; configuration is at most 64 KiB. Empty JSONL and header-only CSV produce zero-row, vacuous PASS reports.

## Reports and thresholds

Every rule evaluates every row. `passed + failed == rows`; missing/empty/type-invalid values fail typed rules instead of being silently skipped. Required rules check presence only; pair them with type rules when needed. Unique rules do not insert invalid values into their seen set. A failure count **strictly greater than** `max_failures` exceeds the threshold. Counts and samples remain visible even when failures are tolerated.

Overall status is FAIL if any error rule exceeds its threshold, otherwise WARN if any warning rule exceeds it, otherwise PASS. `sample_limit` is 0–20 per rule; samples reveal only one-based data-row number, declared field and fixed reason code, never raw record values. Reports include input/configuration SHA-256 fingerprints and deterministic configuration-order rule results. Thresholds are absolute counts, not percentages. This is rule validation, not a claim that data is universally correct or safe.

## Verify and learn

```sh
mkdir -p .scratch evidence
.venv/bin/ruff check quality tests scripts
.venv/bin/ruff format --check quality tests scripts
.venv/bin/pytest --cov=quality --cov-branch --cov-report=term-missing --cov-report=json:evidence/coverage.json
.venv/bin/python -m pip check
.venv/bin/python -m pip_audit -r requirements-dev.txt --require-hashes --disable-pip
.venv/bin/python -m build --no-isolation
.venv/bin/python scripts/verify_wheel.py
```

See [architecture](docs/architecture.md), [verification](docs/verification.md), [actual demo](docs/demo.txt), [learning guide](docs/learning-guide.md), and [project report](docs/project-report.md). Personal review, walkthrough and independent practice remain pending. Cross-dataset referential integrity is reserved and unimplemented.
