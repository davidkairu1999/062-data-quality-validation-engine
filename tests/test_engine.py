"""Behavioral tests for bounded, declarative quality validation."""

import csv
import hashlib
import json
from copy import deepcopy

import pytest

from quality.core import QualityError, load_config, render_text, validate


def rule(kind="required", field="value", **extra):
    return {
        "id": "rule_1",
        "kind": kind,
        "field": field,
        "severity": "error",
        "max_failures": 0,
        **extra,
    }


def configuration(fields=None, rules=None, sample_limit=3):
    return {
        "version": 1,
        "fields": {"value": "integer"} if fields is None else fields,
        "sample_limit": sample_limit,
        "rules": [rule()] if rules is None else rules,
    }


def files(tmp_path, rows, config=None, input_format="jsonl", header=None):
    rules_path = tmp_path / "rules.json"
    rules_path.write_text(
        json.dumps(configuration() if config is None else config), encoding="utf-8"
    )
    data_path = tmp_path / ("data." + input_format)
    if input_format == "jsonl":
        data_path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    else:
        with data_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=header or list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    return data_path, rules_path


def check(tmp_path, rows, config=None, input_format="jsonl", header=None):
    data_path, rules_path = files(tmp_path, rows, config, input_format, header)
    return validate(data_path, input_format, rules_path)


def test_required_distinguishes_missing_null_empty_and_valid_zero(tmp_path):
    report = check(tmp_path, [{}, {"value": None}, {"value": ""}, {"value": 0}])
    assert report["status"] == "FAIL"
    assert report["rows"] == 4
    result = report["rules"][0]
    assert (result["passed"], result["failed"]) == (1, 3)
    assert {sample["reason"] for sample in result["samples"]} == {"missing", "null", "empty"}
    assert [sample["row"] for sample in result["samples"]] == [1, 2, 3]
    assert all(set(sample) == {"row", "field", "reason"} for sample in result["samples"])


@pytest.mark.parametrize(
    ("logical_type", "good", "bad"),
    [
        ("integer", 0, True),
        ("integer", -12, "12"),
        ("number", 1.25, "1.25"),
        ("number", 3, False),
        ("string", "synthetic", 123),
        ("boolean", False, 0),
        ("date", "2026-02-28", "2026-02-30"),
        ("timestamp", "2026-01-01T00:00:00Z", "2026-01-01T00:00:00"),
    ],
)
def test_jsonl_types_are_explicit(tmp_path, logical_type, good, bad):
    report = check(
        tmp_path,
        [{"value": good}, {"value": bad}],
        configuration({"value": logical_type}, [rule("type")]),
    )
    assert report["rules"][0]["passed"] == 1
    assert report["rules"][0]["failed"] == 1


@pytest.mark.parametrize(
    ("logical_type", "good", "bad"),
    [
        ("integer", "0", "01"),
        ("integer", "-2", "2.0"),
        ("number", "1.25", "NaN"),
        ("string", "hello", ""),
        ("boolean", "false", "False"),
        ("date", "2026-01-31", "2026-02-31"),
        ("timestamp", "2026-01-01T01:00:00+01:00", "2026-01-01"),
    ],
)
def test_csv_logical_types_use_canonical_lexemes(tmp_path, logical_type, good, bad):
    report = check(
        tmp_path,
        [{"value": good}, {"value": bad}],
        configuration({"value": logical_type}, [rule("type")]),
        "csv",
    )
    assert report["rules"][0]["passed"] == 1
    assert report["rules"][0]["failed"] == 1


def test_inclusive_range_boundaries_and_invalid_type(tmp_path):
    report = check(
        tmp_path,
        [{"value": n} for n in [-1, 0, 10, 11, "5"]],
        configuration(rules=[rule("range", min=0, max=10)]),
    )
    assert (report["rules"][0]["passed"], report["rules"][0]["failed"]) == (2, 3)


@pytest.mark.parametrize("bounds", [{"min": 0}, {"max": 0}])
def test_one_sided_ranges(tmp_path, bounds):
    report = check(
        tmp_path,
        [{"value": 0}, {"value": -1}, {"value": 1}],
        configuration(rules=[rule("range", **bounds)]),
    )
    assert report["rules"][0]["passed"] == 2


