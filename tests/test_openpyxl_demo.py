from pathlib import Path
import importlib.util
import tempfile
import unittest

from tools.demo_openpyxl import run_demo


@unittest.skipUnless(importlib.util.find_spec("openpyxl"), "optional demo dependency not installed")
class OpenpyxlDemoTests(unittest.TestCase):
    def test_same_cells_and_locators_can_hide_loss_of_formula_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = run_demo(root / "first")
            second = run_demo(root / "second")
            self.assertEqual((root / "first" / "comparison.json").read_bytes(),
                             (root / "second" / "comparison.json").read_bytes())
            self.assertEqual({"cells": 5, "formula_cells": 1}, first["expected"])
            self.assertEqual(1, first["modes"]["formulas"]["formula_cells"])
            self.assertEqual(0, first["modes"]["cached_values"]["formula_cells"])
            location = {"sheet_index": 0, "cell": "B2"}
            self.assertEqual([location], first["modes"]["formulas"]["formula_locators"])
            self.assertEqual([], first["modes"]["cached_values"]["formula_locators"])
            self.assertEqual([location], first["formula_locators_missing_in_cached_values"])
            self.assertIn(location, first["modes"]["cached_values"]["locators"])
            self.assertTrue(first["expected_tradeoff_observed"])
            self.assertEqual(0, first["network_attempts"])
            self.assertEqual(0, first["private_sources_opened"])
            self.assertEqual(first["report_sha256"], second["report_sha256"])
            with self.assertRaises(FileExistsError):
                run_demo(root / "first")

    def test_uncached_formula_disappears_only_in_cached_value_mode(self):
        location = {"sheet_index": 0, "cell": "B2"}
        with tempfile.TemporaryDirectory() as directory:
            for omit_cache in (False, True):
                with self.subTest(omit_cache=omit_cache):
                    report = run_demo(Path(directory) / str(omit_cache),
                                      omit_formula_cache=omit_cache)
                    self.assertEqual({"cells": 5, "formula_cells": 1}, report["expected"])
                    formulas = report["modes"]["formulas"]
                    self.assertEqual(5, formulas["cells"])
                    self.assertEqual(1, formulas["formula_cells"])
                    self.assertEqual([location], formulas["formula_locators"])
                    self.assertIn(location, formulas["locators"])
                    cached = report["modes"]["cached_values"]
                    self.assertEqual(4 if omit_cache else 5, cached["cells"])
                    self.assertEqual(0, cached["formula_cells"])
                    self.assertEqual(location in cached["locators"], not omit_cache)
                    self.assertTrue(report["expected_tradeoff_observed"])
