import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import benchmark


class BenchmarkTests(unittest.TestCase):
    def test_good_candidate_ships(self):
        with tempfile.TemporaryDirectory() as directory:
            result = benchmark.run_stream("good", evidence_dir=Path(directory))
        self.assertEqual(result["verdict"], "SHIP")
        self.assertEqual(result["passed_required_checks"], result["required_checks"])

    def test_planted_regression_holds_and_reports_preservation_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            result = benchmark.run_stream("regression", evidence_dir=Path(directory))
        self.assertEqual(result["verdict"], "HOLD")
        failed = {check["id"] for check in result["checks"] if not check["passed"]}
        self.assertEqual(failed, {"v2.b_preserved_after_reload"})

    def test_invalid_contract_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            result = benchmark.run_stream("good", contract={"contract_version": 1}, evidence_dir=Path(directory))
        self.assertEqual(result["verdict"], "INVESTIGATE")
        self.assertEqual(result["error"]["type"], "contract_error")

    def test_contract_expected_value_tamper_fails_before_browser(self):
        contract = deepcopy(benchmark.load_contract())
        next(check for check in contract["checks"] if check["id"] == "v2.b_preserved_after_reload")["expected"] = False
        with patch("benchmark.sync_playwright", side_effect=AssertionError("browser must not launch")):
            result = benchmark.run_stream("good", contract=contract, evidence_dir=None)
        self.assertEqual(result["verdict"], "INVESTIGATE")
        self.assertEqual(result["error"]["type"], "contract_error")

    def test_contract_required_flag_tamper_fails_before_browser(self):
        contract = deepcopy(benchmark.load_contract())
        next(check for check in contract["checks"] if check["id"] == "v2.b_preserved_after_reload")["required"] = False
        with patch("benchmark.sync_playwright", side_effect=AssertionError("browser must not launch")):
            result = benchmark.run_stream("good", contract=contract, evidence_dir=None)
        self.assertEqual(result["verdict"], "INVESTIGATE")
        self.assertEqual(result["error"]["type"], "contract_error")

    def test_browser_launch_error_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            result = benchmark.run_stream(
                "good",
                browser_executable=str(Path(directory) / "not-a-browser.exe"),
                evidence_dir=Path(directory),
            )
        self.assertEqual(result["verdict"], "INVESTIGATE")
        self.assertEqual(result["error"]["type"], "browser_or_contract_error")


if __name__ == "__main__":
    unittest.main()
