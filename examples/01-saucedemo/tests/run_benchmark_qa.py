"""Reproducible functional E2E, reconstructed screenshot capture, and visual diff suite for 01-saucedemo."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

from PIL import Image, ImageChops, ImageStat
from playwright.sync_api import sync_playwright

BENCH_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BENCH_DIR.parent.parent
APP_DIR = BENCH_DIR / "app"
EVIDENCE_DIR = BENCH_DIR / "evidence"
ORIG_DIR = EVIDENCE_DIR / "screenshots" / "original"
RECON_DIR = EVIDENCE_DIR / "screenshots" / "reconstructed"
DIFF_DIR = EVIDENCE_DIR / "screenshots" / "diffs"

sys.path.insert(0, str(REPO_ROOT / "scripts"))
import device_profiles  # noqa: E402


def wait_server(url: str, timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urlopen(url, timeout=1.0) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError(f"Reconstructed server did not start at {url}")


def compute_diff(orig_path: Path, recon_path: Path, diff_path: Path) -> dict:
    diff_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(orig_path) as a, Image.open(recon_path) as b:
        a_rgb = a.convert("RGB")
        b_rgb = b.convert("RGB")
        if a_rgb.size != b_rgb.size:
            b_rgb = b_rgb.resize(a_rgb.size)
        diff = ImageChops.difference(a_rgb, b_rgb)
        diff.save(diff_path)
        mean_channels = ImageStat.Stat(diff).mean
        mean_diff = sum(mean_channels) / (len(mean_channels) * 255.0)
        return {
            "original": str(orig_path.relative_to(BENCH_DIR)).replace("\\", "/"),
            "reconstructed": str(recon_path.relative_to(BENCH_DIR)).replace("\\", "/"),
            "diff": str(diff_path.relative_to(BENCH_DIR)).replace("\\", "/"),
            "dimensions": list(a_rgb.size),
            "meanNormalizedDiff": round(mean_diff, 4),
        }


def run_all() -> dict:
    RECON_DIR.mkdir(parents=True, exist_ok=True)
    DIFF_DIR.mkdir(parents=True, exist_ok=True)

    srv = subprocess.Popen(
        ["node", "server.mjs", "--port", "4176"],
        cwd=str(APP_DIR),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        base_url = "http://127.0.0.1:4176"
        wait_server(base_url)

        profiles = ["desktop-chromium", "ipad-portrait", "android-phone", "iphone"]
        e2e_results = {}
        diff_records = []

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            for prof_id in profiles:
                prof = device_profiles.get_profile(prof_id)
                prof_recon = RECON_DIR / prof_id
                prof_recon.mkdir(parents=True, exist_ok=True)
                ctx = browser.new_context(
                    viewport=prof["viewport"],
                    device_scale_factor=prof["devicePixelRatio"],
                    has_touch=prof["hasTouch"],
                    user_agent=prof["userAgent"],
                    locale=prof["locale"],
                )
                page = ctx.new_page()
                console_errors = []
                page.on("pageerror", lambda err: console_errors.append(str(err)))

                def snap(state: str) -> None:
                    out_png = prof_recon / f"{state}.png"
                    page.screenshot(path=str(out_png), full_page=False)
                    orig_png = ORIG_DIR / prof_id / f"{state}.png"
                    if orig_png.is_file():
                        diff_records.append(compute_diff(orig_png, out_png, DIFF_DIR / prof_id / f"{state}.png"))

                # 1. Login validation + synthetic standard_user login
                page.goto(base_url, wait_until="networkidle")
                snap("login")
                page.fill('[data-test="username"]', "locked_out_user")
                page.fill('[data-test="password"]', "secret_sauce")
                page.click('[data-test="login-button"]')
                assert page.locator('[data-test="error"]').is_visible(), f"{prof_id}: locked_out_user error missing"

                page.fill('[data-test="username"]', "standard_user")
                page.fill('[data-test="password"]', "secret_sauce")
                page.click('[data-test="login-button"]')
                page.wait_for_url("**/inventory.html")
                assert page.locator(".inventory_item").count() == 6, f"{prof_id}: expected 6 inventory items"
                overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
                assert not overflow, f"{prof_id}: horizontal overflow detected on inventory"
                snap("inventory")

                # 2. Sorting (lohi, hilo, za, az)
                page.select_option('[data-test="product-sort-container"]', "lohi")
                first_price = page.locator(".inventory_item_price").first.inner_text()
                assert "$7.99" in first_price, f"{prof_id}: lohi sort failed ({first_price})"
                snap("inventory-sorted-lohi")

                page.select_option('[data-test="product-sort-container"]', "hilo")
                assert "$49.99" in page.locator(".inventory_item_price").first.inner_text()

                # 3. Product detail
                page.locator(".inventory_item_name").first.click()
                page.wait_for_url("**/inventory-item.html*")
                snap("product-detail")

                # 4. Add to cart + Cart view
                page.click('[data-test="add-to-cart"]')
                assert page.locator('[data-test="shopping-cart-badge"]').inner_text().strip() == "1"
                page.click('[data-test="shopping-cart-link"]')
                page.wait_for_url("**/cart.html")
                assert page.locator(".cart_item").count() == 1
                snap("cart")

                if prof_id == "desktop-chromium":
                    # 5. Locale switcher verification (en -> vi -> zh-CN -> en)
                    page.select_option("#locale-switcher", "vi")
                    page.wait_for_function("document.documentElement.lang === 'vi'")
                    page.select_option("#locale-switcher", "zh-CN")
                    page.wait_for_function("document.documentElement.lang === 'zh-CN'")
                    page.select_option("#locale-switcher", "en")
                    page.wait_for_function("document.documentElement.lang === 'en'")

                    # 6. Checkout Step 1 -> Step 2 -> Complete
                    page.click('[data-test="checkout"]')
                    page.wait_for_url("**/checkout-step-one.html")
                    snap("checkout-step-one")
                    page.click('[data-test="continue"]')
                    assert page.locator('[data-test="error"]').is_visible(), "Checkout validation error missing"
                    page.fill('[data-test="firstName"]', "QA")
                    page.fill('[data-test="lastName"]', "Tester")
                    page.fill('[data-test="postalCode"]', "94107")
                    page.click('[data-test="continue"]')
                    page.wait_for_url("**/checkout-step-two.html")
                    snap("checkout-step-two")
                    page.click('[data-test="finish"]')
                    page.wait_for_url("**/checkout-complete.html")
                    snap("checkout-complete")

                    # 7. Burger Menu & Logout
                    page.click("#react-burger-menu-btn")
                    page.wait_for_timeout(150)
                    snap("menu-open")
                    page.click("#logout_sidebar_link")
                    page.wait_for_url(f"{base_url}/")
                    snap("logged-out")

                assert not console_errors, f"{prof_id}: page errors: {console_errors}"
                e2e_results[prof_id] = "PASS"
                ctx.close()
            browser.close()

        summary = {
            "schema": "deepcloner-benchmark-qa/v1",
            "status": "PASS",
            "e2eResults": e2e_results,
            "visualDiffsCount": len(diff_records),
            "visualDiffs": diff_records,
        }
        (EVIDENCE_DIR / "visual-diff-summary.json").write_text(
            json.dumps(summary, indent=2), encoding="utf-8"
        )
        return summary
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=5)
        except Exception:
            srv.kill()


if __name__ == "__main__":
    res = run_all()
    print(json.dumps({"status": res["status"], "e2eResults": res["e2eResults"], "visualDiffsCount": res["visualDiffsCount"]}, indent=2))
