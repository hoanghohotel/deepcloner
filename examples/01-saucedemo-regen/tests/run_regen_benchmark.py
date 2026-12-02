"""Reproducible 25-screen SauceDemo Regen Benchmark (Chromium + Android + iPad WebKit + iPhone WebKit)."""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import socketserver
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

BENCH_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BENCH_DIR.parent.parent
SKILL_ROOT = Path(os.environ.get("DEEPCLONER_SKILL_DIR", str(REPO_ROOT)))
SCRIPTS_DIR = SKILL_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import check_i18n  # noqa: E402
import component_visual_diff  # noqa: E402
import device_profiles  # noqa: E402
import evidence_completeness  # noqa: E402
import strict_fidelity  # noqa: E402
import visual_repair_loop  # noqa: E402

MANDATORY_25_PAIRS: list[tuple[str, str]] = [
    ("desktop-chromium", "login"),
    ("desktop-chromium", "inventory"),
    ("desktop-chromium", "inventory-sorted-lohi"),
    ("desktop-chromium", "product-detail"),
    ("desktop-chromium", "cart"),
    ("desktop-chromium", "menu-open"),
    ("desktop-chromium", "checkout-step-one"),
    ("desktop-chromium", "checkout-step-two"),
    ("desktop-chromium", "checkout-complete"),
    ("desktop-chromium", "logged-out"),
    ("android-phone", "login"),
    ("android-phone", "inventory"),
    ("android-phone", "inventory-sorted-lohi"),
    ("android-phone", "product-detail"),
    ("android-phone", "cart"),
    ("ipad-portrait", "login"),
    ("ipad-portrait", "inventory"),
    ("ipad-portrait", "inventory-sorted-lohi"),
    ("ipad-portrait", "product-detail"),
    ("ipad-portrait", "cart"),
    ("iphone", "login"),
    ("iphone", "inventory"),
    ("iphone", "inventory-sorted-lohi"),
    ("iphone", "product-detail"),
    ("iphone", "cart"),
]


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass


