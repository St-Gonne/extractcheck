"""Check visible values against labelled, synthetic source locations."""

from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from io import BytesIO
import json
import re
from pathlib import Path

from .contracts import validate_unit
from .evaluate import canonical_json
from .probes import PROBES, Case, generate, parse_rows, read_control
from .safety import SafetyViolation, atomic_json, deny_python_network, secure_directory


def digest(obj) -> str:
    return sha256(canonical_json(obj).encode()).hexdigest()


def classify(case: Case, values: list[str]) -> str:
    if not values:
        return "missing"
    if len(values) != 1:
        return "duplicate"
    value = values[0]
    if value == case.value:
        return "pass"
    if value in {"", "NaN", "NaT"}:
        return "lost"
    if case.kind in {"number", "formula"}:
        if not re.fullmatch(
            r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", value
        ):
            return "lost" if value.lower() in {"inf", "infinity"} else "changed"
        try:
            observed = Decimal(value)
        except InvalidOperation:
            return "changed"
        expected = Decimal(case.value)
        if not observed.is_finite():
            return "lost"
        if observed == expected:
            return "pass"
        if observed.is_zero():
            return "rounded_to_zero"
        if observed.is_signed() != expected.is_signed():
            return "sign_changed"
    return "changed"


def location(name, row):
    if name.endswith(".xlsx"):
        return "cell", {"sheet_index": 0, "cell": f"B{row}"}
    if name.endswith(".pdf"):
        return "block", {"page_number": 1, "block_index": row - 2}
    table = {"table_index": 0, "row_index": row - 1, "column_index": 1}
    if name.endswith(".pptx"):
        table["slide_number"] = 1
    return "table", table


def score(name, source_hash, rows, lane="candidate"):
    results = {}
    for i, case in enumerate(PROBES[name], 2):
        key = f"{name}/{case.label}"
        values = [v for label, v in rows if label == case.label]
        verdict = classify(case, values)
        unit_type, locator = location(name, i)
        unit = {
            "schema_version": 1,
            "run_id": "fidelity",
            "sample_id": name,
            "source_kind": "synthetic",
            "source_sha256": source_hash,
            "lane": lane,
            "unit_id": key,
            "unit_type": unit_type,
            "locator": locator,
            "content_hashes": {"observed": digest(values)},
            "status": "ok" if verdict == "pass" else "partial",
            "warnings": ["flattened_provenance"],
        }
        validate_unit(unit)
        results[key] = {"verdict": verdict, "kind": case.kind, "unit": unit}
    return results


def changes(old, new):
    if old.keys() != new.keys():
        raise SafetyViolation("baseline case set differs")
    diff = {"regressions": [], "fixes": [], "changed_failures": []}
    for key in sorted(new):
        before, after = old[key], new[key]
        if before["verdict"] == after["verdict"] == "pass":
            continue
        if before["verdict"] == "pass":
            diff["regressions"].append(key)
        elif after["verdict"] == "pass":
            diff["fixes"].append(key)
        elif before != after:
            diff["changed_failures"].append(key)
    return diff


def compare_baseline(path, report):
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 1_000_000:
            raise SafetyViolation("expected a small regular baseline report")
        old = json.loads(path.read_bytes())
        if (
            old.pop("report_sha256") != digest(old)
            or any(
                old[k] != report[k] for k in ("schema", "suite", "adapter", "sources")
            )
            or old["network_attempts"]
        ):
            raise SafetyViolation(
                "baseline integrity, suite, source or adapter mismatch"
            )
        delta = changes(old["checks"], report["checks"])
        report["baseline_sha256"] = digest(old)
        return delta
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise SafetyViolation("invalid baseline report") from None


def build_fidelity(output: Path, adapter: str, baseline: Path | None = None):
    if output.exists() or output.is_symlink():
        raise SafetyViolation("use a fresh output directory")
    if adapter not in {"native", "markitdown"}:
        raise SafetyViolation("unknown adapter")
    sources, checks = {}, {}
    packages = ["openpyxl", "python-docx", "python-pptx", "pypdf", "reportlab"]
    with deny_python_network() as attempts:
        try:
            if adapter == "markitdown":
                from markitdown import MarkItDown, StreamInfo

                packages += [
                    "markitdown",
                    "pandas",
                    "mammoth",
                    "pdfminer-six",
                    "pdfplumber",
                ]
                converter = MarkItDown(enable_plugins=False)
            versions = {key: version(key) for key in packages}
            for name in PROBES:
                data = generate(name)
                sources[name] = sha256(data).hexdigest()
                rows = read_control(name, data)
                control = score(name, sources[name], rows, "synthetic-control")
                if any(item["verdict"] != "pass" for item in control.values()):
                    raise SafetyViolation(f"source control failed for {name}")
                if adapter == "markitdown":
                    info = StreamInfo(extension=Path(name).suffix)
                    raw = converter.convert_stream(BytesIO(data), stream_info=info)
                    rows = parse_rows(name, raw.markdown)
                    checks.update(score(name, sources[name], rows))
                else:
                    checks.update(control)
        except (ImportError, PackageNotFoundError):
            raise SafetyViolation(f"install the {adapter} extra for fidelity") from None
        except SafetyViolation:
            raise
        except Exception:
            raise SafetyViolation(
                "fidelity run incomplete, check adapter dependencies"
            ) from None

    failures = sorted(key for key, item in checks.items() if item["verdict"] != "pass")
    report = {
        "schema": "fidelity-1",
        "adapter": adapter,
        "versions": versions,
        "suite": digest({n: [asdict(c) for c in cases] for n, cases in PROBES.items()}),
        "sources": sources,
        "checks": checks,
        "failures": failures,
        "network_attempts": len(attempts),
        "all_passed": not failures and not attempts,
    }
    if baseline is not None:
        report["delta"] = compare_baseline(baseline, report)
    report["report_sha256"] = digest(report)
    atomic_json(secure_directory(output) / "fidelity.json", report)
    return report
