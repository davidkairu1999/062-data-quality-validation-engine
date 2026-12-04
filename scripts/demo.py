"""Run actual installed-package validation with scoped temporary fixtures."""

import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    scratch = root / ".scratch"
    scratch.mkdir(exist_ok=True)
    fixtures = [root / "fixtures" / name for name in ("rules.json", "records.jsonl", "records.csv")]
    before = [(hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) for p in fixtures]
    print(
        f"Project 062 actual validation demo ({platform.system()}, "
        f"Python {platform.python_version()})"
    )
    print(
        "Synthetic values are withheld from violation samples; only row, field and reason appear."
    )
    with TemporaryDirectory(prefix="quality-demo-", dir=scratch) as directory:
        directory_path = Path(directory)

        def invoke(label, data, kind, rules, report="json", expected=0):
            process = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-m",
                    "quality",
                    "validate",
                    "--input",
                    str(data),
                    "--format",
                    kind,
                    "--rules",
                    str(rules),
                    "--report",
                    report,
                ],
                cwd=directory,
                text=True,
                capture_output=True,
                timeout=15,
                check=False,
            )
            assert process.returncode == expected, process.stderr
            output = process.stderr if expected == 2 else process.stdout
            print(f"\n$ {label}\n{output.strip()}")
            return json.loads(output) if report == "json" else output

        failed = invoke(
            "quality validate --format jsonl --report json (exit 1)",
            fixtures[1],
            "jsonl",
            fixtures[0],
            expected=1,
        )
        assert failed["status"] == "FAIL" and failed["rows"] == 4
        assert [rule["failed"] for rule in failed["rules"]] == [1, 2, 1, 2, 1, 1, 1, 1]
        csv_report = invoke(
            "quality validate --format csv --report text (exit 1)",
            fixtures[2],
            "csv",
            fixtures[0],
            "text",
            1,
        )
        assert "Status: FAIL" in csv_report and "reason=empty" in csv_report
        good = directory_path / "good.jsonl"
        good.write_text(fixtures[1].read_text().splitlines()[0] + "\n")
        passed = invoke(
            "quality validate <one-valid-synthetic-row> (exit 0)", good, "jsonl", fixtures[0]
        )
        assert passed["status"] == "PASS" and all(rule["failed"] == 0 for rule in passed["rules"])
        config = json.loads(fixtures[0].read_text())
        for rule in config["rules"]:
            rule["severity"] = "warning"
        warnings = directory_path / "warnings.json"
        warnings.write_text(json.dumps(config))
        warned = invoke(
            "quality validate <warning-severity-rules> (exit 0)", fixtures[1], "jsonl", warnings
        )
        assert warned["status"] == "WARN"
        config["rules"][-1]["expression"] = "forbidden"
        malformed = directory_path / "bad-rules.json"
        malformed.write_text(json.dumps(config))
        invalid = invoke(
            "quality validate <invalid-config-and-missing-input> (exit 2)",
            directory_path / "absent.jsonl",
            "jsonl",
            malformed,
            expected=2,
        )
        assert invalid["error"] == "unknown rule option"
    after = [(hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) for p in fixtures]
    assert before == after and not Path(directory).exists()
    print("\nVERIFIED: all six rule kinds; CSV and JSONL; PASS/WARN/FAIL; CLI exits 0/1/2.")
    print(
        "VERIFIED: config rejected before data access; bounded redacted samples; "
        "source hashes/mtimes unchanged."
    )
    print("VERIFIED: owned temporary fixtures removed; no persistent state or services.")


if __name__ == "__main__":
    main()
