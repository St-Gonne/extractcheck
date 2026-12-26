import importlib.util
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from extractcheck.cli import main
from extractcheck.fidelity import build_fidelity, changes, classify, score
from extractcheck.probes import Case, PROBES, parse_rows
from extractcheck.safety import SafetyViolation

NATIVE = all(
    importlib.util.find_spec(m)
    for m in ("openpyxl", "docx", "pptx", "reportlab", "pypdf")
)


class FidelityTests(unittest.TestCase):
    def test_numeric_equivalence_preserves_scale_and_sign(self):
        case = Case("tiny", "1.2e-7", "number")
        for value, expected in [
            ("0.00000012", "pass"),
            ("-0.0", "rounded_to_zero"),
            ("-1.2e-7", "sign_changed"),
            ("NaN", "lost"),
            ("inf", "lost"),
            ("0.000000121", "changed"),
            ("?", "changed"),
        ]:
            self.assertEqual(classify(case, [value]), expected)
        self.assertEqual(classify(Case("code", "0007"), ["7"]), "changed")

    def test_blank_is_distinct_from_absent_and_duplicate(self):
        case = Case("empty", "", "blank")
        for values, status in [
            ([], "missing"),
            ([""], "pass"),
            (["", ""], "duplicate"),
            (["NaN"], "lost"),
            (["0"], "changed"),
        ]:
            self.assertEqual(classify(case, values), status)

    def test_swapped_values_cannot_pass_by_appearing_elsewhere(self):
        rows = parse_rows("slide.pptx", "| debit | 125.75 |\n| credit | -125.75 |")
        result = score("slide.pptx", "a" * 64, rows)
        self.assertEqual(result["slide.pptx/debit"]["verdict"], "sign_changed")
        self.assertEqual(result["slide.pptx/credit"]["verdict"], "sign_changed")
        self.assertEqual(result["slide.pptx/status"]["verdict"], "missing")

    def test_improvements_do_not_cancel_regressions(self):
        before = score(
            "blank.xlsx", "a" * 64, [("positive", "1.2e-7"), ("empty", "NaN")]
        )
        after = score(
            "blank.xlsx", "a" * 64, [("positive", "0"), ("empty", ""), ("zero", "0")]
        )
        delta = changes(before, after)
        self.assertEqual(delta["regressions"], ["blank.xlsx/positive"])
        self.assertEqual(delta["fixes"], ["blank.xlsx/empty", "blank.xlsx/zero"])
        with self.assertRaises(SafetyViolation):
            changes(before, {})

    def test_changed_failure_tracked_without_storing_content(self):
        old = score("tokens.xlsx", "a" * 64, [("region", "NaN")])
        new = score("tokens.xlsx", "a" * 64, [("region", "opaque-sentinel")])
        self.assertEqual(changes(old, new)["changed_failures"], ["tokens.xlsx/region"])
        self.assertNotIn("opaque-sentinel", json.dumps(new))

    def test_cli_baseline_gate(self):
        report = {
            "adapter": "native",
            "all_passed": False,
            "failures": ["old"],
            "network_attempts": 0,
            "checks": {},
            "report_sha256": "dummy",
        }
        delta = {"regressions": [], "fixes": [], "changed_failures": []}
        argv = ["extractcheck", "fidelity", "--output", "unused", "--baseline", "prior"]
        with (
            patch("sys.argv", argv),
            patch("sys.stdout", io.StringIO()),
            patch("extractcheck.fidelity.build_fidelity", return_value=report),
        ):
            report["delta"] = delta
            self.assertEqual(main(), 0)
            delta["changed_failures"] = ["old"]
            self.assertEqual(main(), 1)
            delta["regressions"] = ["new"]
            delta["changed_failures"] = []
            self.assertEqual(main(), 1)

    def test_failed_adapter_cannot_publish_a_pass(self):
        with (
            TemporaryDirectory() as d,
            patch(
                "extractcheck.fidelity.generate", side_effect=RuntimeError("sensitive")
            ),
        ):
            with self.assertRaises(SafetyViolation) as error:
                build_fidelity(Path(d) / "out", "native")
            self.assertNotIn("sensitive", str(error.exception))
            self.assertFalse((Path(d) / "out").exists())

    @unittest.skipUnless(NATIVE, "install native extra")
    def test_control_reproducibility_and_baseline_integrity(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            first = build_fidelity(root / "one", "native")
            self.assertEqual(first, build_fidelity(root / "two", "native"))
            self.assertTrue(first["all_passed"])
            self.assertEqual(first["network_attempts"], 0)
            self.assertEqual(len(first["checks"]), 56)
            baseline = root / "one" / "fidelity.json"
            self.assertNotIn(str(root), baseline.read_text())
            repeated = build_fidelity(root / "three", "native", baseline)
            self.assertFalse(any(repeated["delta"].values()))
            with self.assertRaises(SafetyViolation):
                build_fidelity(root / "one", "native")
            first["checks"].pop("codes.xlsx/account")
            baseline.write_text(json.dumps(first))
            with self.assertRaises(SafetyViolation):
                build_fidelity(root / "four", "native", baseline)

    @unittest.skipUnless(
        NATIVE and importlib.util.find_spec("markitdown"), "install markitdown extra"
    )
    def test_real_adapter_and_labelled_controls(self):
        with TemporaryDirectory() as d:
            report = build_fidelity(Path(d) / "out", "markitdown")
            self.assertEqual(set(report["sources"]), set(PROBES))
            self.assertEqual(report["network_attempts"], 0)
            for name in ("tokens.xlsx", "page.pdf", "slide.pptx", "table.docx"):
                self.assertTrue(
                    any(
                        report["checks"][f"{name}/{case.label}"]["verdict"] == "pass"
                        for case in PROBES[name]
                    ),
                    name,
                )
