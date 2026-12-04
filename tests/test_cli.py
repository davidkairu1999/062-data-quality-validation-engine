"""Exit-code and presentation contracts through real subprocesses and entry point."""

import json
import subprocess
import sys
from pathlib import Path

from quality.__main__ import main


def fixture(tmp_path, severity="error"):
    data = tmp_path / "input.jsonl"
    data.write_text('{"value":0}\n{}\n')
    config = tmp_path / "rules.json"
    config.write_text(
        json.dumps(
            {
                "version": 1,
                "fields": {"value": "integer"},
                "sample_limit": 2,
                "rules": [
                    {
                        "id": "required_value",
                        "kind": "required",
                        "field": "value",
                        "severity": severity,
                        "max_failures": 0,
                    }
                ],
            }
        )
    )
    return data, config


def arguments(data, config, report="json"):
    return [
        "validate",
        "--input",
        str(data),
        "--format",
        "jsonl",
        "--rules",
        str(config),
        "--report",
        report,
    ]


def invoke(args):
    return subprocess.run(
        [sys.executable, "-m", "quality", *args],
        cwd=Path(__file__).resolve().parents[1],
        text=True,
        capture_output=True,
        timeout=10,
        check=False,
    )


def test_subprocess_failure_json_and_warning_text(tmp_path):
    data, config = fixture(tmp_path)
    failed = invoke(arguments(data, config))
    assert failed.returncode == 1, failed.stderr
    assert json.loads(failed.stdout)["status"] == "FAIL"
    data, config = fixture(tmp_path, "warning")
    warning = invoke(arguments(data, config, "text"))
    assert warning.returncode == 0, warning.stderr
    assert "WARN" in warning.stdout
    assert "required_value" in warning.stdout


def test_inprocess_json_and_text_reports(tmp_path, capsys):
    data, config = fixture(tmp_path)
    assert main(arguments(data, config)) == 1
    assert json.loads(capsys.readouterr().out)["status"] == "FAIL"
    data.write_text('{"value":0}\n')
    assert main(arguments(data, config, "text")) == 0
    assert "PASS" in capsys.readouterr().out


def test_input_error_has_exit_two_and_no_traceback(tmp_path, capsys):
    data, config = fixture(tmp_path)
    data.write_text('{"value":NaN}\n')
    assert main(arguments(data, config)) == 2
    error = capsys.readouterr().err
    assert error and "Traceback" not in error
    actual = invoke(arguments(data, config))
    assert actual.returncode == 2
    assert "Traceback" not in actual.stderr


def test_help_and_invalid_command():
    assert invoke(["--help"]).returncode == 0
    invalid = invoke(["execute"])
    assert invalid.returncode == 2
    assert "usage:" in invalid.stderr


def test_unrepresentable_decimal_returns_error_without_traceback(tmp_path):
    data, config = fixture(tmp_path)
    data.write_text('{"value":1e99999999999999999999999999999}\n')
    result = invoke(arguments(data, config))
    assert result.returncode == 2
    assert "Traceback" not in result.stderr