class _ReusableTCPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def _start_static_server(directory: Path, port: int) -> tuple[_ReusableTCPServer, threading.Thread]:
    handler = functools.partial(_QuietHandler, directory=str(directory))
    srv = _ReusableTCPServer(("127.0.0.1", port), handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, t


def _wait_server(url: str, timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urlopen(url, timeout=1.0) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.2)
    raise RuntimeError(f"Server did not start at {url}")


def _capture_profile(
    playwright: Any,
    base_url: str,
    prof_id: str,
    states_needed: list[str],
    shot_dir: Path,
    *,
    is_reconstructed: bool,
) -> tuple[dict[str, dict], list[dict], dict[str, bool]]:
    prof = device_profiles.get_profile(prof_id)
    engine_name = prof["browserEngine"]
    browser = getattr(playwright, engine_name).launch(headless=True)
    ctx_kwargs: dict[str, Any] = {
        "viewport": prof["viewport"],
        "device_scale_factor": prof["devicePixelRatio"],
        "has_touch": prof["hasTouch"],
        "user_agent": prof["userAgent"],
        "locale": prof["locale"],
        "reduced_motion": "reduce",
    }
    if engine_name == "chromium" and prof["deviceClass"] in ("mobile", "tablet"):
        ctx_kwargs["is_mobile"] = True

    ctx = browser.new_context(**ctx_kwargs)
    page = ctx.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda err: errors.append(str(err)))

    boxes_by_state: dict[str, dict] = {}
    records: list[dict] = []
    e2e_checks: dict[str, bool] = {}

    def snap(state: str) -> None:
        if state not in states_needed:
            return
        page.evaluate("() => document.fonts.ready")
        page.wait_for_timeout(120)
        if is_reconstructed:
            sf = strict_fidelity.validate_strict_fidelity_html(page.content(), mode="strict")
            assert sf["status"] == "PASS", f"{prof_id}:{state} strict fidelity failed: {sf['violations']}"
        out_png = shot_dir / f"{prof_id}-{state}.png"
        out_png.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(out_png), full_page=False)
        ev = page.evaluate(evidence_completeness.BROWSER_COLLECTOR_JS)
        boxes_by_state[state] = ev.get("boundingBoxes", {})
        records.append({
            "profile": prof_id,
            "state": state,
            "route": ev["route"],
            "device": prof_id,
            "browserEngine": engine_name,
            "locale": prof["locale"],
            "theme": prof.get("theme", "light"),
            "interactionState": state,
            "viewport": prof["viewport"],
            **ev,
        })

    # 1. Login
    page.goto(base_url, wait_until="networkidle")
    snap("login")
    if is_reconstructed and prof_id == "desktop-chromium":
        page.fill('[data-test="username"]', "locked_out_user")
        page.fill('[data-test="password"]', "secret_sauce")
        page.click('[data-test="login-button"]')
        e2e_checks["locked_out_error"] = page.locator('[data-test="error"]').is_visible()
        page.goto(base_url, wait_until="networkidle")

    page.fill('[data-test="username"]', "standard_user")
    page.fill('[data-test="password"]', "secret_sauce")
    page.click('[data-test="login-button"]')
    page.wait_for_url("**/inventory.html")
    page.wait_for_selector(".inventory_item")
    e2e_checks[f"{prof_id}:inventory_count_6"] = page.locator(".inventory_item").count() == 6
    e2e_checks[f"{prof_id}:no_horizontal_overflow"] = not page.evaluate(
        "document.documentElement.scrollWidth > window.innerWidth"
    )
    snap("inventory")

    # 2. Sort low-to-high
    page.select_option('[data-test="product-sort-container"]', "lohi")
    e2e_checks[f"{prof_id}:sort_lohi"] = "$7.99" in page.locator(".inventory_item_price").first.inner_text()
    snap("inventory-sorted-lohi")

    # 3. Product detail
    page.locator(".inventory_item_name").first.click()
    page.wait_for_url("**/inventory-item.html*")
    snap("product-detail")

    # 4. Add to cart + Cart page
    page.click('[data-test="add-to-cart"]')
    e2e_checks[f"{prof_id}:cart_badge_1"] = page.locator('[data-test="shopping-cart-badge"]').inner_text().strip() == "1"
    page.click('[data-test="shopping-cart-link"]')
    page.wait_for_url("**/cart.html")
    page.wait_for_selector(".cart_item")
    snap("cart")

    if prof_id == "desktop-chromium":
        # 5. Menu open
        page.click("#react-burger-menu-btn")
        page.wait_for_timeout(200)
        snap("menu-open")
        page.click("#react-burger-cross-btn")
        page.wait_for_timeout(150)

        # 6. Checkout Step 1 -> Step 2 -> Complete
        page.click('[data-test="checkout"]')
        page.wait_for_url("**/checkout-step-one.html")
        snap("checkout-step-one")
        page.fill('[data-test="firstName"]', "QA")
        page.fill('[data-test="lastName"]', "Tester")
        page.fill('[data-test="postalCode"]', "94107")
        page.click('[data-test="continue"]')
        page.wait_for_url("**/checkout-step-two.html")
        snap("checkout-step-two")
        page.click('[data-test="finish"]')
        page.wait_for_url("**/checkout-complete.html")
        snap("checkout-complete")

        # 7. Logout
        page.click("#react-burger-menu-btn")
        page.wait_for_selector("#logout_sidebar_link", state="visible")
        page.click("#logout_sidebar_link")
        page.wait_for_url(f"{base_url}/")
        page.wait_for_selector('[data-test="login-button"]', state="visible")
        snap("logged-out")

        if is_reconstructed:
            page.goto(f"{base_url}/?lang=vi", wait_until="networkidle")
            e2e_checks["i18n_lang_vi"] = page.evaluate("document.documentElement.lang") == "vi"

    e2e_checks[f"{prof_id}:zero_page_errors"] = len(errors) == 0
    ctx.close()
    browser.close()
    return boxes_by_state, records, e2e_checks


