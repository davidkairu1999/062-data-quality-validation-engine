"""Validate bounded synthetic CSV/JSONL through a fixed declarative rule set."""

import argparse
import json
import sys

from .core import QualityError, render_text, validate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("validate")
    check.add_argument("--input", required=True)
    check.add_argument("--format", required=True, choices=("csv", "jsonl"))
    check.add_argument("--rules", required=True)
    check.add_argument("--report", choices=("json", "text"), default="json")
    args = parser.parse_args(argv)
    try:
        result = validate(args.input, args.format, args.rules)
    except QualityError as exc:
        print(json.dumps({"error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2
    print(
        json.dumps(result, sort_keys=True, indent=2)
        if args.report == "json"
        else render_text(result)
    )
    return 1 if result["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
