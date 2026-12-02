import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

SKILL_SCRIPTS = Path(r"C:\Users\Administrator\Downloads\deepcloner-isolated-run\.agent\skills\deepcloner\scripts")
sys.path.insert(0, str(SKILL_SCRIPTS))

import device_profiles
import evidence_completeness as ec
import component_visual_diff as cvd
import strict_fidelity
import check_i18n

BASE_DIR = Path(r"C:\Users\Administrator\Downloads\deepcloner-bench\examples\01-saucedemo-regen")
ORIG_URL = "http://127.0.0.1:4182"
RECON_URL = "http://127.0.0.1:4183"

# Register benchmark profiles in-memory matching benchmark.config.json
device_profiles.BUILTIN_PROFILES["desktop-chromium"]["viewport"] = {"width": 1280, "height": 800}
device_profiles.BUILTIN_PROFILES["desktop-chromium"]["screen"] = {"width": 1280, "height": 800}
device_profiles.BUILTIN_PROFILES["mobile-chromium"] = {
    "profileId": "mobile-chromium",
    "deviceClass": "mobile",
    "browserEngine": "chromium",
    "viewport": {"width": 390, "height": 844},
    "screen": {"width": 390, "height": 844},
    "devicePixelRatio": 1.0,
    "hasTouch": True,
    "maxTouchPoints": 5,
    "orientation": "portrait",
    "userAgent": (
        "Mozilla/5.0 (Linux; Android 14; Pixel 8) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Mobile Safari/537.36"
    ),
}

PROFILES = [
    device_profiles.get_profile("desktop-chromium"),
    device_profiles.get_profile("mobile-chromium"),
]
STATES = ["login", "inventory", "menu-open", "cart", "checkout-step-one", "logged-out"]


def wait_for_server(url: str, timeout: float = 10.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.2)
    raise RuntimeError(f"Server did not become ready at {url}")


def capture_site(browser, base_url: str, label: str, screenshot_dir: Path) -> list[dict]:
    records = []
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    for prof in PROFILES:
        pid = prof["profileId"]
        context = browser.new_context(
            viewport=prof["viewport"],
            device_scale_factor=prof["devicePixelRatio"],
            has_touch=prof["hasTouch"],
            reduced_motion="reduce",
            locale="en-US",
        )
        page = context.new_page()

        def snap(state_name: str):
            page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
            page.wait_for_timeout(150)
            shot_path = screenshot_dir / f"{pid}-{state_name}.png"
            page.screenshot(path=str(shot_path), full_page=False)
            rec = page.evaluate(ec.BROWSER_COLLECTOR_JS)
            rec["profile"] = pid
            rec["device"] = pid
            rec["browserEngine"] = prof["browserEngine"]
            rec["locale"] = "en"
            rec["theme"] = "light"
            rec["state"] = state_name
            rec["interactionState"] = state_name
            rec["viewport"] = prof["viewport"]
            records.append(rec)

        # 1. login
        page.goto(base_url, wait_until="networkidle")
        snap("login")

        # Login
        page.fill('[data-test="username"]', "standard_user")
        page.fill('[data-test="password"]', "secret_sauce")
        page.click('[data-test="login-button"]')
        page.wait_for_load_state("networkidle")

        # 2. inventory
        snap("inventory")

        # 3. menu-open
        page.click("#react-burger-menu-btn")
        page.wait_for_timeout(350)
        snap("menu-open")

        # Close menu
        page.click("#react-burger-cross-btn")
        page.wait_for_timeout(350)

        # 4. cart
        page.click('[data-test="shopping-cart-link"]')
        page.wait_for_load_state("networkidle")
        snap("cart")

        # 5. checkout-step-one
        page.click('[data-test="checkout"]')
        page.wait_for_load_state("networkidle")
        snap("checkout-step-one")

        # 6. logged-out
        page.click("#react-burger-menu-btn")
        page.wait_for_timeout(350)
        page.click('[data-test="logout-sidebar-link"]')
        page.wait_for_load_state("networkidle")
        snap("logged-out")

        context.close()
    return records