def test_decimal_ranges_are_exact(tmp_path):
    report = check(
        tmp_path,
        [{"value": 0.1}, {"value": 0.3}, {"value": 0.3001}],
        configuration({"value": "number"}, [rule("range", min=0.1, max=0.3)]),
    )
    assert report["rules"][0]["passed"] == 2
    assert report["rules"][0]["failed"] == 1


def test_enum_respects_declared_type_and_no_raw_values_are_reported(tmp_path):
    secret = "synthetic-value-must-not-leak"
    report = check(
        tmp_path,
        [{"value": "approved"}, {"value": secret}, {"value": 123}],
        configuration({"value": "string"}, [rule("enum", values=["approved", "held"])]),
    )
    assert (report["rules"][0]["passed"], report["rules"][0]["failed"]) == (1, 2)
    assert secret not in json.dumps(report)
    assert secret not in render_text(report)


def test_unique_counts_first_valid_value_once_and_rejects_missing(tmp_path):
    report = check(
        tmp_path,
        [{"value": 0}, {"value": 0}, {"value": 1}, {}, {"value": None}],
        configuration(rules=[rule("unique")]),
    )
    assert (report["rules"][0]["passed"], report["rules"][0]["failed"]) == (2, 3)


@pytest.mark.parametrize(
    ("operator", "pairs", "passed"),
    [
        ("eq", [(1, 1), (1, 2)], 1),
        ("ne", [(1, 1), (1, 2)], 1),
        ("lt", [(1, 2), (1, 1)], 1),
        ("le", [(1, 2), (1, 1), (2, 1)], 2),
        ("gt", [(2, 1), (1, 1)], 1),
        ("ge", [(2, 1), (1, 1), (1, 2)], 2),
    ],
)
def test_all_cross_field_operators(tmp_path, operator, pairs, passed):
    report = check(
        tmp_path,
        [{"value": left, "other": right} for left, right in pairs],
        configuration(
            {"value": "integer", "other": "integer"},
            [rule("compare", other_field="other", operator=operator)],
        ),
    )
    assert report["rules"][0]["passed"] == passed
    assert report["rules"][0]["failed"] == len(pairs) - passed


def test_cross_field_missing_or_wrong_type_is_failure_not_exception(tmp_path):
    report = check(
        tmp_path,
        [{"value": 1}, {"value": 1, "other": "bad"}, {"value": None, "other": 1}],
        configuration(
            {"value": "integer", "other": "integer"},
            [rule("compare", other_field="other", operator="le")],
        ),
    )
    assert report["rules"][0]["failed"] == 3


def test_timestamp_comparison_uses_utc_instants(tmp_path):
    report = check(
        tmp_path,
        [{"value": "2026-01-01T01:00:00+01:00", "other": "2026-01-01T00:00:00Z"}],
        configuration(
            {"value": "timestamp", "other": "timestamp"},
            [rule("compare", other_field="other", operator="eq")],
        ),
    )
    assert report["status"] == "PASS"


@pytest.mark.parametrize(
    ("severity", "threshold", "status", "exceeded"),
    [("error", 1, "PASS", False), ("error", 0, "FAIL", True), ("warning", 0, "WARN", True)],
)
def test_severity_threshold_boundary(tmp_path, severity, threshold, status, exceeded):
    report = check(
        tmp_path,
        [{"value": None}, {"value": 0}],
        configuration(rules=[rule(severity=severity, max_failures=threshold)]),
    )
    assert report["status"] == status
    assert report["rules"][0]["exceeded"] is exceeded
    assert report["rules"][0]["failed"] == 1


def test_error_failure_takes_precedence_over_warning(tmp_path):
    report = check(
        tmp_path,
        [{}],
        configuration(
            rules=[rule(id="warning", severity="warning"), rule(id="error", severity="error")]
        ),
    )
    assert report["status"] == "FAIL"


