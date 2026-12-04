# Learning guide — pending personal study

Personal documentation review, source walkthrough and independently implemented change remain **pending**.

Read `fixtures/rules.json` and both data fixtures first, then `_config`, `_rows`, `_typed`, `_evaluate`, `validate`, and `render_text` in `quality/core.py`. Follow the CLI exit mapping in `quality/__main__.py`, then compare the test oracle and actual `docs/demo.txt` output.

## Prediction and debugging exercises

1. Predict required/type outcomes for a missing key, JSON null, empty string, integer zero, boolean false and the string `"0"`. Compare JSONL with CSV.
2. Put a failure count exactly at the configured threshold, then one above it. Explain why all violations remain visible even when the overall status is PASS.
3. Repeat a valid unique value three times; predict which rows fail. Then repeat a missing value and inspect how invalid values affect the seen set.
4. Introduce an invalid option in the final rule while selecting a nonexistent input. Trace why configuration validation fails first.
5. Compare the same instant in two UTC offsets under a unique or comparison rule. Explain canonicalization before equality.
6. Lower sample_limit to zero and increase invalid rows. Verify exact counts without raw-value samples.

## Interview questions

- How does a required check differ from a type check?
- Why is `bool` being a Python subclass of `int` a validation hazard?
- What does a failure threshold mean when data volume changes?
- Why are counts and bounded samples separate concerns?
- How can uniqueness stay correct while memory remains explicitly bounded?
- Why should invalid schema/configuration fail before processing begins?
- How do exact source fingerprints help make a validation report reproducible?

## Reserved independent learner challenge

**Unimplemented:** Add bounded referential-integrity validation across two explicitly selected datasets. Define ownership, input limits, key types, duplicate policy, unmatched-key counts and value-redacted samples. Preserve source bytes and existing exit-code behavior. Personal learning completion must await actual review, walkthrough and independent implementation.
