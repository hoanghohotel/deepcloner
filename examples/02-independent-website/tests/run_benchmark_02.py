from __future__ import annotations

import functools
import http.server
import json
import socketserver
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

BENCH_DIR = Path(__file__).resolve().parent.parent
RECON_DIR = BENCH_DIR / "reconstructed-app"
SCRIPTS_DIR = Path(r"C:\Users\Administrator\Downloads\deepcloner-isolated-run\.agent\skills\deepcloner\scripts")
sys.path.insert(0, str(SCRIPTS_DIR))

import check_i18n  # noqa: E402
import component_visual_diff  # noqa: E402
import device_profiles  # noqa: E402
import evidence_completeness  # noqa: E402
import strict_fidelity  # noqa: E402

ORIG_URL = "http://127.0.0.1:4180"
RECON_HOST = "127.0.0.1"
RECON_PORT = 4181
RECON_URL = f"http://{RECON_HOST}:{RECON_PORT}"

# Register mobile-chromium (390x844) in-memory for component_visual_diff engine validation
device_profiles.BUILTIN_PROFILES.setdefault(
    "mobile-chromium",
    {
        "profileId": "mobile-chromium",
        "deviceClass": "mobile",
        "browserEngine": "chromium",
        "viewport": {"width": 390, "height": 844},
        "screen": {"width": 390, "height": 844},
        "devicePixelRatio": 1.0,
        "hasTouch": True,
        "maxTouchPoints": 5,
        "orientation": "portrait",
        "userAgent": device_profiles.BUILTIN_PROFILES["android-phone"]["userAgent"],
    },
)


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass


class _ReusableTCPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_recon_server() -> tuple[_ReusableTCPServer, threading.Thread]:
    handler = functools.partial(_QuietHandler, directory=str(RECON_DIR))
    srv = _ReusableTCPServer((RECON_HOST, RECON_PORT), handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, t


def capture_pair_state(
    page: Any,
    base_url: str,
    profile_id: str,
    viewport: dict[str, int],
    state_name: str,
    shot_path: Path,
    action_fn: Any = None,
) -> dict[str, Any]:
    page.goto(base_url, wait_until="networkidle")
    page.evaluate("() => document.fonts.ready")
    if action_fn is not None:
        action_fn(page)
        page.wait_for_timeout(150)

    raw = page.evaluate(evidence_completeness.BROWSER_COLLECTOR_JS)
    record = {
        "route": raw.get("route", "/"),
        "device": profile_id,
        "browserEngine": "chromium",
        "locale": "en",
        "theme": "light",
        "interactionState": state_name,
        "viewport": viewport,
        **raw,
    }
    shot_path.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(shot_path), full_page=False)
    return record