@pytest.mark.parametrize("sample_limit", [0, 1, 3])
def test_samples_are_bounded_independently_of_failure_count(tmp_path, sample_limit):
    report = check(tmp_path, [{}] * 20, configuration(sample_limit=sample_limit))
    assert report["rules"][0]["failed"] == 20
    assert len(report["rules"][0]["samples"]) == sample_limit


def test_empty_dataset_and_header_only_csv(tmp_path):
    for input_format in ("jsonl", "csv"):
        data, config = files(tmp_path, [], input_format=input_format, header=["value"])
        report = validate(data, input_format, config)
        assert report["rows"] == 0
        assert report["status"] == "PASS"
        assert report["rules"][0]["passed"] == report["rules"][0]["failed"] == 0


def test_deterministic_hashes_reports_and_source_preservation(tmp_path):
    data, config = files(tmp_path, [{"value": 0}, {"value": None}])
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in (data, config)}
    first = validate(data, "jsonl", config)
    second = validate(data, "jsonl", config)
    assert first == second
    assert first["input_sha256"] == hashlib.sha256(data.read_bytes()).hexdigest()
    assert first["rules_sha256"] == hashlib.sha256(config.read_bytes()).hexdigest()
    assert render_text(first) == render_text(second)
    assert all((p.read_bytes(), p.stat().st_mtime_ns) == original for p, original in before.items())


@pytest.mark.parametrize(
    "mutate",
    [
        lambda c: c.update(version=2),
        lambda c: c.update(version=True),
        lambda c: c.update(extra="unsupported"),
        lambda c: c.pop("fields"),
        lambda c: c.update(fields={}),
        lambda c: c.update(fields={"value": "expression"}),
        lambda c: c.update(fields={"bad field": "integer"}),
        lambda c: c.update(sample_limit=-1),
        lambda c: c.update(sample_limit=21),
        lambda c: c.update(sample_limit=True),
        lambda c: c.update(rules=[]),
        lambda c: c.update(rules=[rule(), rule()]),
        lambda c: c["rules"][0].update(kind="execute"),
        lambda c: c["rules"][0].update(field="undeclared"),
        lambda c: c["rules"][0].update(severity="critical"),
        lambda c: c["rules"][0].update(max_failures=-1),
        lambda c: c["rules"][0].update(max_failures=True),
        lambda c: c["rules"][0].update(expression="__import__('os')"),
        lambda c: c["rules"][0].pop("id"),
        lambda c: c.update(rules=[rule("range")]),
        lambda c: c.update(rules=[rule("range", min=10, max=0)]),
        lambda c: c.update(rules=[rule("enum", values=[])]),
        lambda c: c.update(rules=[rule("enum", values=[1, 1])]),
        lambda c: c.update(rules=[rule("enum", values=[True])]),
        lambda c: c.update(rules=[rule("compare", other_field="missing", operator="eq")]),
        lambda c: c.update(rules=[rule("compare", other_field="value", operator="python")]),
    ],
)
def test_complete_configuration_rejects_malformed_definitions(tmp_path, mutate):
    config = deepcopy(configuration())
    mutate(config)
    _, rules_path = files(tmp_path, [], config)
    with pytest.raises(QualityError) as direct:
        load_config(rules_path)
    with pytest.raises(QualityError) as before_input:
        validate(tmp_path / "does-not-exist.jsonl", "jsonl", rules_path)
    assert str(before_input.value) == str(direct.value)


def test_cross_field_comparison_rejects_mismatched_logical_types(tmp_path):
    config = configuration(
        {"value": "integer", "other": "string"},
        [rule("compare", other_field="other", operator="eq")],
    )
    _, path = files(tmp_path, [], config)
    with pytest.raises(QualityError):
        load_config(path)


@pytest.mark.parametrize(
    "content",
    [
        "\n",
        "not-json\n",
        "[]\n",
        '{"value":1,"value":2}\n',
        '{"value":NaN}\n',
        '{"value":Infinity}\n',
        '{"value":' + "9" * 5000 + "}\n",
        '{"value":"\\ud800"}\n',
        '{"unknown":1}\n',
    ],
)
def test_malformed_jsonl_is_fatal(tmp_path, content):
    data, config = files(tmp_path, [])
    data.write_text(content)
    with pytest.raises(QualityError):
        validate(data, "jsonl", config)


