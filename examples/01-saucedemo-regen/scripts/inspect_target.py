import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.path.insert(0, r"C:\Users\Administrator\Downloads\deepcloner-isolated-run\.agent\skills\deepcloner\scripts")
import evidence_completeness as ec
import asset_pipeline as ap

OUT_DIR = Path(r"C:\Users\Administrator\Downloads\deepcloner-bench\examples\01-saucedemo-regen")
ASSETS_DIR = OUT_DIR / "reconstructed-app" / "public" / "assets"
ASSETS_DIR.mkdir(parents=True, exist_ok=True)

TARGET = "http://127.0.0.1:4182"

PROFILES = [
    {
        "profileId": "desktop-chromium",
        "browserEngine": "chromium",
        "viewport": {"width": 1280, "height": 800},
        "devicePixelRatio": 1.0,
        "hasTouch": False,
    },
    {
        "profileId": "mobile-chromium",
        "browserEngine": "chromium",
        "viewport": {"width": 390, "height": 844},
        "devicePixelRatio": 1.0,
        "hasTouch": True,
    },
]

def collect_state(page, prof, state_name):
    page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
    page.wait_for_timeout(150)
    rec = page.evaluate(ec.BROWSER_COLLECTOR_JS)
    rec["profile"] = prof["profileId"]
    rec["device"] = prof["profileId"]
    rec["browserEngine"] = prof["browserEngine"]
    rec["locale"] = "en"
    rec["theme"] = "light"
    rec["state"] = state_name
    rec["interactionState"] = state_name
    rec["viewport"] = prof["viewport"]
    return rec