def run_e2e_tests(browser: Any) -> dict[str, str]:
    results: dict[str, str] = {}

    # Desktop E2E
    d_ctx = browser.new_context(
        viewport={"width": 1280, "height": 800},
        device_scale_factor=1.0,
        has_touch=False,
        reduced_motion="reduce",
        locale="en-US",
    )
    pg = d_ctx.new_page()
    pg.goto(RECON_URL, wait_until="networkidle")
    pg.evaluate("() => document.fonts.ready")

    # 1. Filter tabs
    try:
        assert pg.locator(".cluster-row").count() == 4
        assert pg.locator("#visible-count").inner_text().strip() == "4 clusters"
        pg.click('button.nav-item[data-filter="degraded"]')
        assert pg.locator(".cluster-row").count() == 2
        assert pg.locator("#visible-count").inner_text().strip() == "2 clusters"
        pg.click('button.nav-item[data-filter="healthy"]')
        assert pg.locator(".cluster-row").count() == 2
        pg.click('button.nav-item[data-filter="all"]')
        assert pg.locator(".cluster-row").count() == 4
        results["filter_tabs"] = "PASS"
    except Exception:
        results["filter_tabs"] = "FAIL"

    # 2. Search input
    try:
        pg.fill("#node-search", "oslo")
        assert pg.locator(".cluster-row").count() == 1
        assert pg.locator("#visible-count").inner_text().strip() == "1 cluster"
        pg.fill("#node-search", "")
        assert pg.locator(".cluster-row").count() == 4
        results["search_filter"] = "PASS"
    except Exception:
        results["search_filter"] = "FAIL"

    # 3. Modal open & close
    try:
        assert "hidden" in (pg.locator("#detail-modal").get_attribute("class") or "")
        pg.click('button.inspect-btn[data-cluster="oslo-core-1"]')
        assert "hidden" not in (pg.locator("#detail-modal").get_attribute("class") or "")
        assert pg.locator("#modal-title").inner_text().strip() == "oslo-core-1"
        assert "Zone eu-north-1a" in pg.locator("#modal-body").inner_text()
        pg.click("#modal-close")
        assert "hidden" in (pg.locator("#detail-modal").get_attribute("class") or "")
        results["modal_open_close"] = "PASS"
    except Exception:
        results["modal_open_close"] = "FAIL"

    d_ctx.close()

    # 4. Mobile drawer toggle
    m_ctx = browser.new_context(
        viewport={"width": 390, "height": 844},
        device_scale_factor=1.0,
        has_touch=True,
        reduced_motion="reduce",
        locale="en-US",
    )
    m_pg = m_ctx.new_page()
    m_pg.goto(RECON_URL, wait_until="networkidle")
    m_pg.evaluate("() => document.fonts.ready")
    try:
        assert "is-open" not in (m_pg.locator("#nav-drawer").get_attribute("class") or "")
        m_pg.click("#menu-toggle")
        assert "is-open" in (m_pg.locator("#nav-drawer").get_attribute("class") or "")
        assert m_pg.locator("#menu-toggle").get_attribute("aria-expanded") == "true"
        m_pg.click("#menu-toggle")
        assert "is-open" not in (m_pg.locator("#nav-drawer").get_attribute("class") or "")
        results["mobile_drawer_toggle"] = "PASS"
    except Exception:
        results["mobile_drawer_toggle"] = "FAIL"
    m_ctx.close()

    return results


