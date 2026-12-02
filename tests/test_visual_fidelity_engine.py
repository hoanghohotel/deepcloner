"""Negative and positive regression tests for DeepCloner Full Fidelity engines."""
from __future__ import annotations

import json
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

    def test_dpr_scaling_and_excessive_visual_diff_fail(self):
        orig = self.root / "orig.png"
        recon = self.root / "recon.png"
        Image.new("RGB", (300, 300), (255, 255, 255)).save(orig)
        Image.new("RGB", (300, 300), (20, 20, 20)).save(recon)
        res = component_visual_diff.compare_screen_pair(
            profile_id="iphone",
            actual_engine="webkit",
            state="cart",
            original_path=orig,
            reconstructed_path=recon,
            diff_path=self.root / "diff.png",
            dpr=3.0,
            component_boxes={"header": {"x": 0, "y": 0, "width": 100, "height": 20}},
        )
        self.assertEqual(res["status"], "FAIL")
        self.assertEqual(res["reason"], "visual_threshold_exceeded")
        self.assertEqual(res["components"]["header"]["screenshotBox"], {"x": 0, "y": 0, "width": 300, "height": 60})

        vf_gate = component_visual_diff.evaluate_visual_functional_gate(
            required_pairs=[("iphone", "cart"), ("desktop-chromium", "login")],
            screen_results=[res],
            e2e_results={"iphone": "PASS"},
            i18n_status="PASS",
        )
        self.assertEqual(vf_gate["overallStatus"], "FAIL")
        self.assertIn("desktop-chromium:login", vf_gate["missingPairs"])
        self.assertIn("iphone:cart", vf_gate["failedScreens"])

    def test_final_gate_passes_when_all_genuine_checks_pass_and_fails_on_missing_or_fail(self):
        vf = self.root / "vf.json"
        comp = self.root / "comp.json"
        asset = self.root / "asset.json"
        axe = self.root / "axe.json"
        lhci = self.root / "lhci.json"
        sec = self.root / "sec.json"

        vf.write_text(json.dumps({"overallStatus": "PASS"}), encoding="utf-8")
        comp.write_text(json.dumps({"status": "PASS"}), encoding="utf-8")
        asset.write_text(json.dumps({"status": "PASS"}), encoding="utf-8")
        axe.write_text(json.dumps({"login": 0, "inventory": 0}), encoding="utf-8")
        lhci.write_text(json.dumps([{"url": "http://127.0.0.1:4176/", "summary": {"performance": 0.98, "accessibility": 0.96, "best-practices": 0.95}}]), encoding="utf-8")
        sec.write_text(json.dumps({"overallStatus": "PASS"}), encoding="utf-8")

        passed = component_visual_diff.aggregate_final_gate(
            visual_functional_gate_path=vf,
            completeness_path=comp,
            asset_manifest_path=asset,
            axe_report_path=axe,
            lighthouse_manifest_path=lhci,
            security_gate_path=sec,
        )
        self.assertEqual(passed["overallStatus"], "PASS")
        self.assertEqual(passed["blockingChecks"], [])

        # Missing security file -> BLOCKED
        blocked = component_visual_diff.aggregate_final_gate(
            visual_functional_gate_path=vf,
            completeness_path=comp,
            asset_manifest_path=asset,
            axe_report_path=axe,
            lighthouse_manifest_path=lhci,
            security_gate_path=self.root / "missing-sec.json",
        )
        self.assertEqual(blocked["overallStatus"], "BLOCKED")
        self.assertIn("security", blocked["blockingChecks"])

        # Accessibility violation -> FAIL
        axe.write_text(json.dumps({"login": 1}), encoding="utf-8")
        failed = component_visual_diff.aggregate_final_gate(
            visual_functional_gate_path=vf,
            completeness_path=comp,
            asset_manifest_path=asset,
            axe_report_path=axe,
            lighthouse_manifest_path=lhci,
            security_gate_path=sec,
        )
        self.assertEqual(failed["overallStatus"], "FAIL")
        self.assertIn("accessibility", failed["blockingChecks"])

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

    def test_aggregate_final_gate_rejects_empty_axe_incomplete_lhci_and_bad_provenance(self):
        vf = self.root / "vf.json"
        comp = self.root / "comp.json"
        asset = self.root / "asset.json"
        axe = self.root / "axe.json"
        lhci = self.root / "lhci.json"
        sec = self.root / "sec.json"

        vf.write_text(json.dumps({"overallStatus": "PASS", "totalScreens": 4, "commit": "abc123"}), encoding="utf-8")
        comp.write_text(json.dumps({"status": "PASS", "records": [{"device": "desktop-chromium"}]}), encoding="utf-8")
        asset.write_text(json.dumps({"status": "PASS"}), encoding="utf-8")
        sec.write_text(json.dumps({"overallStatus": "PASS"}), encoding="utf-8")

        # 1. Empty axe-core report must FAIL
        axe.write_text(json.dumps({}), encoding="utf-8")
        lhci.write_text(json.dumps([{"url": "http://127.0.0.1/", "summary": {"performance": 0.97, "accessibility": 0.95, "best-practices": 0.95}}]), encoding="utf-8")
        r_empty_axe = component_visual_diff.aggregate_final_gate(
            visual_functional_gate_path=vf, completeness_path=comp, asset_manifest_path=asset,
            axe_report_path=axe, lighthouse_manifest_path=lhci, security_gate_path=sec,
        )
        self.assertEqual(r_empty_axe["checks"]["accessibility"], "FAIL")
        self.assertEqual(r_empty_axe["overallStatus"], "FAIL")

        # 2. Lighthouse manifest without summary scores must FAIL
        axe.write_text(json.dumps({"home": {"violations": 0}}), encoding="utf-8")
        lhci.write_text(json.dumps([{"url": "http://127.0.0.1/"}]), encoding="utf-8")
        r_no_scores = component_visual_diff.aggregate_final_gate(
            visual_functional_gate_path=vf, completeness_path=comp, asset_manifest_path=asset,
            axe_report_path=axe, lighthouse_manifest_path=lhci, security_gate_path=sec,
        )
        self.assertEqual(r_no_scores["checks"]["performance"], "FAIL")

        # 3. Lighthouse score below 0.9 (accessibility or performance) must FAIL
        lhci.write_text(json.dumps([{"url": "http://127.0.0.1/", "summary": {"performance": 0.82, "accessibility": 0.95, "best-practices": 0.95}}]), encoding="utf-8")
        r_low_lhci = component_visual_diff.aggregate_final_gate(
            visual_functional_gate_path=vf, completeness_path=comp, asset_manifest_path=asset,
            axe_report_path=axe, lighthouse_manifest_path=lhci, security_gate_path=sec,
        )
        self.assertEqual(r_low_lhci["checks"]["performance"], "FAIL")

        # 4. Missing required accessibility coverage key must FAIL
        lhci.write_text(json.dumps([{"url": "http://127.0.0.1/", "summary": {"performance": 0.98, "accessibility": 0.95, "best-practices": 0.95}}]), encoding="utf-8")
        r_missing_a11y = component_visual_diff.aggregate_final_gate(
            visual_functional_gate_path=vf, completeness_path=comp, asset_manifest_path=asset,
            axe_report_path=axe, lighthouse_manifest_path=lhci, security_gate_path=sec,
            required_a11y_keys=["home", "mobile"],
        )
        self.assertEqual(r_missing_a11y["checks"]["accessibility"], "FAIL")

        # 5. Commit provenance mismatch or missing provenance when required must FAIL
        r_bad_commit = component_visual_diff.aggregate_final_gate(
            visual_functional_gate_path=vf, completeness_path=comp, asset_manifest_path=asset,
            axe_report_path=axe, lighthouse_manifest_path=lhci, security_gate_path=sec,
            expected_commit="deadbeef",
        )
        self.assertEqual(r_bad_commit["checks"]["visualAndFunctional"], "FAIL")
        r_missing_prov = component_visual_diff.aggregate_final_gate(
            visual_functional_gate_path=vf, completeness_path=comp, asset_manifest_path=asset,
            axe_report_path=axe, lighthouse_manifest_path=lhci, security_gate_path=sec,
            expected_commit="abc123",
            require_provenance=True,
        )
        self.assertEqual(r_missing_prov["checks"]["security"], "FAIL")

        # 6. Wrong browserEngine for iphone (chromium instead of webkit) must FAIL
        comp.write_text(json.dumps({
            "status": "PASS",
            "records": [
                {"device": "desktop-chromium", "browserEngine": "chromium"},
                {"device": "iphone", "browserEngine": "chromium"},
            ],
        }), encoding="utf-8")
        r_wrong_eng = component_visual_diff.aggregate_final_gate(
            visual_functional_gate_path=vf, completeness_path=comp, asset_manifest_path=asset,
            axe_report_path=axe, lighthouse_manifest_path=lhci, security_gate_path=sec,
            required_devices=["desktop-chromium", "iphone"],
        )
        self.assertEqual(r_wrong_eng["checks"]["evidenceCompleteness"], "FAIL")

        # 7. Missing or mismatched provenance on Lighthouse report must FAIL when provenance required
        comp.write_text(json.dumps({"status": "PASS", "commit": "abc123", "records": [{"device": "desktop-chromium", "browserEngine": "chromium"}]}), encoding="utf-8")
        asset.write_text(json.dumps({"status": "PASS", "commit": "abc123"}), encoding="utf-8")
        axe.write_text(json.dumps({"commit": "abc123", "home": {"violations": 0}}), encoding="utf-8")
        sec.write_text(json.dumps({"overallStatus": "PASS", "commit": "abc123"}), encoding="utf-8")

        lhci.write_text(json.dumps([{"url": "http://127.0.0.1/", "summary": {"performance": 0.98, "accessibility": 0.95, "best-practices": 0.95}}]), encoding="utf-8")
        r_lhci_missing_prov = component_visual_diff.aggregate_final_gate(
            visual_functional_gate_path=vf, completeness_path=comp, asset_manifest_path=asset,
            axe_report_path=axe, lighthouse_manifest_path=lhci, security_gate_path=sec,
            expected_commit="abc123",
            require_provenance=True,
        )
        self.assertEqual(r_lhci_missing_prov["checks"]["performance"], "FAIL")
        self.assertIn("performance:missing_commit", r_lhci_missing_prov["provenanceErrors"])

        lhci.write_text(json.dumps([{"commit": "deadbeef", "url": "http://127.0.0.1/", "summary": {"performance": 0.98, "accessibility": 0.95, "best-practices": 0.95}}]), encoding="utf-8")
        r_lhci_bad_prov = component_visual_diff.aggregate_final_gate(
            visual_functional_gate_path=vf, completeness_path=comp, asset_manifest_path=asset,
            axe_report_path=axe, lighthouse_manifest_path=lhci, security_gate_path=sec,
            expected_commit="abc123",
            require_provenance=True,
        )
        self.assertEqual(r_lhci_bad_prov["checks"]["performance"], "FAIL")
        self.assertTrue(any(e.startswith("performance:commit_mismatch") for e in r_lhci_bad_prov["provenanceErrors"]))


if __name__ == "__main__":
    unittest.main()
