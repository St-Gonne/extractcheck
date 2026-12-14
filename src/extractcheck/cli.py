"""Command-line entry point."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .compare import build_reference_comparison
from .evaluate import build_synthetic_report
from .safety import SafetyViolation


def main() -> int:
    parser = argparse.ArgumentParser(prog="extractcheck")
    subparsers = parser.add_subparsers(dest="command", required=True)
    synthetic = subparsers.add_parser("synthetic", help="run the privacy-free four-format proof")
    synthetic.add_argument("--output", required=True, type=Path)
    compare = subparsers.add_parser(
        "compare", help="compare the bundled reference adapter with an independent census"
    )
    compare.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    build = build_synthetic_report if args.command == "synthetic" else build_reference_comparison
    try:
        report = build(args.output)
    except SafetyViolation as exc:
        parser.error(str(exc))
    print(json.dumps({
        "all_passed": report["all_passed"],
        "network_attempts": report["network_attempts"],
        "report_sha256": report["report_sha256"],
    }, sort_keys=True))
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
