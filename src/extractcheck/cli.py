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
    synthetic = subparsers.add_parser(
        "synthetic", help="run the privacy-free four-format proof"
    )
    synthetic.add_argument("--output", required=True, type=Path)
    compare = subparsers.add_parser(
        "compare",
        help="compare the bundled reference adapter with an independent census",
    )
    compare.add_argument("--output", required=True, type=Path)
    fidelity = subparsers.add_parser(
        "fidelity", help="check labelled values across four formats"
    )
    fidelity.add_argument("--output", required=True, type=Path)
    fidelity.add_argument(
        "--adapter", choices=["native", "markitdown"], default="native"
    )
    fidelity.add_argument(
        "--baseline", type=Path, help="compare with an earlier fidelity.json"
    )
    args = parser.parse_args()
    if args.command == "fidelity":
        from .fidelity import build_fidelity

        try:
            report = build_fidelity(args.output, args.adapter, args.baseline)
        except SafetyViolation as exc:
            parser.error(str(exc))
        summary = {
            k: report[k]
            for k in (
                "adapter",
                "all_passed",
                "failures",
                "network_attempts",
                "report_sha256",
            )
        }
        summary["total"] = len(report["checks"])
        passed = report["all_passed"]
        if "delta" in report:
            summary["delta"] = diff = report["delta"]
            passed = not (
                diff["regressions"]
                or diff["changed_failures"]
                or report["network_attempts"]
            )
        summary["gate_passed"] = passed
        print(json.dumps(summary, sort_keys=True))
        return 0 if passed else 1
    build = (
        build_synthetic_report
        if args.command == "synthetic"
        else build_reference_comparison
    )
    try:
        report = build(args.output)
    except SafetyViolation as exc:
        parser.error(str(exc))
    print(
        json.dumps(
            {
                "all_passed": report["all_passed"],
                "network_attempts": report["network_attempts"],
                "report_sha256": report["report_sha256"],
            },
            sort_keys=True,
        )
    )
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
