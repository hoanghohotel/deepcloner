import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmark"))

import independent_benchmark  # noqa: E402


class IndependentBenchmarkTests(unittest.TestCase):
    def test_independent_benchmark_release_mode_fails_closed_on_failure(self) -> None:
        fail_report = {"overallStatus": "FAIL", "mode": "release"}
        with mock.patch.object(independent_benchmark, "run_independent_benchmark", return_value=fail_report):
            self.assertEqual(independent_benchmark.main(["--mode", "release"]), 1)
            self.assertEqual(independent_benchmark.main(["--mode", "diagnostic"]), 0)

    def test_multi_archetype_source_isolated_benchmark_passes_with_negative_control(self) -> None:
        try:
            from playwright.sync_api import sync_playwright  # noqa: F401
        except Exception:
            if os.environ.get("REQUIRE_PLAYWRIGHT") == "1":
                self.fail("REQUIRE_PLAYWRIGHT=1 is set, but Playwright is not installed")
            self.skipTest("Playwright not installed")

        with tempfile.TemporaryDirectory() as td:
            rep = independent_benchmark.run_independent_benchmark(out_dir=Path(td), mode="release")
            self.assertEqual(rep["benchmarkKind"], "independent_evidence_only_reconstruction")
            self.assertTrue(rep["sourceIsolated"])
            self.assertEqual(rep["appsEvaluated"], 4)
            self.assertTrue(rep["negativeControl"]["negativeControlRejected"])
            self.assertEqual(rep["overallStatus"], "PASS", json.dumps(rep, indent=2))
            self.assertEqual(rep["generalBusinessLogicStatus"], "UNSUPPORTED")
            for app in rep["apps"]:
                self.assertEqual(app["status"], "PASS", f"{app['appId']} failed: {app}")
                self.assertEqual(app["routeCoverage"]["ratio"], 1.0)
                if app["appId"] in ("portal", "spa_tabs"):
                    self.assertEqual(app["uiStateReplay"]["status"], "PASS")
                    self.assertEqual(app["functionalEquivalence"]["status"], "REPLAY_ONLY")
                    self.assertEqual(app["businessLogicReconstruction"]["status"], "UNSUPPORTED")
                else:
                    self.assertEqual(app["uiStateReplay"]["status"], "NOT_APPLICABLE")
                    self.assertEqual(app["functionalEquivalence"]["status"], "PASS")
                    self.assertEqual(app["businessLogicReconstruction"]["status"], "NOT_APPLICABLE_STATIC_SITE")
                for chk in app["functionalEquivalence"]["interactionChecks"]:
                    self.assertEqual(chk["clicksVerified"], 2)
                    self.assertEqual(chk["perClickEquivalent"], [True, True])
                self.assertEqual(app["accessibilityStatus"], "PASS")
            auth_app = next(a for a in rep["apps"] if a["appId"] == "auth_guarded")
            self.assertIn("/dashboard.html", auth_app["routeCoverage"]["blockedAuthRoutes"])
            dyn = rep["dynamicLogicAudit"]
            self.assertEqual(dyn["fixtureId"], "unseen_invoice_calc")
            self.assertTrue(dyn["hasParameterizedInputs"])
            self.assertTrue(dyn["repeatedToggleReplay"]["passed"])
            self.assertEqual(dyn["dynamicBusinessLogicEquivalence"], "UNSUPPORTED")
            self.assertTrue(dyn["honestUnsupportedReported"])
            self.assertFalse(dyn["unseenInputCalculationEquivalent"])
            self.assertFalse(dyn["validationErrorStateEquivalent"])


if __name__ == "__main__":
    unittest.main()
