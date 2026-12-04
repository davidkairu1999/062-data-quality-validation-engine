# Architecture and invariants

```mermaid
flowchart LR
    C[Bounded versioned rules] --> V[Validate complete configuration]
    V --> I[Read one bounded input snapshot]
    I --> P[Strict CSV or JSONL parser]
    P --> R[Fixed rule evaluator]
    R --> A[Counts, thresholds, redacted samples]
    A --> J[JSON or text report]
```

`quality/core.py` owns configuration validation, bounded parsing, logical types, rule execution and rendering. `quality/__main__.py` owns argument choices, deterministic output and exit status. There is no eval, dynamic import, plugin execution or arbitrary expression interface. Full configuration validation finishes before the dataset is read; a late invalid rule cannot cause partial processing.

Each input and rules file is read once into a byte snapshot; SHA-256 identifies exactly those bytes. UTF-8 decoding and strict syntax checks precede record evaluation. Input row-schema failures abort the whole operation; declared-field absence remains available to required/type rules. Symlink paths are refused, source files are never modified, and all errors avoid raw input values. This assumes controlled local files; hostile same-user path races are outside scope.

Each rule maintains independent counts and at most 20 samples. Unique rules additionally maintain at most 10,000 canonical typed values. Logical numeric values use exact Decimal or integers, booleans cannot become integers, and date/timestamp parsing validates calendars and offsets. Each record is independently evaluated under every rule: invalid values are failures, not omitted observations. No mutation to the dataset is attempted.

Thresholds use `failed > max_failures`, so equality is permitted. Error-severity excess outranks warning excess. PASS can still include failures within configured thresholds; the report never erases those counts. Empty inputs are explicit zero-row reports. The output schema is version 1 with `rows`, `format`, `input_sha256`, `rules_sha256`, `status` and ordered `rules` containing IDs, kind, severity, counts, thresholds, exceeded flags and redacted samples.

Memory is bounded by 4 MiB source bytes, 10,000 normalized records, 50 rules, 20 declared fields and fixed sample limits. Uniqueness uses an in-memory seen set per active rule, discarded after the rule finishes. This is a bounded batch validator, not a streaming distributed quality service. Repeated validation is stateless and deterministic; restart simply reruns the same selected files.
