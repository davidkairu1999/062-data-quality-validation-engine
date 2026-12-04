"""Fixed rule interpreter: no executable expressions, plugins, or dynamic code."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

MAX_FILE_BYTES = 4 * 1024 * 1024
MAX_CONFIG_BYTES = 64 * 1024
MAX_ROWS = 10_000
MAX_RECORD_BYTES = 4096
MAX_RULES = 50
MAX_FIELDS = 20
MAX_SAMPLES = 20
IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}\Z")
INTEGER = re.compile(r"(?:0|-?[1-9][0-9]{0,15})\Z")
NUMBER = re.compile(r"-?(?:0|[1-9][0-9]{0,15})(?:\.[0-9]{1,9})?\Z")
TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})\Z")
TYPES = {"integer", "number", "string", "boolean", "date", "timestamp"}
MISSING = object()


class QualityError(ValueError):
    """Controlled configuration, syntax, schema, or resource-bound error."""


def _read(path: str | Path, limit: int) -> bytes:
    p = Path(os.path.abspath(path))
    if p != p.resolve() or p.is_symlink():
        raise QualityError("symbolic-link input paths are not permitted")
    try:
        if not p.is_file() or p.stat().st_size > limit:
            raise QualityError("input must be a bounded regular file")
        with p.open("rb") as stream:
            data = stream.read(limit + 1)
        if len(data) > limit:
            raise QualityError("input byte limit exceeded")
        return data
    except OSError as exc:
        raise QualityError("input cannot be read") from exc


def _object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise QualityError("duplicate JSON object key")
        result[key] = value
    return result


def _constant(token: str):
    raise QualityError("nonfinite JSON tokens are invalid")


def _decimal(token: str) -> Decimal:
    value = Decimal(token)
    if (
        not value.is_finite()
        or len(value.as_tuple().digits) > 28
        or not -9 <= value.as_tuple().exponent <= 18
        or abs(value) > 10**15
    ):
        raise QualityError("JSON number exceeds precision or magnitude limits")
    return value


def _json(text: str):
    try:
        return json.loads(
            text, object_pairs_hook=_object, parse_float=_decimal, parse_constant=_constant
        )
    except (ValueError, InvalidOperation, RecursionError) as exc:
        raise QualityError("invalid JSON syntax or numeric bounds") from exc


def _identifier(value: object) -> bool:
    return isinstance(value, str) and IDENTIFIER.fullmatch(value) is not None


def _missing(value: object) -> str | None:
    if value is MISSING:
        return "missing"
    if value is None:
        return "null"
    if value == "":
        return "empty"
    return None


def _typed(value: object, kind: str, input_format: str):
    reason = _missing(value)
    if reason:
        raise QualityError(reason)
    try:
        if kind == "string":
            if not isinstance(value, str) or len(value) > 1024:
                raise ValueError
            value.encode("utf-8")
            return value
        if kind == "integer":
            if input_format == "csv":
                if not isinstance(value, str) or not INTEGER.fullmatch(value):
                    raise ValueError
                value = int(value)
            if type(value) is not int or abs(value) > 10**15:
                raise ValueError
            return value
        if kind == "number":
            if input_format == "csv":
                if not isinstance(value, str) or not NUMBER.fullmatch(value):
                    raise ValueError
                value = Decimal(value)
            if type(value) not in (int, Decimal):
                raise ValueError
            value = Decimal(value)
            if not value.is_finite() or abs(value) > 10**15 or value.as_tuple().exponent < -9:
                raise ValueError
            return value
        if kind == "boolean":
            if input_format == "csv":
                if value not in ("true", "false"):
                    raise ValueError
                return value == "true"
            if type(value) is not bool:
                raise ValueError
            return value
        if kind == "date":
            if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                raise ValueError
            return date.fromisoformat(value)
        if not isinstance(value, str) or not TIMESTAMP.fullmatch(value):
            raise ValueError
        if not value.endswith("Z") and (int(value[-5:-3]) > 23 or int(value[-2:]) > 59):
            raise ValueError
        return datetime.fromisoformat(value).astimezone(UTC)
    except (ValueError, InvalidOperation, UnicodeError, OverflowError) as exc:
        raise QualityError("invalid_type") from exc


def _config(path: str | Path) -> tuple[dict, str]:
    data = _read(path, MAX_CONFIG_BYTES)
    try:
        config = _json(data.decode("utf-8"))
    except UnicodeError as exc:
        raise QualityError("configuration is not UTF-8") from exc
    if not isinstance(config, dict) or set(config) != {
        "version",
        "fields",
        "sample_limit",
        "rules",
    }:
        raise QualityError("configuration root schema mismatch")
    if type(config["version"]) is not int or config["version"] != 1:
        raise QualityError("unsupported configuration version")
    fields = config["fields"]
    if not isinstance(fields, dict) or not 1 <= len(fields) <= MAX_FIELDS:
        raise QualityError("fields must be a bounded nonempty object")
    for field, kind in fields.items():
        if not _identifier(field) or not isinstance(kind, str) or kind not in TYPES:
            raise QualityError("invalid field name or logical type")
    limit = config["sample_limit"]
    if type(limit) is not int or not 0 <= limit <= MAX_SAMPLES:
        raise QualityError("invalid sample_limit")
    rules = config["rules"]
    if not isinstance(rules, list) or not 1 <= len(rules) <= MAX_RULES:
        raise QualityError("rules must be a bounded nonempty array")
    common = {"id", "kind", "field", "severity", "max_failures"}
    seen = set()
    for rule in rules:
        if not isinstance(rule, dict) or not common <= set(rule):
            raise QualityError("rule schema mismatch")
        rule_id = rule["id"]
        if not _identifier(rule_id) or rule_id in seen:
            raise QualityError("invalid or duplicate rule identifier")
        seen.add(rule_id)
        kind = rule["kind"]
        if not isinstance(kind, str) or kind not in {
            "required",
            "type",
            "range",
            "enum",
            "unique",
            "compare",
        }:
            raise QualityError("unknown rule kind")
        field = rule["field"]
        if not isinstance(field, str) or field not in fields:
            raise QualityError("undeclared rule field")
        if rule["severity"] not in ("error", "warning"):
            raise QualityError("invalid severity")
        threshold = rule["max_failures"]
        if type(threshold) is not int or not 0 <= threshold <= MAX_ROWS:
            raise QualityError("invalid failure threshold")
        extras = set(rule) - common
        if kind in {"required", "type", "unique"}:
            if extras:
                raise QualityError("unknown rule option")
        elif kind == "range":
            if (
                not extras
                or not extras <= {"min", "max"}
                or fields[field] not in {"integer", "number"}
            ):
                raise QualityError("invalid range definition")
            for bound in extras:
                try:
                    _typed(rule[bound], fields[field], "jsonl")
                except QualityError as exc:
                    raise QualityError("invalid range bound") from exc
            if "min" in rule and "max" in rule and rule["min"] > rule["max"]:
                raise QualityError("range minimum exceeds maximum")
        elif kind == "enum":
            values = rule.get("values")
            if extras != {"values"} or not isinstance(values, list) or not 1 <= len(values) <= 100:
                raise QualityError("invalid enumeration")
            try:
                normalized = [_typed(v, fields[field], "jsonl") for v in values]
            except QualityError as exc:
                raise QualityError("enumeration value violates declared type") from exc
            if len(set(normalized)) != len(normalized):
                raise QualityError("duplicate enumeration values")
        else:
            other = rule.get("other_field")
            operator = rule.get("operator")
            if (
                extras != {"other_field", "operator"}
                or not isinstance(other, str)
                or other not in fields
                or fields[other] != fields[field]
            ):
                raise QualityError("comparison requires declared fields of the same type")
            if operator not in ("eq", "ne", "lt", "le", "gt", "ge"):
                raise QualityError("invalid comparison operator")
            if fields[field] == "boolean" and operator not in ("eq", "ne"):
                raise QualityError("boolean comparison supports equality only")
    return config, hashlib.sha256(data).hexdigest()


def load_config(path: str | Path) -> dict:
    """Validate the complete configuration without reading dataset contents."""
    return _config(path)[0]


def _rows(data: bytes, input_format: str, fields: dict) -> list[dict]:
    try:
        text = data.decode("utf-8")
        if input_format == "csv":
            reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
            headers = reader.fieldnames
            if (
                not headers
                or len(headers) != len(set(headers))
                or not set(headers) <= fields.keys()
            ):
                raise QualityError("invalid CSV header")
            iterator = reader
        else:
            lines = text.split("\n") if text else []
            if lines and lines[-1] == "":
                lines.pop()
            iterator = (_json(line) for line in lines)
        records = []
        for row in iterator:
            if len(records) >= MAX_ROWS:
                raise QualityError("dataset row limit exceeded")
            if not isinstance(row, dict) or not row.keys() <= fields.keys():
                raise QualityError("record schema mismatch")
            if input_format == "csv" and (None in row or None in row.values()):
                raise QualityError("CSV field count mismatch")
            encoded = json.dumps(row, ensure_ascii=False, default=str).encode("utf-8")
            if len(encoded) > MAX_RECORD_BYTES:
                raise QualityError("record byte limit exceeded")
            records.append(row)
        return records
    except (UnicodeError, csv.Error, ValueError, RecursionError) as exc:
        raise QualityError("invalid dataset syntax, schema or bounds") from exc


def _evaluate(rule: dict, row: dict, fields: dict, input_format: str, seen: set) -> str | None:
    raw = row.get(rule["field"], MISSING)
    kind = rule["kind"]
    if kind == "required":
        return _missing(raw)
    try:
        value = _typed(raw, fields[rule["field"]], input_format)
        if kind == "range":
            if ("min" in rule and value < rule["min"]) or ("max" in rule and value > rule["max"]):
                return "out_of_range"
        elif kind == "enum":
            allowed = {_typed(v, fields[rule["field"]], "jsonl") for v in rule["values"]}
            if value not in allowed:
                return "not_enumerated"
        elif kind == "unique":
            if value in seen:
                return "duplicate"
            seen.add(value)
        elif kind == "compare":
            other = _typed(
                row.get(rule["other_field"], MISSING), fields[rule["other_field"]], input_format
            )
            operators = {
                "eq": value == other,
                "ne": value != other,
                "lt": value < other,
                "le": value <= other,
                "gt": value > other,
                "ge": value >= other,
            }
            if not operators[rule["operator"]]:
                return "comparison_failed"
    except QualityError as exc:
        return str(exc)
    return None


def validate(input_path: str | Path, input_format: str, config_path: str | Path) -> dict:
    """Return bounded value-redacted rule counts; reject malformed sources entirely."""
    config, rules_hash = _config(config_path)
    if input_format not in ("csv", "jsonl"):
        raise QualityError("explicit input format must be csv or jsonl")
    data = _read(input_path, MAX_FILE_BYTES)
    rows = _rows(data, input_format, config["fields"])
    reports = []
    overall = "PASS"
    for rule in config["rules"]:
        result = {key: rule[key] for key in ("id", "kind", "severity", "max_failures")}
        result.update({"passed": 0, "failed": 0, "exceeded": False, "samples": []})
        seen = set()
        for number, row in enumerate(rows, 1):
            reason = _evaluate(rule, row, config["fields"], input_format, seen)
            if reason is None:
                result["passed"] += 1
            else:
                result["failed"] += 1
                if len(result["samples"]) < config["sample_limit"]:
                    result["samples"].append(
                        {"row": number, "field": rule["field"], "reason": reason}
                    )
        result["exceeded"] = result["failed"] > rule["max_failures"]
        if result["exceeded"]:
            if rule["severity"] == "error":
                overall = "FAIL"
            elif overall != "FAIL":
                overall = "WARN"
        reports.append(result)
    return {
        "version": 1,
        "rows": len(rows),
        "format": input_format,
        "input_sha256": hashlib.sha256(data).hexdigest(),
        "rules_sha256": rules_hash,
        "status": overall,
        "rules": reports,
    }


def render_text(report: dict) -> str:
    lines = [
        f"Status: {report['status']} | Rows: {report['rows']} | Format: {report['format']}",
        f"Input SHA-256: {report['input_sha256']}",
        f"Rules SHA-256: {report['rules_sha256']}",
    ]
    for rule in report["rules"]:
        lines.append(
            f"{rule['id']} [{rule['severity']}] passed={rule['passed']} "
            f"failed={rule['failed']} allowed={rule['max_failures']} "
            f"exceeded={str(rule['exceeded']).lower()}"
        )
        for sample in rule["samples"]:
            lines.append(f"  row={sample['row']} field={sample['field']} reason={sample['reason']}")
    return "\n".join(lines)