@pytest.mark.parametrize(
    "content",
    ["", "value,value\n1,2\n", "unknown\n1\n", "value\n1,2\n", 'value\n"unterminated\n'],
)
def test_malformed_csv_is_fatal(tmp_path, content):
    data, config = files(tmp_path, [])
    data.write_text(content)
    with pytest.raises(QualityError):
        validate(data, "csv", config)


def test_unknown_input_format_rejected(tmp_path):
    data, config = files(tmp_path, [{"value": 1}])
    with pytest.raises(QualityError):
        validate(data, "python", config)


def test_row_limit_is_enforced(tmp_path, monkeypatch):
    import quality.core as core

    data, config = files(tmp_path, [{"value": 1}] * 3)
    monkeypatch.setattr(core, "MAX_ROWS", 2)
    with pytest.raises(QualityError):
        validate(data, "jsonl", config)


def test_record_byte_limit_is_enforced(tmp_path, monkeypatch):
    import quality.core as core

    data, config = files(tmp_path, [{"value": "abcdefghijk"}])
    monkeypatch.setattr(core, "MAX_RECORD_BYTES", 5)
    with pytest.raises(QualityError):
        validate(data, "jsonl", config)


def test_file_byte_limit_is_enforced(tmp_path, monkeypatch):
    import quality.core as core

    data, config = files(tmp_path, [{"value": 1}])
    monkeypatch.setattr(core, "MAX_FILE_BYTES", 5)
    with pytest.raises(QualityError):
        validate(data, "jsonl", config)


def test_unreadable_input_path_is_controlled_error(tmp_path):
    _, config = files(tmp_path, [])
    with pytest.raises(QualityError):
        validate(tmp_path / "missing", "jsonl", config)


@pytest.mark.parametrize(
    "token", ["1e99999999999999999999999999999", "1e-99999999999999999999999999999"]
)
def test_unrepresentable_decimal_exponents_are_controlled_errors(tmp_path, token):
    data, config = files(tmp_path, [])
    data.write_text('{"value":' + token + "}\n")
    with pytest.raises(QualityError):
        validate(data, "jsonl", config)
    config.write_text(
        '{"version":1,"fields":{"value":"number"},"sample_limit":0,"rules":'
        '[{"id":"r","kind":"range","field":"value","severity":"error",'
        '"max_failures":0,"min":' + token + "}]}"
    )
    with pytest.raises(QualityError):
        load_config(config)


def test_symbolic_link_inputs_are_rejected_without_modifying_target(tmp_path):
    data, config = files(tmp_path, [{"value": 1}])
    link = tmp_path / "alias.jsonl"
    link.symlink_to(data)
    before = data.read_bytes()
    with pytest.raises(QualityError):
        validate(link, "jsonl", config)
    assert data.read_bytes() == before


def test_invalid_utf8_input_and_config_are_controlled_errors(tmp_path):
    data, config = files(tmp_path, [])
    data.write_bytes(b"\xff")
    with pytest.raises(QualityError):
        validate(data, "jsonl", config)
    config.write_bytes(b"\xff")
    with pytest.raises(QualityError):
        load_config(config)


@pytest.mark.parametrize("separator", ["\u2028", "\u0085"])
def test_unicode_string_separators_are_not_jsonl_record_delimiters(tmp_path, separator):
    data, config = files(tmp_path, [], configuration({"value": "string"}, [rule("type")]))
    data.write_text(json.dumps({"value": "a" + separator + "b"}, ensure_ascii=False) + "\n")
    report = validate(data, "jsonl", config)
    assert report["rows"] == 1
    assert report["status"] == "PASS"


def test_jsonl_crlf_is_accepted_but_extra_blank_record_is_rejected(tmp_path):
    data, config = files(tmp_path, [])
    data.write_bytes(b'{"value":1}\r\n{"value":2}\r\n')
    report = validate(data, "jsonl", config)
    assert report["rows"] == 2 and report["status"] == "PASS"
    data.write_bytes(b'{"value":1}\n\n')
    with pytest.raises(QualityError):
        validate(data, "jsonl", config)