def main() -> int:
    srv, _ = start_recon_server()
    try:
        states = [
            ("desktop-chromium", {"width": 1280, "height": 800}, False, "default", None),
            (
                "desktop-chromium",
                {"width": 1280, "height": 800},
                False,
                "filter-degraded",
                lambda pg: pg.click('button.nav-item[data-filter="degraded"]'),
            ),
            (
                "desktop-chromium",
                {"width": 1280, "height": 800},
                False,
                "modal-open",
                lambda pg: pg.click('button.inspect-btn[data-cluster="oslo-core-1"]'),
            ),
            ("mobile-chromium", {"width": 390, "height": 844}, True, "default", None),
            (
                "mobile-chromium",
                {"width": 390, "height": 844},
                True,
                "drawer-open",
                lambda pg: pg.click("#menu-toggle"),
            ),
        ]

        orig_records: list[dict[str, Any]] = []
        recon_records: list[dict[str, Any]] = []
        screen_results: list[dict[str, Any]] = []

        with sync_playwright() as p:
            browser = p.chromium.launch()

            for profile_id, viewport, has_touch, state_name, action_fn in states:
                ctx_args = {
                    "viewport": viewport,
                    "device_scale_factor": 1.0,
                    "has_touch": has_touch,
                    "reduced_motion": "reduce",
                    "locale": "en-US",
                }
                orig_ctx = browser.new_context(**ctx_args)
                recon_ctx = browser.new_context(**ctx_args)
                orig_page = orig_ctx.new_page()
                recon_page = recon_ctx.new_page()

                orig_shot = BENCH_DIR / "screenshots" / "original" / f"{profile_id}__{state_name}.png"
                recon_shot = BENCH_DIR / "screenshots" / "reconstructed" / f"{profile_id}__{state_name}.png"
                diff_shot = BENCH_DIR / "diffs" / f"{profile_id}__{state_name}.png"

                orig_rec = capture_pair_state(orig_page, ORIG_URL, profile_id, viewport, state_name, orig_shot, action_fn)
                recon_rec = capture_pair_state(recon_page, RECON_URL, profile_id, viewport, state_name, recon_shot, action_fn)
                orig_records.append(orig_rec)
                recon_records.append(recon_rec)

                orig_ctx.close()
                recon_ctx.close()

                res = component_visual_diff.compare_screen_pair(
                    profile_id=profile_id,
                    actual_engine="chromium",
                    state=state_name,
                    original_path=orig_shot,
                    reconstructed_path=recon_shot,
                    diff_path=diff_shot,
                    component_boxes=orig_rec.get("boundingBoxes"),
                    dpr=1.0,
                    max_mean_diff=0.05,
                    max_pixel_mismatch=0.05,
                    min_ssim=0.95,
                )
                screen_results.append(res)

            e2e_results = run_e2e_tests(browser)
            browser.close()

        # Save evidence
        orig_ev_path = BENCH_DIR / "evidence" / "original-evidence.json"
        recon_ev_path = BENCH_DIR / "evidence" / "reconstructed-evidence.json"
        orig_ev_path.write_text(json.dumps({"schema": "deepcloner-evidence/v1", "records": orig_records}, indent=2), encoding="utf-8")
        recon_ev_path.write_text(json.dumps({"schema": "deepcloner-evidence/v1", "records": recon_records}, indent=2), encoding="utf-8")

        comp_report = evidence_completeness.evaluate_completeness(orig_records)
        comp_json_path = BENCH_DIR / "evidence" / "evidence-completeness.json"
        evidence_completeness.write_completeness_report(
            comp_report,
            BENCH_DIR / "evidence" / "EVIDENCE_COMPLETENESS_REPORT.md",
            comp_json_path,
        )

        diff_report_path = BENCH_DIR / "COMPONENT_DIFF_REPORT.json"
        component_visual_diff.write_component_diff_report(screen_results, diff_report_path)

        # Strict fidelity & i18n checks
        index_html = (RECON_DIR / "index.html").read_text(encoding="utf-8")
        strict_res = strict_fidelity.validate_strict_fidelity_html(index_html, mode="strict")
        i18n_errs = check_i18n.check(str(RECON_DIR / "src" / "locales"), "en")
        i18n_status = "PASS" if (not i18n_errs and strict_res["status"] == "PASS") else "FAIL"

        vf_gate = component_visual_diff.evaluate_visual_functional_gate(
            required_pairs=[(p, s) for p, _, _, s, _ in states],
            screen_results=screen_results,
            e2e_results=e2e_results,
            i18n_status=i18n_status,
        )
        vf_gate["strictFidelity"] = strict_res
        vf_gate["i18nErrors"] = i18n_errs
        vf_gate["e2eResults"] = e2e_results
        vf_gate_path = BENCH_DIR / "evidence" / "visual-functional-gate.json"
        vf_gate_path.write_text(json.dumps(vf_gate, indent=2), encoding="utf-8")

        # Generate REPAIR_TASKS.json via visual_repair_loop.py
        repair_tasks_path = BENCH_DIR / "REPAIR_TASKS.json"
        subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "visual_repair_loop.py"),
                "--orig-evidence",
                str(orig_ev_path),
                "--recon-evidence",
                str(recon_ev_path),
                "--diff-report",
                str(diff_report_path),
                "--out",
                str(repair_tasks_path),
            ],
            check=True,
        )

        # Aggregate final gate
        final_gate = component_visual_diff.aggregate_final_gate(
            visual_functional_gate_path=vf_gate_path,
            completeness_path=comp_json_path,
            asset_manifest_path=BENCH_DIR / "ASSET_MANIFEST.json",
            axe_report_path=None,
            lighthouse_manifest_path=None,
            security_gate_path=None,
        )
        final_gate["visualFunctionalGate"] = vf_gate
        (BENCH_DIR / "quality-gate.json").write_text(json.dumps(final_gate, indent=2), encoding="utf-8")

        print(json.dumps({
            "screens": [
                {
                    "profile": r["profile"],
                    "state": r["state"],
                    "status": r["status"],
                    "meanNormalizedDiff": r.get("meanNormalizedDiff"),
                    "pixelMismatchRatio": r.get("pixelMismatchRatio"),
                    "ssim": r.get("ssim"),
                }
                for r in screen_results
            ],
            "e2e": e2e_results,
            "strictFidelity": strict_res["status"],
            "i18n": "PASS" if not i18n_errs else "FAIL",
            "visualFunctionalGate": vf_gate["overallStatus"],
            "finalGate": final_gate["overallStatus"],
        }, indent=2))
        return 0 if vf_gate["overallStatus"] == "PASS" else 1
    finally:
        srv.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