def run_e2e_tests(browser) -> dict[str, str]:
    results = {}
    context = browser.new_context(viewport={"width": 1280, "height": 800}, reduced_motion="reduce")
    page = context.new_page()

    # 1. Locked out user error
    try:
        page.goto(RECON_URL, wait_until="networkidle")
        page.fill('[data-test="username"]', "locked_out_user")
        page.fill('[data-test="password"]', "secret_sauce")
        page.click('[data-test="login-button"]')
        err = page.locator('[data-test="error"]').inner_text()
        results["login_invalid_locked_out"] = "PASS" if "locked out" in err.lower() else "FAIL"
    except Exception:
        results["login_invalid_locked_out"] = "FAIL"

    # 2. Valid login
    try:
        page.goto(RECON_URL, wait_until="networkidle")
        page.fill('[data-test="username"]', "standard_user")
        page.fill('[data-test="password"]', "secret_sauce")
        page.click('[data-test="login-button"]')
        page.wait_for_url("**/inventory.html")
        results["login_valid_standard"] = "PASS"
    except Exception:
        results["login_valid_standard"] = "FAIL"

    # 3. Sort low to high
    try:
        page.select_option('[data-test="product-sort-container"]', "lohi")
        first_price = page.locator('[data-test="inventory-item-price"]').first.inner_text()
        results["inventory_sort_lohi"] = "PASS" if first_price.strip() == "$7.99" else "FAIL"
    except Exception:
        results["inventory_sort_lohi"] = "FAIL"

    # 4. Add to cart & badge
    try:
        page.click('[data-test="add-to-cart-sauce-labs-backpack"]')
        badge = page.locator('[data-test="shopping-cart-badge"]').inner_text()
        results["add_to_cart_and_badge"] = "PASS" if badge.strip() == "1" else "FAIL"
    except Exception:
        results["add_to_cart_and_badge"] = "FAIL"

    # 5. Checkout E2E
    try:
        page.click('[data-test="shopping-cart-link"]')
        page.click('[data-test="checkout"]')
        page.fill('[data-test="firstName"]', "Jane")
        page.fill('[data-test="lastName"]', "Doe")
        page.fill('[data-test="postalCode"]', "12345")
        page.click('[data-test="continue"]')
        total_txt = page.locator('[data-test="total-label"]').inner_text()
        page.click('[data-test="finish"]')
        complete_txt = page.locator('[data-test="complete-header"]').inner_text()
        results["checkout_flow_e2e"] = (
            "PASS" if ("$32.39" in total_txt and "Thank you for your order!" in complete_txt) else "FAIL"
        )
    except Exception:
        results["checkout_flow_e2e"] = "FAIL"

    # 6. Logout
    try:
        page.click("#react-burger-menu-btn")
        page.wait_for_timeout(200)
        page.click('[data-test="logout-sidebar-link"]')
        has_login_btn = page.locator('[data-test="login-button"]').is_visible()
        results["logout_flow"] = "PASS" if has_login_btn else "FAIL"
    except Exception:
        results["logout_flow"] = "FAIL"

    # 7. Strict fidelity HTML check
    try:
        html = page.content()
        sf = strict_fidelity.validate_strict_fidelity_html(html, mode="strict")
        results["strict_fidelity_html"] = sf["status"]
    except Exception:
        results["strict_fidelity_html"] = "FAIL"

    context.close()
    return results


