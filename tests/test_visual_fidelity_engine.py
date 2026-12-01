"""Negative and positive regression tests for DeepCloner Full Fidelity engines."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import asset_pipeline  # noqa: E402
import component_visual_diff  # noqa: E402
import evidence_completeness  # noqa: E402
import strict_fidelity  # noqa: E402
import visual_repair_loop  # noqa: E402


class VisualFidelityEngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()

    def test_missing_screenshot_fails(self):
        orig = self.root / "orig.png"
        recon = self.root / "missing.png"
        Image.new("RGB", (64, 64), (255, 255, 255)).save(orig)
        res = component_visual_diff.compare_screen_pair(
            profile_id="desktop-chromium",
            actual_engine="chromium",
            state="login",
            original_path=orig,
            reconstructed_path=recon,
            diff_path=self.root / "diff.png",
        )
        self.assertEqual(res["status"], "FAIL")
        self.assertEqual(res["reason"], "missing_reconstructed_screenshot")

    def test_mismatched_dimensions_fail_without_silent_resize(self):
        orig = self.root / "orig.png"
        recon = self.root / "recon.png"
        Image.new("RGB", (100, 100), (255, 255, 255)).save(orig)
        Image.new("RGB", (80, 80), (255, 255, 255)).save(recon)
        res = component_visual_diff.compare_screen_pair(
            profile_id="desktop-chromium",
            actual_engine="chromium",
            state="inventory",
            original_path=orig,
            reconstructed_path=recon,
            diff_path=self.root / "diff.png",
        )
        self.assertEqual(res["status"], "FAIL")
        self.assertEqual(res["reason"], "dimension_mismatch")

    def test_wrong_browser_engine_for_iphone_fails(self):
        orig = self.root / "orig.png"
        recon = self.root / "recon.png"
        Image.new("RGB", (64, 64), (255, 255, 255)).save(orig)
        Image.new("RGB", (64, 64), (255, 255, 255)).save(recon)
        res = component_visual_diff.compare_screen_pair(
            profile_id="iphone",
            actual_engine="chromium",
            state="login",
            original_path=orig,
            reconstructed_path=recon,
            diff_path=self.root / "diff.png",
        )
        self.assertEqual(res["status"], "FAIL")
        self.assertEqual(res["reason"], "wrong_browser_engine")

    def test_excessive_visual_diff_and_incorrect_layout_fail(self):
        orig = self.root / "orig.png"
        recon = self.root / "recon.png"
        Image.new("RGB", (100, 100), (255, 255, 255)).save(orig)
        Image.new("RGB", (100, 100), (20, 20, 20)).save(recon)
        res = component_visual_diff.compare_screen_pair(
            profile_id="iphone",
            actual_engine="webkit",
            state="cart",
            original_path=orig,
            reconstructed_path=recon,
            diff_path=self.root / "diff.png",
            component_boxes={"header": {"x": 0, "y": 0, "width": 100, "height": 20}},
        )
        self.assertEqual(res["status"], "FAIL")
        self.assertEqual(res["reason"], "visual_threshold_exceeded")
        self.assertIn("header", res["components"])

        gate = component_visual_diff.evaluate_benchmark_gate(
            required_pairs=[("iphone", "cart"), ("desktop-chromium", "login")],
            screen_results=[res],
            e2e_results={"iphone": "PASS"},
            a11y_status="PASS",
            i18n_status="PASS",
            security_status="PASS",
            completeness_status="PASS",
            asset_status="PASS",
        )
        self.assertEqual(gate["overallStatus"], "FAIL")
        self.assertIn("desktop-chromium:login", gate["missingPairs"])
        self.assertIn("iphone:cart", gate["failedScreens"])

    def test_strict_fidelity_rejects_unobserved_locale_switcher(self):
        bad_html = '<header><select id="locale-switcher"></select></header>'
        res = strict_fidelity.validate_strict_fidelity_html(bad_html, mode="strict")
        self.assertEqual(res["status"], "FAIL")
        ext = strict_fidelity.validate_strict_fidelity_html(bad_html, mode="extended")
        self.assertEqual(ext["status"], "PASS")

    def test_evidence_completeness_and_asset_rights_blocks(self):
        comp = evidence_completeness.evaluate_completeness([{"route": "/", "device": "desktop-chromium"}])
        self.assertEqual(comp["status"], "BLOCKED")

        manifest = asset_pipeline.build_asset_manifest(
            [{"sourceUrl": "https://example.invalid/photo.jpg", "licenseStatus": "UNKNOWN"}],
            strict_fidelity=True,
        )
        self.assertEqual(manifest["status"], "ASSET_RIGHTS_BLOCKED")
        self.assertEqual(manifest["blockedCount"], 1)

    def test_repair_loop_records_diagnostics(self):
        fail_screen = {
            "profile": "desktop-chromium",
            "state": "menu-open",
            "status": "FAIL",
            "meanNormalizedDiff": 0.23,
            "ssim": 0.65,
            "components": {"menuDrawer": {"meanNormalizedDiff": 0.45, "ssim": 0.50}},
        }
        diags = visual_repair_loop.diagnose_screen_differences(fail_screen)
        self.assertEqual(diags[0]["component"], "menuDrawer")
        hist = visual_repair_loop.record_repair_iteration(
            [],
            iteration=1,
            screens_before=[fail_screen],
            screens_after=[{**fail_screen, "status": "PASS", "meanNormalizedDiff": 0.02}],
            repairs_applied=["Aligned menu drawer width and background"],
        )
        self.assertEqual(hist[0]["beforePassed"], 0)
        self.assertEqual(hist[0]["afterPassed"], 1)


if __name__ == "__main__":
    unittest.main()
