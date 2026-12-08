#!/usr/bin/env python3
"""DeepCloner Independent Evidence-Only Website Reconstruction Benchmark.

Strictly separated from `benchmark/run_benchmarks.py` (synthetic component checks):
1. Serves a hand-authored static reference fixture (`benchmark/independent_fixtures/portal/`)
   over HTTP on `ref_port`.
2. Collects ONLY authorized HTTP discovery, Playwright DOM/computed styles, Mode A design
   tokens, and zero-execution Babel AST JS facts into a `DeepClonerStore` evidence bundle.
3. Passes ONLY that sanitized JSON evidence bundle to an independent reconstructor
   (`reconstruct_site_from_evidence`) with zero shared HTML/CSS generator code.
4. Serves reconstructed output on `recon_port` and measures genuine Playwright route navigation,
   real interactive controls (exposing any unrecovered client JS behavior honestly under
   `missingFunctionality` rather than faking PASS), real visual diff (`diff.png`), and a11y.
"""
from __future__ import annotations

import functools
import html as html_lib
import http.server
import json
import socketserver
import sys
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import a11y_perf_intel  # noqa: E402
import component_visual_diff  # noqa: E402
import design_intel  # noqa: E402
import discovery_engine  # noqa: E402
import equivalence_verifier  # noqa: E402
import js_ast_engine  # noqa: E402
from deepcloner_core import DeepClonerStore  # noqa: E402