def main():
    server_proc = subprocess.Popen(
        [sys.executable, str(BASE_DIR / "reconstructed-app" / "server.py"), "--port", "4183"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        wait_for_server(ORIG_URL, timeout=5.0)
        wait_for_server(RECON_URL, timeout=10.0)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            orig_records = capture_site(browser, ORIG_URL, "original", BASE_DIR / "screenshots" / "original")
            recon_records = capture_site(browser, RECON_URL, "reconstructed", BASE_DIR / "screenshots" / "reconstructed")
            e2e_results = run_e2e_tests(browser)
            browser.close()

        # Save evidence
        ev_dir = BASE_DIR / "evidence"
        ev_dir.mkdir(parents=True, exist_ok=True)
        (ev_dir / "original-evidence.json").write_text(
            json.dumps({"schema": "deepcloner-evidence-records/v1", "records": orig_records}, indent=2),
            encoding="utf-8",
        )
        (ev_dir / "reconstructed-evidence.json").write_text(
            json.dumps({"schema": "deepcloner-evidence-records/v1", "records": recon_records}, indent=2),
            encoding="utf-8",
        )
        comp = ec.evaluate_completeness(orig_records)
        ec.write_completeness_report(comp, ev_dir / "EVIDENCE_COMPLETENESS_REPORT.md", ev_dir / "evidence-completeness.json")

        # Component visual diff
        orig_map = {(r["profile"], r["state"]): r for r in orig_records}
        screen_results = []
        for prof in PROFILES:
            pid = prof["profileId"]
            for st in STATES:
                rec = orig_map.get((pid, st), {})
                res = cvd.compare_screen_pair(
                    profile_id=pid,
                    actual_engine="chromium",
                    state=st,
                    original_path=BASE_DIR / "screenshots" / "original" / f"{pid}-{st}.png",
                    reconstructed_path=BASE_DIR / "screenshots" / "reconstructed" / f"{pid}-{st}.png",
                    diff_path=BASE_DIR / "diffs" / f"{pid}-{st}.png",
                    component_boxes=rec.get("boundingBoxes") or {},
                    dpr=prof["devicePixelRatio"],
                    max_mean_diff=0.05,
                    max_pixel_mismatch=0.05,
                    min_ssim=0.95,
                )
                screen_results.append(res)

        cvd.write_component_diff_report(screen_results, BASE_DIR / "COMPONENT_DIFF_REPORT.json")

        # i18n check
        i18n_errs = check_i18n.check(BASE_DIR / "reconstructed-app" / "src" / "locales", "en")
        i18n_status = "PASS" if not i18n_errs else "FAIL"

        # Visual + functional gate
        required_pairs = [(p["profileId"], s) for p in PROFILES for s in STATES]
        vf_gate = cvd.evaluate_visual_functional_gate(
            required_pairs=required_pairs,
            screen_results=screen_results,
            e2e_results=e2e_results,
            i18n_status=i18n_status,
        )
        vf_gate["e2eResults"] = e2e_results
        vf_gate_path = BASE_DIR / "visual-functional-gate.json"
        vf_gate_path.write_text(json.dumps(vf_gate, indent=2), encoding="utf-8")

        # Final aggregate gate (fail-closed)
        final_gate = cvd.aggregate_final_gate(
            visual_functional_gate_path=vf_gate_path,
            completeness_path=ev_dir / "evidence-completeness.json",
            asset_manifest_path=BASE_DIR / "ASSET_MANIFEST.json",
            axe_report_path=None,
            lighthouse_manifest_path=None,
            security_gate_path=None,
        )
        final_gate["visualFunctionalGate"] = vf_gate
        (BASE_DIR / "quality-gate.json").write_text(json.dumps(final_gate, indent=2), encoding="utf-8")

        # Print summary
        for s in screen_results:
            print(
                f"{s['profile']:16s} {s['state']:18s} {s['status']:4s} "
                f"diff={s.get('meanNormalizedDiff')} mismatch={s.get('pixelMismatchRatio')} ssim={s.get('ssim')}"
            )
        print("E2E:", e2e_results)
        print("VisualFunctionalGate:", vf_gate["overallStatus"])
        print("FinalAggregateGate:", final_gate["overallStatus"], "blocking:", final_gate["blockingChecks"])
    finally:
        server_proc.terminate()
        server_proc.wait(timeout=5)


if __name__ == "__main__":
    main()
