"""Website-independent regression & generalization tests for DeepCloner Skill."""
from __future__ import annotations

import functools
import http.server
import json
import os
import socketserver
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import component_visual_diff  # noqa: E402
import evidence_completeness  # noqa: E402
import visual_repair_loop  # noqa: E402

FORBIDDEN_SAUCEDEMO_SELECTORS = (
    ".inventory_item",
    ".login-box",
    ".cart_contents_container",
    ".bm-menu-wrap",
    ".checkout_info_container",
    ".primary_header",
)


class SkillGeneralizationTests(unittest.TestCase):
    def test_core_scripts_contain_no_saucedemo_selectors(self):
        for py_file in (ROOT / "scripts").glob("*.py"):
            content = py_file.read_text(encoding="utf-8")
            for sel in FORBIDDEN_SAUCEDEMO_SELECTORS:
                self.assertNotIn(sel, content, f"Website-specific selector {sel} found in {py_file.name}")

    def test_skill_contract_has_17_stages_and_reference(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        for stage_num in range(1, 18):
            self.assertIn(f"**{stage_num}.", skill, f"Missing Stage {stage_num} in SKILL.md")
        self.assertTrue((ROOT / "references" / "full-fidelity-workflow.md").is_file())

    def test_evidence_completeness_validates_all_nodes_and_parent_links(self):
        base_node = {
            "nodeId": "n1",
            "parentId": None,
            "tag": "body",
            "style": {"box": {"x": 0, "y": 0, "width": 100, "height": 100}, "fontFamily": "sans-serif"},
        }
        bad_child = {
            "nodeId": "n2",
            "parentId": "missing-parent",
            "tag": "div",
            "style": {"box": {"x": 0, "y": 0, "width": 50, "height": 50}, "fontFamily": "sans-serif"},
        }
        rec = {
            "route": "/",
            "device": "desktop-chromium",
            "browserEngine": "chromium",
            "locale": "en-US",
            "theme": "light",
            "interactionState": "default",
            "viewport": {"width": 1280, "height": 800},
            "domTree": [base_node, bad_child],
            "domHierarchy": {"totalElements": 2, "capturedNodes": 2},
            "computedStyles": {"body": base_node["style"]},
            "stylesheets": [],
            "cssVariables": {},
            "boundingBoxes": {},
            "loadedFonts": [],
            "images": [],
            "svgs": [],
            "scrollPosition": {"x": 0, "y": 0},
            "runtimeMetadata": {"innerWidth": 1280},
        }
        missing = evidence_completeness.validate_record_completeness(rec)
        self.assertTrue(any("validParentId" in m for m in missing))

    def test_generic_repair_task_generation_on_unrelated_dom(self):
        orig_rec = {
            "computedStyles": {
                "header": {"backgroundColor": "rgb(10, 20, 30)", "fontFamily": "Inter", "fontSize": "16px", "box": {"x": 0, "y": 0, "width": 1280, "height": 64}},
            }
        }
        recon_rec = {
            "computedStyles": {
                "header": {"backgroundColor": "rgb(255, 255, 255)", "fontFamily": "Arial", "fontSize": "16px", "box": {"x": 0, "y": 0, "width": 1280, "height": 80}},
            }
        }
        screen_res = {
            "profile": "desktop-chromium",
            "state": "home",
            "status": "FAIL",
            "meanNormalizedDiff": 0.12,
            "pixelMismatchRatio": 0.25,
            "ssim": 0.80,
            "components": {
                "header": {"meanNormalizedDiff": 0.20, "pixelMismatchRatio": 0.40, "ssim": 0.70},
            },
        }
        tasks = visual_repair_loop.generate_repair_tasks(
            screen_result=screen_res,
            orig_record=orig_rec,
            recon_record=recon_rec,
        )
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["component"], "header")
        props = {d["property"] for d in tasks[0]["styleDeltas"]}
        self.assertIn("backgroundColor", props)
        self.assertIn("fontFamily", props)
        self.assertIn("box", props)

    def test_full_dom_matching_assets_and_cli(self):
        orig_rec = {
            "profile": "desktop-chromium",
            "state": "portal",
            "computedStyles": {"body": {"fontSize": "16px"}},
            "domTree": [
                {"nodeId": "n1", "parentId": None, "tag": "body", "id": "", "classes": [], "dataTest": "", "style": {"fontSize": "16px"}},
                {"nodeId": "n2", "parentId": "n1", "tag": "nav", "id": "main-nav", "classes": ["top-bar"], "dataTest": "", "style": {"padding": "12px", "backgroundColor": "rgb(15, 23, 42)"}},
                {"nodeId": "n3", "parentId": "n1", "tag": "aside", "id": "sidebar", "classes": ["panel"], "dataTest": "", "style": {"display": "block"}},
            ],
            "images": [{"src": "/hero.png", "naturalWidth": 800, "naturalHeight": 400}],
            "svgs": [{"viewBox": "0 0 24 24"}],
        }
        recon_rec = {
            "profile": "desktop-chromium",
            "state": "portal",
            "computedStyles": {"body": {"fontSize": "16px"}},
            "domTree": [
                {"nodeId": "r1", "parentId": None, "tag": "body", "id": "", "classes": [], "dataTest": "", "style": {"fontSize": "16px"}},
                {"nodeId": "r2", "parentId": "r1", "tag": "nav", "id": "main-nav", "classes": ["top-bar"], "dataTest": "", "style": {"padding": "20px", "backgroundColor": "rgb(15, 23, 42)"}},
                {"nodeId": "r3", "parentId": "r1", "tag": "div", "id": "extra-banner", "classes": ["promo"], "dataTest": "", "style": {"display": "block"}},
            ],
            "images": [{"src": "/hero.png", "naturalWidth": 400, "naturalHeight": 200}],
            "svgs": [],
        }
        diff_report = {
            "screens": [{
                "profile": "desktop-chromium",
                "state": "portal",
                "status": "FAIL",
                "meanNormalizedDiff": 0.14,
                "pixelMismatchRatio": 0.22,
                "ssim": 0.81,
                "components": {},
            }]
        }
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            orig_p = td_path / "orig.json"
            recon_p = td_path / "recon.json"
            diff_p = td_path / "diff.json"
            out_p = td_path / "repair-tasks.json"
            orig_p.write_text(json.dumps({"records": [orig_rec]}), encoding="utf-8")
            recon_p.write_text(json.dumps({"records": [recon_rec]}), encoding="utf-8")
            diff_p.write_text(json.dumps(diff_report), encoding="utf-8")

            rc = visual_repair_loop.main([
                "--orig-evidence", str(orig_p),
                "--recon-evidence", str(recon_p),
                "--diff-report", str(diff_p),
                "--out", str(out_p),
            ])
            self.assertEqual(rc, 0)
            plan = json.loads(out_p.read_text(encoding="utf-8"))
            self.assertEqual(plan["schema"], "deepcloner-repair-tasks/v1")
            comps = {t["component"] for t in plan["tasks"]}
            self.assertIn("missing_dom_node", comps)
            self.assertIn("extra_dom_node", comps)
            self.assertIn("nav#main-nav", comps)
            self.assertIn("assets", comps)
            nav_task = next(t for t in plan["tasks"] if t["component"] == "nav#main-nav")
            self.assertEqual(nav_task["nodeId"], "n2")
            self.assertEqual(nav_task["evidenceId"], "desktop-chromium:portal")

    def test_sticky_footer_wrapper_height_repair_detection(self):
        orig_rec = {
            "profile": "tablet-webkit",
            "state": "article",
            "computedStyles": {"footer": {"display": "block", "margin": "0px"}},
            "domTree": [
                {"nodeId": "n1", "parentId": None, "tag": "div", "id": "app-shell", "classes": [], "dataTest": "", "style": {"display": "block", "height": "720px", "margin": "0px"}},
                {"nodeId": "n2", "parentId": "n1", "tag": "footer", "id": "site-footer", "classes": [], "dataTest": "", "style": {"display": "block", "margin": "0px"}},
            ],
        }
        recon_rec = {
            "profile": "tablet-webkit",
            "state": "article",
            "computedStyles": {"footer": {"display": "block", "margin": "400px 0px 0px"}},
            "domTree": [
                {"nodeId": "r1", "parentId": None, "tag": "div", "id": "app-shell", "classes": ["flex-shell"], "dataTest": "", "style": {"display": "flex", "height": "1180px", "margin": "0px"}},
                {"nodeId": "r2", "parentId": "r1", "tag": "footer", "id": "site-footer", "classes": [], "dataTest": "", "style": {"display": "block", "margin": "400px 0px 0px"}},
            ],
        }
        diff_report = {
            "screens": [{
                "profile": "tablet-webkit",
                "state": "article",
                "status": "FAIL",
                "meanNormalizedDiff": 0.18,
                "pixelMismatchRatio": 0.21,
                "ssim": 0.82,
                "components": {"footer": {"meanNormalizedDiff": 0.85, "pixelMismatchRatio": 0.95, "ssim": 0.21}},
            }]
        }
        plan = visual_repair_loop.generate_repair_plan({"records": [orig_rec]}, {"records": [recon_rec]}, diff_report)
        shell_task = next(t for t in plan["tasks"] if t["component"] == "div#app-shell")
        props = {d["property"] for d in shell_task["styleDeltas"]}
        self.assertIn("display", props)
        self.assertIn("height", props)

    def test_runtime_i18n_locale_selection_persistence_and_fallback(self):
        try:
            from playwright.sync_api import sync_playwright
        except Exception as exc:
            if os.environ.get("REQUIRE_PLAYWRIGHT") == "1":
                self.fail(f"playwright must be installed when REQUIRE_PLAYWRIGHT=1: {exc}")
            self.skipTest("playwright not installed in current Python environment")

        app_dir = ROOT / "examples" / "02-independent-website" / "reconstructed-app"
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(app_dir))
        with socketserver.TCPServer(("127.0.0.1", 0), handler) as httpd:
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch(headless=True)
                    page = browser.new_page(viewport={"width": 1280, "height": 800})
                    # 1. Explicit ?lang=vi loads Vietnamese catalog and sets html[lang]
                    page.goto(f"http://127.0.0.1:{port}/?lang=vi", wait_until="networkidle")
                    self.assertEqual(page.evaluate("document.documentElement.lang"), "vi")
                    self.assertIn("NordicOps", page.title())

                    # 2. Reload without ?lang= preserves persisted locale from localStorage
                    page.goto(f"http://127.0.0.1:{port}/", wait_until="networkidle")
                    self.assertEqual(page.evaluate("document.documentElement.lang"), "vi")

                    # 3. Unknown locale ?lang=zz falls back cleanly to 'en'
                    page.goto(f"http://127.0.0.1:{port}/?lang=zz", wait_until="networkidle")
                    self.assertEqual(page.evaluate("document.documentElement.lang"), "en")
                    browser.close()
            finally:
                httpd.shutdown()

    def test_make_blueprint_direct_module_invocation(self):
        script_path = ROOT / "examples" / "01-saucedemo-regen" / "scripts" / "make_blueprint.py"
        src = script_path.read_text(encoding="utf-8")
        self.assertNotIn("subprocess.run", src)
        self.assertIn("import blueprint", src)
        self.assertIn("blueprint.main(", src)

    def test_capture_and_screenshot_stability(self):
        try:
            from playwright.sync_api import sync_playwright
        except Exception as exc:
            if os.environ.get("REQUIRE_PLAYWRIGHT") == "1":
                self.fail(f"playwright must be installed when REQUIRE_PLAYWRIGHT=1: {exc}")
            self.skipTest("playwright not installed in current Python environment")

        fixtures_dir = ROOT / "tests" / "fixtures"
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(fixtures_dir))
        with socketserver.TCPServer(("127.0.0.1", 0), handler) as httpd:
            port = httpd.server_address[1]
            t = threading.Thread(target=httpd.serve_forever, daemon=True)
            t.start()
            try:
                with tempfile.TemporaryDirectory() as tmpdir:
                    tmp = Path(tmpdir)
                    p1 = tmp / "orig.png"
                    p2 = tmp / "clone.png"
                    with sync_playwright() as p:
                        browser = p.chromium.launch(headless=True)
                        page = browser.new_page(viewport={"width": 1280, "height": 800})
                        page.goto(f"http://127.0.0.1:{port}/index.html", wait_until="networkidle")
                        page.screenshot(path=str(p1))
                        ev = page.evaluate(evidence_completeness.BROWSER_COLLECTOR_JS)
                        page.screenshot(path=str(p2))
                        browser.close()

                    rec = {
                        "route": ev["route"],
                        "device": "desktop-chromium",
                        "browserEngine": "chromium",
                        "locale": "en-US",
                        "theme": "light",
                        "interactionState": "default",
                        "viewport": {"width": 1280, "height": 800},
                        **ev,
                    }
                    comp = evidence_completeness.evaluate_completeness([rec])
                    self.assertEqual(comp["status"], "PASS")
                    self.assertIn("header", ev["boundingBoxes"])
                    self.assertIn("navigation", ev["boundingBoxes"])
                    self.assertIn("main", ev["boundingBoxes"])

                    diff_res = component_visual_diff.compare_screen_pair(
                        profile_id="desktop-chromium",
                        actual_engine="chromium",
                        state="default",
                        original_path=p1,
                        reconstructed_path=p2,
                        diff_path=tmp / "diff.png",
                        component_boxes=ev["boundingBoxes"],
                    )
                    self.assertEqual(diff_res["status"], "PASS")
                    self.assertEqual(diff_res["meanNormalizedDiff"], 0.0)
                    self.assertEqual(diff_res["ssim"], 1.0)
            finally:
                httpd.shutdown()


if __name__ == "__main__":
    unittest.main()