class _Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def _start_static_dir_server(directory: Path) -> tuple[_Server, int]:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    # Suppress HTTP request logging noise during benchmark tests
    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, directory=str(directory), **kwargs)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    srv = _Server(("127.0.0.1", 0), QuietHandler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, int(srv.server_port)


def collect_authorized_evidence(ref_url: str, store: DeepClonerStore, session_id: str, pw: Any) -> dict[str, Any]:
    """Capture ONLY authorized runtime HTTP, DOM/styles, design tokens, and static JS AST."""
    from urllib.parse import urlsplit
    parsed_ref = urlsplit(ref_url)
    base_origin = f"{parsed_ref.scheme}://{parsed_ref.netloc}"
    disc = discovery_engine.discover_website(
        ref_url,
        budget=discovery_engine.CrawlBudget(max_pages=10, max_depth=2),
        allowed_origins={base_origin},
    )
    route_paths = sorted({p["path"] for p in disc["pageInventory"]["pages"] if p.get("httpStatus") == 200})

    browser = pw.chromium.launch(headless=True)
    captured_pages: list[dict[str, Any]] = []
    js_files: list[dict[str, str]] = []
    seen_scripts: set[str] = set()
    ref_screenshots: dict[str, Path] = {}
    art_dir = store.base_dir / "artifacts"
    art_dir.mkdir(parents=True, exist_ok=True)

    try:
        ctx = browser.new_context(viewport={"width": 1280, "height": 800})
        page = ctx.new_page()
        for rpath in route_paths:
            full_url = f"{base_origin}{rpath}"
            page.goto(full_url, wait_until="networkidle")
            slug = "home" if rpath in ("/", "/index.html") else rpath.strip("/").replace(".", "_").replace("/", "_")
            shot = art_dir / f"ref_{slug}.png"
            page.screenshot(path=str(shot), full_page=False)
            ref_screenshots[rpath] = shot

            dom_snap = page.evaluate(
                """() => {
                    const csBody = getComputedStyle(document.body);
                    const hdr = document.querySelector('header');
                    const csHdr = hdr ? getComputedStyle(hdr) : null;
                    const btn = document.querySelector('button');
                    const csBtn = btn ? getComputedStyle(btn) : null;
                    const navLinks = [...document.querySelectorAll('nav a')].map(a => ({
                        text: a.textContent.trim(),
                        href: a.getAttribute('href') || '/'
                    }));
                    const headings = [...document.querySelectorAll('h1, h2')].map(h => ({
                        tag: h.tagName.toLowerCase(),
                        text: h.textContent.trim()
                    }));
                    const paragraphs = [...document.querySelectorAll('main > p')].map(p => ({
                        id: p.id || null,
                        hidden: Boolean(p.hidden),
                        text: p.textContent.trim()
                    }));
                    const buttons = [...document.querySelectorAll('button')].map(b => ({
                        id: b.id || null,
                        text: b.textContent.trim()
                    }));
                    const cards = [...document.querySelectorAll('.card')].map(c => ({
                        heading: c.querySelector('h2')?.textContent.trim() || '',
                        body: c.querySelector('p')?.textContent.trim() || ''
                    }));
                    const scripts = [...document.querySelectorAll('script[src]')].map(s => s.getAttribute('src'));
                    return {
                        title: document.title,
                        lang: document.documentElement.lang || 'en',
                        brandText: document.querySelector('.brand-name')?.textContent.trim() || '',
                        bodyStyle: {
                            fontFamily: csBody.fontFamily,
                            backgroundColor: csBody.backgroundColor,
                            color: csBody.color,
                        },
                        headerStyle: csHdr ? { backgroundColor: csHdr.backgroundColor, padding: csHdr.padding } : {},
                        buttonStyle: csBtn ? { backgroundColor: csBtn.backgroundColor, color: csBtn.color } : {},
                        navLinks,
                        headings,
                        paragraphs,
                        buttons,
                        cards,
                        scripts,
                    };
                }"""
            )
            captured_pages.append({"route": rpath, "url": full_url, "snapshot": dom_snap})
            for src in dom_snap.get("scripts") or []:
                if src and src not in seen_scripts and src.startswith("/"):
                    seen_scripts.add(src)
                    with urlopen(f"{base_origin}{src}", timeout=5) as resp:
                        js_files.append({"path": src.lstrip("/"), "content": resp.read().decode("utf-8", errors="replace")})
        ctx.close()
    finally:
        browser.close()

    # Build Mode A design tokens using captured computed styles
    design_records = [
        {
            "url": p["url"],
            "route": p["route"],
            "device": "desktop-chromium",
            "computedStyles": {"body": p["snapshot"]["bodyStyle"]},
            "domTree": [
                {"nodeId": "n_root", "parentId": None, "tag": "header", "style": {"box": {"x": 0, "y": 0, "w": 1280, "h": 60}, "fontFamily": p["snapshot"]["bodyStyle"]["fontFamily"], **p["snapshot"]["headerStyle"]}},
                {"nodeId": "n_btn", "parentId": "n_root", "tag": "button", "style": {"box": {"x": 0, "y": 100, "w": 140, "h": 44}, "fontFamily": p["snapshot"]["bodyStyle"]["fontFamily"], **p["snapshot"]["buttonStyle"]}},
            ],
        }
        for p in captured_pages
    ]
    design = design_intel.build_design_intelligence(mode=design_intel.MODE_FAITHFUL, records=design_records, site_name="IndependentPortal")
    js_ast = js_ast_engine.analyze_javascript_bundle(files=js_files) if js_files else None

    bundle = {
        "schema": "deepcloner-authorized-evidence-pack/v1",
        "collectedAt": datetime.now(timezone.utc).isoformat(),
        "discoveredRoutes": route_paths,
        "pages": captured_pages,
        "designTokens": design["tokens"],
        "jsAstSummary": js_ast["summary"] if js_ast else None,
        "jsEventsObserved": [ev for f in (js_ast or {}).get("files", []) for ev in f.get("events", [])],
        "referenceScreenshots": {k: str(v) for k, v in ref_screenshots.items()},
    }
    ev = store.record_evidence(
        session_id,
        kind="independent_evidence_pack",
        source="playwright_runtime",
        target_ref=ref_url,
        summary=f"Authorized evidence pack ({len(captured_pages)} pages)",
        payload=bundle,
    )
    bundle["evidenceId"] = ev["evidenceId"]
    return bundle


def reconstruct_site_from_evidence(evidence_pack: dict[str, Any], out_dir: Path) -> Path:
    """Reconstruct HTML/CSS strictly from authorized JSON evidence (zero shared source templates)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    tokens = evidence_pack.get("designTokens") or {}
    light = (tokens.get("colors") or {}).get("light") or {}
    typo = tokens.get("typography") or {}
    comp_tokens = tokens.get("components") or {}

    bg = light.get("background") if light.get("background") not in (None, "UNKNOWN") else "#ffffff"
    fg = light.get("text") if light.get("text") not in (None, "UNKNOWN") else "#111827"
    font = typo.get("primaryFontFamily") if typo.get("primaryFontFamily") not in (None, "UNKNOWN") else "sans-serif"
    hdr_bg = (comp_tokens.get("header") or {}).get("backgroundColor") or "#f1f5f9"
    btn_bg = (comp_tokens.get("button") or {}).get("backgroundColor") or light.get("primaryAccent") or "#1d4ed8"

    css_text = "\n".join([
        "* { box-sizing: border-box; }",
        f"body {{ margin: 0; font-family: {font}; background: {bg}; color: {fg}; line-height: 1.5; }}",
        f".dc-header {{ display: flex; justify-content: space-between; align-items: center; padding: 18px 28px; background: {hdr_bg}; border-bottom: 1px solid #cbd5e1; }}",
        ".dc-nav a { margin-left: 16px; color: #1e40af; text-decoration: none; font-weight: 600; }",
        ".dc-main { max-width: 960px; margin: 0 auto; padding: 32px 24px; }",
        f".dc-btn {{ padding: 10px 18px; min-height: 44px; background: {btn_bg}; color: #ffffff; border: 0; border-radius: 6px; }}",
        ".dc-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 16px; margin-top: 24px; }",
        ".dc-card { padding: 16px; background: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px; }",
    ]) + "\n"
    (out_dir / "recon.css").write_text(css_text, encoding="utf-8")

    # Note: reconstructor builds ONLY what DOM/design tokens observed statically;
    # complex JS behaviors inside external bundles remain unimplemented unless traced & specified.
    for page in evidence_pack.get("pages") or []:
        rpath = page["route"]
        snap = page["snapshot"]
        rel_name = "index.html" if rpath in ("/", "/index.html") else rpath.lstrip("/")
        nav_html = "".join(
            f'<a href="{html_lib.escape(lk["href"])}">{html_lib.escape(lk["text"])}</a>'
            for lk in snap.get("navLinks") or []
        )
        main_h1 = next((h["text"] for h in snap.get("headings", []) if h["tag"] == "h1"), snap.get("title", ""))
        lead_p = next((p["text"] for p in snap.get("paragraphs", []) if not p.get("hidden")), "")
        btns_html = "".join(
            f'<button id="{html_lib.escape(b["id"] or "btn")}" class="dc-btn" type="button">{html_lib.escape(b["text"])}</button>'
            for b in snap.get("buttons") or []
        )
        cards_html = "".join(
            f'<article class="dc-card"><h2>{html_lib.escape(c["heading"])}</h2><p>{html_lib.escape(c["body"])}</p></article>'
            for c in snap.get("cards") or []
        )
        grid_block = f'<section class="dc-grid">{cards_html}</section>' if cards_html else ""
        doc = (
            f'<!doctype html><html lang="{html_lib.escape(snap.get("lang", "en"))}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{html_lib.escape(snap.get("title", ""))}</title>'
            f'<link rel="stylesheet" href="/recon.css"></head><body>'
            f'<header class="dc-header"><strong>{html_lib.escape(snap.get("brandText", ""))}</strong>'
            f'<nav class="dc-nav">{nav_html}</nav></header>'
            f'<main class="dc-main"><h1>{html_lib.escape(main_h1)}</h1><p>{html_lib.escape(lead_p)}</p>'
            f'<div>{btns_html}</div>{grid_block}</main></body></html>\n'
        )
        dest = out_dir / rel_name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(doc, encoding="utf-8")
    return out_dir


def run_independent_benchmark(out_dir: Path | None = None) -> dict[str, Any]:
    from playwright.sync_api import sync_playwright

    ref_dir = ROOT / "benchmark" / "independent_fixtures" / "portal"
    if not ref_dir.is_dir():
        raise FileNotFoundError(f"Missing independent reference fixture directory: {ref_dir}")

    results_root = Path(out_dir) if out_dir else (ROOT / "benchmark" / "results" / "independent")
    results_root.mkdir(parents=True, exist_ok=True)

    store = DeepClonerStore(results_root)
    recon_dir = results_root / "reconstructed_site"
    artifacts_dir = results_root / "artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    ref_srv, ref_port = _start_static_dir_server(ref_dir)
    ref_url = f"http://127.0.0.1:{ref_port}/index.html"
    recon_srv: _Server | None = None

    try:
        sid = store.create_session(ref_url, mode="full", fidelity="strict")["session_id"]
        with sync_playwright() as pw:
            evidence_pack = collect_authorized_evidence(ref_url, store, sid, pw)
            reconstruct_site_from_evidence(evidence_pack, recon_dir)

            recon_srv, recon_port = _start_static_dir_server(recon_dir)
            recon_url = f"http://127.0.0.1:{recon_port}/index.html"

            browser = pw.chromium.launch(headless=True)
            visual_results: list[dict[str, Any]] = []
            nav_checks: list[dict[str, Any]] = []
            interaction_checks: list[dict[str, Any]] = []
            missing_functionality: list[str] = []
            recon_routes_seen: list[str] = []
            try:
                ctx = browser.new_context(viewport={"width": 1280, "height": 800})
                page = ctx.new_page()

                # Check route reachability & visual diff for every discovered page
                for rpath in evidence_pack["discoveredRoutes"]:
                    full_recon = f"http://127.0.0.1:{recon_port}{rpath}"
                    resp = page.goto(full_recon, wait_until="networkidle")
                    if resp and resp.status == 200:
                        recon_routes_seen.append(rpath)
                    slug = "home" if rpath in ("/", "/index.html") else rpath.strip("/").replace(".", "_").replace("/", "_")
                    recon_shot = artifacts_dir / f"recon_{slug}.png"
                    diff_shot = artifacts_dir / f"diff_{slug}.png"
                    page.screenshot(path=str(recon_shot), full_page=False)
                    orig_shot = Path(evidence_pack["referenceScreenshots"][rpath])
                    vdiff = component_visual_diff.compare_screen_pair(
                        profile_id="desktop-chromium",
                        actual_engine="chromium",
                        state=slug,
                        original_path=orig_shot,
                        reconstructed_path=recon_shot,
                        diff_path=diff_shot,
                        dpr=1.0,
                    )
                    visual_results.append({"route": rpath, "diffPath": str(diff_shot), **vdiff})

                # Real navigation click check from Home -> Catalog
                page.goto(recon_url, wait_until="networkidle")
                page.click("a[href='/catalog.html']")
                page.wait_for_load_state("domcontentloaded")
                nav_ok = "/catalog.html" in page.url
                nav_checks.append({"flow": "nav:/index.html->/catalog.html", "passed": nav_ok})

                # Test interactive controls honestly on Ref vs Recon
                ref_page = ctx.new_page()
                ref_page.goto(f"http://127.0.0.1:{ref_port}/index.html", wait_until="networkidle")
                ref_page.click("#toggle-summary")
                ref_note_visible = not ref_page.locator("#audit-note").is_hidden()

                page.goto(f"http://127.0.0.1:{recon_port}/index.html", wait_until="networkidle")
                recon_has_btn = page.locator("#toggle-summary").count() > 0
                if recon_has_btn:
                    page.click("#toggle-summary")
                recon_note_visible = page.locator("#audit-note").count() > 0 and not page.locator("#audit-note").is_hidden()
                toggle_equiv = ref_note_visible == recon_note_visible
                interaction_checks.append({"id": "toggle-summary", "refObserved": ref_note_visible, "reconObserved": recon_note_visible, "equivalent": toggle_equiv})
                if not toggle_equiv:
                    missing_functionality.append("home:#toggle-summary reveal behavior (#audit-note DOM state) not recovered from static evidence alone")

                ref_page.goto(f"http://127.0.0.1:{ref_port}/catalog.html", wait_until="networkidle")
                ref_page.click("#calc-quote")
                ref_quote = ref_page.locator("#quote-out").inner_text()

                page.goto(f"http://127.0.0.1:{recon_port}/catalog.html", wait_until="networkidle")
                if page.locator("#calc-quote").count() > 0:
                    page.click("#calc-quote")
                recon_quote = page.locator("#quote-out").inner_text() if page.locator("#quote-out").count() > 0 else ""
                quote_equiv = (recon_quote == ref_quote)
                interaction_checks.append({"id": "calc-quote", "refObserved": ref_quote, "reconObserved": recon_quote, "equivalent": quote_equiv})
                if not quote_equiv:
                    missing_functionality.append("catalog:#calc-quote dynamic client calculation not recovered from static DOM/CSS alone")

                ref_page.close()
                ctx.close()
            finally:
                browser.close()

        a11y = a11y_perf_intel.analyze_accessibility(html=(recon_dir / "index.html").read_text(encoding="utf-8"))
        equiv = equivalence_verifier.verify_functional_equivalence(
            {"routes": evidence_pack["discoveredRoutes"], "interactions": [{"kind": "click", "target": "a[href='/catalog.html']"}, {"kind": "click", "target": "#toggle-summary"}, {"kind": "click", "target": "#calc-quote"}]},
            {"routes": recon_routes_seen, "interactions": ([{"kind": "click", "target": "a[href='/catalog.html']"}] if all(c["passed"] for c in nav_checks) else []) + ([{"kind": "click", "target": "#toggle-summary"}] if interaction_checks[0]["equivalent"] else []) + ([{"kind": "click", "target": "#calc-quote"}] if interaction_checks[1]["equivalent"] else [])},
        )
        passed_interactions = sum(1 for c in interaction_checks if c["equivalent"]) + sum(1 for n in nav_checks if n["passed"])
        total_interactions = len(interaction_checks) + len(nav_checks)

        def _rel_or_str(p: Path) -> str:
            try:
                return p.resolve().relative_to(ROOT.resolve()).as_posix()
            except ValueError:
                return str(p)

        report = {
            "schema": "deepcloner-independent-benchmark/v1",
            "benchmarkKind": "independent_evidence_only_reconstruction",
            "sourceIsolated": True,
            "generatedAt": datetime.now(timezone.utc).isoformat(),
            "referenceFixture": "benchmark/independent_fixtures/portal/",
            "evidenceId": evidence_pack["evidenceId"],
            "jsAstParserEngine": (evidence_pack.get("jsAstSummary") or {}),
            "routeCoverage": {
                "discovered": evidence_pack["discoveredRoutes"],
                "reconstructed": recon_routes_seen,
                "ratio": round(len(recon_routes_seen) / max(1, len(evidence_pack["discoveredRoutes"])), 4),
            },
            "visualAccuracy": [{**v, "diffPath": _rel_or_str(Path(v["diffPath"]))} for v in visual_results],
            "functionalEquivalence": {
                "status": equiv["status"],
                "navigationChecks": nav_checks,
                "interactionChecks": interaction_checks,
                "passedChecks": passed_interactions,
                "totalChecks": total_interactions,
                "missingFunctionality": missing_functionality,
            },
            "accessibilityStatus": a11y["status"],
            "artifacts": {
                "evidenceDb": _rel_or_str(store.db_path),
                "reconstructedDir": _rel_or_str(recon_dir),
                "visualDiffs": [_rel_or_str(Path(v["diffPath"])) for v in visual_results],
            },
        }
        (results_root / "independent-benchmark-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return report
    finally:
        ref_srv.shutdown()
        ref_srv.server_close()
        if recon_srv is not None:
            recon_srv.shutdown()
            recon_srv.server_close()


def main() -> int:
    rep = run_independent_benchmark()
    print(json.dumps(rep, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