def run_benchmark(
    *,
    ref_dir: Path | None = None,
    orig_url: str = "http://127.0.0.1:4182",
    axe_report: Path | None = None,
    lhci_report: Path | None = None,
    security_report: Path | None = None,
) -> dict[str, Any]:
    orig_srv = None
    recon_srv = None
    recon_port = 4183
    recon_url = f"http://127.0.0.1:{recon_port}"

    if ref_dir is not None:
        build_dir = ref_dir / "build" if (ref_dir / "build").is_dir() else ref_dir
        orig_srv, _ = _start_static_server(build_dir, 4182)
        orig_url = "http://127.0.0.1:4182"
    _wait_server(orig_url)

    recon_srv = subprocess.Popen(
        [sys.executable, str(BENCH_DIR / "reconstructed-app" / "server.py"), "--port", str(recon_port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_server(recon_url)
        orig_shots = BENCH_DIR / "screenshots" / "original"
        recon_shots = BENCH_DIR / "screenshots" / "reconstructed"
        diff_shots = BENCH_DIR / "diffs"

        orig_records: list[dict] = []
        recon_records: list[dict] = []
        orig_boxes: dict[str, dict[str, dict]] = {}
        recon_boxes: dict[str, dict[str, dict]] = {}
        all_e2e: dict[str, bool] = {}

        profiles_order = ["desktop-chromium", "android-phone", "ipad-portrait", "iphone"]
        with sync_playwright() as pw:
            for prof_id in profiles_order:
                states = [s for p, s in MANDATORY_25_PAIRS if p == prof_id]
                ob, orec, _ = _capture_profile(pw, orig_url, prof_id, states, orig_shots, is_reconstructed=False)
                rb, rrec, e2e = _capture_profile(pw, recon_url, prof_id, states, recon_shots, is_reconstructed=True)
                orig_boxes[prof_id] = ob
                recon_boxes[prof_id] = rb
                orig_records.extend(orec)
                recon_records.extend(rrec)
                all_e2e.update(e2e)

        orig_ev_path = BENCH_DIR / "evidence" / "original-evidence.json"
        recon_ev_path = BENCH_DIR / "evidence" / "reconstructed-evidence.json"
        orig_ev_path.parent.mkdir(parents=True, exist_ok=True)
        orig_ev_path.write_text(json.dumps({"records": orig_records}, indent=2), encoding="utf-8")
        recon_ev_path.write_text(json.dumps({"records": recon_records}, indent=2), encoding="utf-8")

        completeness = evidence_completeness.evaluate_completeness(orig_records)
        evidence_completeness.write_completeness_report(
            completeness,
            BENCH_DIR / "evidence" / "EVIDENCE_COMPLETENESS_REPORT.md",
            BENCH_DIR / "evidence" / "evidence-completeness.json",
        )

        screens: list[dict[str, Any]] = []
        for prof_id, state in MANDATORY_25_PAIRS:
            prof = device_profiles.get_profile(prof_id)
            res = component_visual_diff.compare_screen_pair(
                profile_id=prof_id,
                actual_engine=prof["browserEngine"],
                state=state,
                original_path=orig_shots / f"{prof_id}-{state}.png",
                reconstructed_path=recon_shots / f"{prof_id}-{state}.png",
                diff_path=diff_shots / f"{prof_id}-{state}.png",
                component_boxes=orig_boxes[prof_id].get(state, {}),
                dpr=prof["devicePixelRatio"],
            )
            screens.append(res)

        diff_report = {
            "schema": "deepcloner-component-diff/v1",
            "totalScreens": len(screens),
            "passedScreens": sum(1 for s in screens if s.get("status") == "PASS"),
            "failedScreens": sum(1 for s in screens if s.get("status") != "PASS"),
            "screens": screens,
        }
        diff_report_path = BENCH_DIR / "COMPONENT_DIFF_REPORT.json"
        diff_report_path.write_text(json.dumps(diff_report, indent=2), encoding="utf-8")

        repair_plan = visual_repair_loop.generate_repair_plan(
            {"records": orig_records},
            {"records": recon_records},
            diff_report,
        )
        (BENCH_DIR / "REPAIR_TASKS.json").write_text(json.dumps(repair_plan, indent=2), encoding="utf-8")

        i18n_proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "check_i18n.py"), "--dir", str(BENCH_DIR / "reconstructed-app" / "src" / "locales"), "--source-locale", "en"],
            capture_output=True,
            check=False,
        )
        i18n_ok = i18n_proc.returncode == 0
        vf_gate_path = BENCH_DIR / "visual-functional-gate.json"
        vf_gate = component_visual_diff.evaluate_visual_functional_gate(
            required_pairs=MANDATORY_25_PAIRS,
            screen_results=screens,
            e2e_results={k: ("PASS" if v else "FAIL") for k, v in all_e2e.items()},
            i18n_status="PASS" if i18n_ok else "FAIL",
        )
        commit_sha = os.environ.get("GITHUB_SHA")
        comp_path = BENCH_DIR / "evidence" / "evidence-completeness.json"
        asset_path = BENCH_DIR / "ASSET_MANIFEST.json"
        if commit_sha:
            vf_gate["commit"] = commit_sha
            comp_data = json.loads(comp_path.read_text(encoding="utf-8"))
            comp_data["commit"] = commit_sha
            comp_path.write_text(json.dumps(comp_data, indent=2), encoding="utf-8")
            asset_data = json.loads(asset_path.read_text(encoding="utf-8"))
            asset_data["commit"] = commit_sha
            asset_path = BENCH_DIR / "evidence" / "asset-manifest-provenance.json"
            asset_path.write_text(json.dumps(asset_data, indent=2), encoding="utf-8")
        vf_gate_path.write_text(json.dumps(vf_gate, indent=2), encoding="utf-8")

        final_gate = component_visual_diff.aggregate_final_gate(
            visual_functional_gate_path=vf_gate_path,
            completeness_path=comp_path,
            asset_manifest_path=asset_path,
            axe_report_path=axe_report,
            lighthouse_manifest_path=lhci_report,
            security_gate_path=security_report,
            required_a11y_keys=["login:desktop", "login:mobile"] if axe_report else None,
            required_lhci_urls=["127.0.0.1"] if lhci_report else None,
            required_devices=["desktop-chromium", "android-phone", "ipad-portrait", "iphone"],
            expected_commit=commit_sha,
            require_provenance=bool(commit_sha),
        )
        (BENCH_DIR / "quality-gate.json").write_text(json.dumps(final_gate, indent=2), encoding="utf-8")
        return {
            "visualFunctionalGate": vf_gate,
            "finalGate": final_gate,
            "e2eChecks": all_e2e,
            "passedScreens": diff_report["passedScreens"],
            "totalScreens": diff_report["totalScreens"],
        }
    finally:
        if recon_srv is not None:
            recon_srv.terminate()
            recon_srv.wait(timeout=5)
        if orig_srv is not None:
            orig_srv.shutdown()
            orig_srv.server_close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ref-dir", type=Path, default=None)
    parser.add_argument("--orig-url", default="http://127.0.0.1:4182")
    parser.add_argument("--axe-report", type=Path, default=None)
    parser.add_argument("--lhci-report", type=Path, default=None)
    parser.add_argument("--security-report", type=Path, default=None)
    parser.add_argument("--require-final-gate", action="store_true")
    args = parser.parse_args()

    res = run_benchmark(
        ref_dir=args.ref_dir,
        orig_url=args.orig_url,
        axe_report=args.axe_report,
        lhci_report=args.lhci_report,
        security_report=args.security_report,
    )
    print(json.dumps({
        "passedScreens": res["passedScreens"],
        "totalScreens": res["totalScreens"],
        "visualFunctionalGate": res["visualFunctionalGate"]["overallStatus"],
        "finalGate": res["finalGate"]["overallStatus"],
    }, indent=2))
    if res["visualFunctionalGate"]["overallStatus"] != "PASS":
        return 1
    if args.require_final_gate and res["finalGate"]["overallStatus"] != "PASS":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
