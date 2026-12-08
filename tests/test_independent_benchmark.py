import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmark"))

import independent_benchmark  # noqa: E402


class IndependentBenchmarkTests(unittest.TestCase):
    def test_independent_benchmark_runs_source_isolated_and_reports_honest_gaps(self) -> None:
        try:
            from playwright.sync_api import sync_playwright  # noqa: F401
        except Exception:
            self.skipTest("Playwright not installed")

        with tempfile.TemporaryDirectory() as td:
            rep = independent_benchmark.run_independent_benchmark(out_dir=Path(td))
            self.assertEqual(rep["benchmarkKind"], "independent_evidence_only_reconstruction")
            self.assertTrue(rep["sourceIsolated"])
            self.assertEqual(rep["routeCoverage"]["ratio"], 1.0)
            self.assertEqual(len(rep["visualAccuracy"]), len(rep["routeCoverage"]["discovered"]))
            for vr in rep["visualAccuracy"]:
                self.assertIn("ssim", vr)
                self.assertTrue(Path(vr["diffPath"]).is_file())
            # Honest reporting: static DOM/CSS reconstructor passes navigation cleanly,
            # while dynamic client JS behaviors remain flagged honestly in missingFunctionality!
            self.assertTrue(rep["functionalEquivalence"]["navigationChecks"][0]["passed"])
            self.assertEqual(rep["functionalEquivalence"]["status"], "FAIL")
            self.assertGreaterEqual(len(rep["functionalEquivalence"]["missingFunctionality"]), 2)


if __name__ == "__main__":
    unittest.main()