def main():
    records = []
    observed_details = {}
    downloaded_assets = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for prof in PROFILES:
            context = browser.new_context(
                viewport=prof["viewport"],
                device_scale_factor=prof["devicePixelRatio"],
                has_touch=prof["hasTouch"],
                reduced_motion="reduce",
                locale="en-US",
            )
            page = context.new_page()

            # 1. Login
            page.goto(TARGET, wait_until="networkidle")
            records.append(collect_state(page, prof, "login"))
            if prof["profileId"] == "desktop-chromium":
                observed_details["login_text"] = page.inner_text("body")
                observed_details["login_html"] = page.inner_html("body")
                observed_details["title"] = page.title()
                observed_details["stylesheets_text"] = page.evaluate("""() => {
                    const out = [];
                    for (const s of document.styleSheets) {
                        try {
                            out.push({ href: s.href || 'inline', css: Array.from(s.cssRules).map(r => r.cssText).join('\\n') });
                        } catch (e) {
                            out.push({ href: s.href || 'inline', error: String(e) });
                        }
                    }
                    return out;
                }""")

            # Perform login
            page.fill('[data-test="username"]', "standard_user")
            page.fill('[data-test="password"]', "secret_sauce")
            page.click('[data-test="login-button"]')
            page.wait_for_load_state("networkidle")

            # 2. Inventory
            records.append(collect_state(page, prof, "inventory"))
            if prof["profileId"] == "desktop-chromium":
                observed_details["inventory_url"] = page.url
                observed_details["inventory_html"] = page.inner_html("body")
                # Collect image URLs
                imgs = page.evaluate("""() => Array.from(document.querySelectorAll('img')).map(i => ({
                    src: i.getAttribute('src') || '',
                    currentSrc: i.currentSrc || '',
                    alt: i.getAttribute('alt') || ''
                }))""")
                for img in imgs:
                    src = img["currentSrc"] or img["src"]
                    if src and src not in downloaded_assets:
                        downloaded_assets[src] = img

            # 3. Menu Open
            page.click("#react-burger-menu-btn")
            page.wait_for_timeout(200)
            records.append(collect_state(page, prof, "menu-open"))
            if prof["profileId"] == "desktop-chromium":
                observed_details["menu_open_html"] = page.inner_html("body")

            # Close menu
            page.click("#react-burger-cross-btn")
            page.wait_for_timeout(150)

            # Add first item to cart and go to cart? Wait: let's check if cart is captured empty or with item.
            # Let's add 1 item to cart? Wait - let's check what cart looks like with and without item, or just click cart icon.
            # Actually let's click add-to-cart on sauce-labs-backpack so cart + checkout-step-one has realistic state, OR let's check both!
            page.click('[data-test="shopping-cart-link"]')
            page.wait_for_load_state("networkidle")
            records.append(collect_state(page, prof, "cart"))
            if prof["profileId"] == "desktop-chromium":
                observed_details["cart_url"] = page.url
                observed_details["cart_html"] = page.inner_html("body")

            # 5. Checkout Step One
            page.click('[data-test="checkout"]')
            page.wait_for_load_state("networkidle")
            records.append(collect_state(page, prof, "checkout-step-one"))
            if prof["profileId"] == "desktop-chromium":
                observed_details["checkout1_url"] = page.url
                observed_details["checkout1_html"] = page.inner_html("body")

            # 6. Logged Out (via menu -> logout)
            page.click("#react-burger-menu-btn")
            page.wait_for_timeout(150)
            page.click('[data-test="logout-sidebar-link"]')
            page.wait_for_load_state("networkidle")
            records.append(collect_state(page, prof, "logged-out"))
            if prof["profileId"] == "desktop-chromium":
                observed_details["logged_out_url"] = page.url

            # Also inspect product detail, checkout step two, checkout complete, and error states on desktop
            if prof["profileId"] == "desktop-chromium":
                # Test invalid login error
                page.fill('[data-test="username"]', "locked_out_user")
                page.fill('[data-test="password"]', "secret_sauce")
                page.click('[data-test="login-button"]')
                page.wait_for_timeout(100)
                observed_details["locked_out_html"] = page.inner_html("body")

                # Login again and inspect item detail + checkout step two + complete
                page.fill('[data-test="username"]', "standard_user")
                page.fill('[data-test="password"]', "secret_sauce")
                page.click('[data-test="login-button"]')
                page.wait_for_load_state("networkidle")
                page.click('[data-test="add-to-cart-sauce-labs-backpack"]')
                observed_details["cart_with_item_badge"] = page.inner_html(".shopping_cart_container")
                page.click('[data-test="item-4-title-link"]')
                page.wait_for_load_state("networkidle")
                observed_details["item_detail_url"] = page.url
                observed_details["item_detail_html"] = page.inner_html("body")

                page.click('[data-test="shopping-cart-link"]')
                page.wait_for_load_state("networkidle")
                observed_details["cart_with_item_html"] = page.inner_html("body")

                page.click('[data-test="checkout"]')
                page.wait_for_load_state("networkidle")
                page.fill('[data-test="firstName"]', "Jane")
                page.fill('[data-test="lastName"]', "Doe")
                page.fill('[data-test="postalCode"]', "12345")
                page.click('[data-test="continue"]')
                page.wait_for_load_state("networkidle")
                observed_details["checkout2_url"] = page.url
                observed_details["checkout2_html"] = page.inner_html("body")

                page.click('[data-test="finish"]')
                page.wait_for_load_state("networkidle")
                observed_details["checkout_complete_url"] = page.url
                observed_details["checkout_complete_html"] = page.inner_html("body")

            context.close()
        browser.close()

    # Save evidence
    ev_dir = OUT_DIR / "evidence"
    ev_dir.mkdir(parents=True, exist_ok=True)
    ev_path = ev_dir / "original-evidence.json"
    ev_path.write_text(json.dumps({"schema": "deepcloner-evidence-records/v1", "records": records}, indent=2), encoding="utf-8")

    comp_report = ec.evaluate_completeness(records)
    ec.write_completeness_report(
        comp_report,
        ev_dir / "EVIDENCE_COMPLETENESS_REPORT.md",
        ev_dir / "evidence-completeness.json",
    )

    # Save observed details for reconstruction
    (ev_dir / "observed-details.json").write_text(json.dumps(observed_details, indent=2), encoding="utf-8")

    # Download authorized assets
    import urllib.request
    manifest_inputs = []
    for idx, (src_url, info) in enumerate(downloaded_assets.items(), start=1):
        fname = Path(src_url.split("?")[0]).name or f"asset-{idx}.png"
        dest = ASSETS_DIR / fname
        urllib.request.urlretrieve(src_url, dest)
        manifest_inputs.append({
            "evidenceId": f"ev-{idx:04d}",
            "sourceUrl": src_url,
            "assetType": "image",
            "usageLocation": info.get("alt") or fname,
            "licenseStatus": "AUTHORIZED_OWNER",
            "downloadStatus": "REUSED_EXACT",
            "localPath": str(dest),
            "relativePath": f"public/assets/{fname}",
        })

    manifest = ap.build_asset_manifest(manifest_inputs, strict_fidelity=True)
    (OUT_DIR / "ASSET_MANIFEST.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print("Completeness:", comp_report["status"], comp_report["completeRecords"], "/", comp_report["totalRecords"])
    print("Assets:", manifest["status"], manifest["authorizedCount"], "downloaded")

if __name__ == "__main__":
    main()
