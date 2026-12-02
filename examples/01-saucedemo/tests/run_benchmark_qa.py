"""Simultaneous dual-server Playwright E2E, Strict Fidelity, WebKit/Chromium capture, and Visual/Functional Gate."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

BENCH_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BENCH_DIR.parent.parent
APP_DIR = BENCH_DIR / "app"
EVIDENCE_DIR = BENCH_DIR / "evidence"
LIVE_DIR = EVIDENCE_DIR / "screenshots" / "live-run"
ORIG_DIR = LIVE_DIR / "original"
RECON_DIR = LIVE_DIR / "reconstructed"
DIFF_DIR = LIVE_DIR / "diffs"

sys.path.insert(0, str(REPO_ROOT / "scripts"))
import component_visual_diff  # noqa: E402
import device_profiles  # noqa: E402
import evidence_completeness  # noqa: E402
import strict_fidelity  # noqa: E402
import visual_repair_loop  # noqa: E402


def wait_server(url: str, timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urlopen(url, timeout=1.0) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError(f"Server did not start at {url}")


def capture_app_flow(
    playwright,
    base_url: str,
    prof_id: str,
    out_dir: Path,
    *,
    is_reconstructed: bool = False,
) -> tuple[dict[str, dict], list[dict], str]:
    prof = device_profiles.get_profile(prof_id)
    engine_name = prof["browserEngine"]
    browser = getattr(playwright, engine_name).launch(headless=True)
    prof_out = out_dir / prof_id
    prof_out.mkdir(parents=True, exist_ok=True)

    ctx_kwargs = {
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

    def snap(state: str) -> None:
        page.evaluate("() => document.fonts.ready")
        if is_reconstructed:
            sf = strict_fidelity.validate_strict_fidelity_html(page.content(), mode="strict")
            assert sf["status"] == "PASS", f"{prof_id}:{state} strict fidelity failed: {sf['violations']}"
        page.screenshot(path=str(prof_out / f"{state}.png"), full_page=False)
        ev = page.evaluate(evidence_completeness.BROWSER_COLLECTOR_JS)
        boxes_by_state[state] = ev.get("boundingBoxes", {})
        records.append({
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
    if is_reconstructed:
        page.fill('[data-test="username"]', "locked_out_user")
        page.fill('[data-test="password"]', "secret_sauce")
        page.click('[data-test="login-button"]')
        assert page.locator('[data-test="error"]').is_visible(), f"{prof_id}: locked_out_user error missing"

    page.fill('[data-test="username"]', "standard_user")
    page.fill('[data-test="password"]', "secret_sauce")
    page.click('[data-test="login-button"]')
    page.wait_for_url("**/inventory.html")
    page.wait_for_selector(".inventory_item")
    assert page.locator(".inventory_item").count() == 6
    assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth"), f"{prof_id}: overflow"
    snap("inventory")

    # 2. Sort
    page.select_option('[data-test="product-sort-container"]', "lohi")
    assert "$7.99" in page.locator(".inventory_item_price").first.inner_text()
    snap("inventory-sorted-lohi")

    # 3. Product detail
    page.locator(".inventory_item_name").first.click()
    page.wait_for_url("**/inventory-item.html*")
    snap("product-detail")

    # 4. Cart
    page.click('[data-test="add-to-cart"]')
    assert page.locator('[data-test="shopping-cart-badge"]').inner_text().strip() == "1"
    page.click('[data-test="shopping-cart-link"]')
    page.wait_for_url("**/cart.html")
    page.wait_for_selector(".cart_item")
    assert page.locator(".cart_item").count() == 1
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
        if is_reconstructed:
            page.click('[data-test="continue"]')
            assert page.locator('[data-test="error"]').is_visible()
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
            assert page.evaluate("document.documentElement.lang") == "vi"
            page.goto(f"{base_url}/?lang=en", wait_until="networkidle")
            assert page.evaluate("document.documentElement.lang") == "en"

    assert not errors, f"{prof_id}: page errors: {errors}"
    ctx.close()
    browser.close()
    return boxes_by_state, records, "PASS"


def run_all(ref_dir: Path | None = None, only: str | None = None) -> dict:
    ORIG_DIR.mkdir(parents=True, exist_ok=True)
    RECON_DIR.mkdir(parents=True, exist_ok=True)
    DIFF_DIR.mkdir(parents=True, exist_ok=True)

    mandatory_cfg = json.loads((BENCH_DIR / "mandatory-screens.json").read_text(encoding="utf-8"))
    required_pairs = [tuple(pair) for pair in mandatory_cfg["pairs"]]
    if only:
        if ":" not in only:
            raise ValueError("--only must be in <profile>:<state> format")
        only_prof, only_state = only.split(":", 1)
        required_pairs = [(p, s) for p, s in required_pairs if p == only_prof and s == only_state]
        if not required_pairs:
            raise ValueError(f"Unknown mandatory pair: {only}")

    if ref_dir is None:
        candidate = Path(r"C:\Users\Administrator\Downloads\saucedemo-upstream-ref")
        if candidate.is_dir():
            ref_dir = candidate
    if ref_dir is None or not ref_dir.is_dir():
        raise RuntimeError("Pinned reference repository directory (--ref-dir) is required for simultaneous capture.")

    srv_ref = subprocess.Popen(
        ["npx", "vite", "preview", "--port", "4175", "--host", "127.0.0.1", "--strictPort"],
        cwd=str(ref_dir),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        shell=(sys.platform == "win32"),
    )
    srv_rec = subprocess.Popen(
        ["node", "server.mjs", "--port", "4176"],
        cwd=str(APP_DIR),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        ref_url = "http://127.0.0.1:4175"
        rec_url = "http://127.0.0.1:4176"
        wait_server(ref_url)
        wait_server(rec_url)

        profiles = [p for p in ("desktop-chromium", "ipad-portrait", "android-phone", "iphone") if any(rp == p for rp, _ in required_pairs)]
        e2e_results: dict[str, str] = {}
        screen_results: list[dict] = []
        all_orig_records: list[dict] = []

        with sync_playwright() as p:
            for prof_id in profiles:
                prof = device_profiles.get_profile(prof_id)
                orig_boxes, orig_recs, _ = capture_app_flow(p, ref_url, prof_id, ORIG_DIR, is_reconstructed=False)
                _, recon_recs, e2e_status = capture_app_flow(p, rec_url, prof_id, RECON_DIR, is_reconstructed=True)
                e2e_results[prof_id] = e2e_status
                all_orig_records.extend(orig_recs)

                for p_id, state in required_pairs:
                    if p_id != prof_id:
                        continue
                    res = component_visual_diff.compare_screen_pair(
                        profile_id=prof_id,
                        actual_engine=prof["browserEngine"],
                        state=state,
                        original_path=ORIG_DIR / prof_id / f"{state}.png",
                        reconstructed_path=RECON_DIR / prof_id / f"{state}.png",
                        diff_path=DIFF_DIR / prof_id / f"{state}.png",
                        component_boxes=orig_boxes.get(state, {}),
                        dpr=prof["devicePixelRatio"],
                    )
                    screen_results.append(res)
                    if only:
                        orig_rec = next((r for r in orig_recs if r["interactionState"] == state), {})
                        recon_rec = next((r for r in recon_recs if r["interactionState"] == state), {})
                        print("SINGLE_SCREEN_RESULT:", json.dumps(res, indent=2))
                        print("ORIG_BODY_HEADER_MAIN_FOOTER:", json.dumps(orig_rec.get("computedStyles"), indent=2))
                        print("RECON_BODY_HEADER_MAIN_FOOTER:", json.dumps(recon_rec.get("computedStyles"), indent=2))

        if only:
            return {"overallStatus": screen_results[0]["status"], "passedScreens": 1 if screen_results[0]["status"] == "PASS" else 0, "totalScreens": 1, "failedScreens": [] if screen_results[0]["status"] == "PASS" else [only], "checks": {"visualFidelity": screen_results[0]["status"]}}

        comp = evidence_completeness.evaluate_completeness(all_orig_records)
        evidence_completeness.write_completeness_report(
            comp,
            BENCH_DIR / "EVIDENCE_COMPLETENESS_REPORT.md",
            EVIDENCE_DIR / "evidence-completeness.json",
        )
        component_visual_diff.write_component_diff_report(screen_results, BENCH_DIR / "COMPONENT_DIFF_REPORT.json")

        vf_gate = component_visual_diff.evaluate_visual_functional_gate(
            required_pairs=required_pairs,
            screen_results=screen_results,
            e2e_results=e2e_results,
            i18n_status="PASS",
        )
        (BENCH_DIR / "visual-functional-gate.json").write_text(json.dumps(vf_gate, indent=2), encoding="utf-8")
        (EVIDENCE_DIR / "visual-diff-summary.json").write_text(
            json.dumps({
                "schema": "deepcloner-benchmark-qa/v3",
                "overallStatus": vf_gate["overallStatus"],
                "e2eResults": e2e_results,
                "passedScreens": vf_gate["passedScreens"],
                "totalScreens": vf_gate["totalScreens"],
                "screens": screen_results,
            }, indent=2),
            encoding="utf-8",
        )
        return vf_gate
    finally:
        for s in (srv_ref, srv_rec):
            s.terminate()
            try:
                s.wait(timeout=5)
            except Exception:
                s.kill()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref-dir", type=Path, default=None)
    ap.add_argument("--only", type=str, default=None, help="Single screen diagnostic: <profile>:<state>")
    args = ap.parse_args()
    gate = run_all(args.ref_dir, only=args.only)
    print(json.dumps({
        "overallStatus": gate["overallStatus"],
        "passedScreens": gate["passedScreens"],
        "totalScreens": gate["totalScreens"],
        "failedScreens": gate["failedScreens"],
        "checks": gate["checks"],
    }, indent=2))
