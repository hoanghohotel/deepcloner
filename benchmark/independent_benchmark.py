#!/usr/bin/env python3
"""DeepCloner Independent Evidence-Only Website Reconstruction Benchmark (DC-002 / DC-008).

Strictly separated from `benchmark/run_benchmarks.py` (synthetic component checks):
- Evaluates 4 independent source-isolated reference apps (`portal`, `spa_tabs`,
  `multilingual_ssr`, `auth_guarded`) using ONLY authorized HTTP discovery,
  Playwright DOM/computed-style capture, Mode A design tokens, Babel AST JS analysis,
  and safe UI interaction DOM-delta recording.
- Tests Desktop + Mobile across Chromium, Firefox, and WebKit (marking unavailable engines
  NOT_TESTED honestly).
- Includes an explicit Negative Control verifying deliberately broken reconstructions FAIL.
- Fail-closed release mode (`--mode release`, default) exits nonzero (1) when ANY
  mandatory visual, functional, route-coverage, or accessibility criterion fails.
"""
from __future__ import annotations

import argparse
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
from urllib.parse import urlsplit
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

INDEPENDENT_APPS: tuple[dict[str, Any], ...] = (
    {"id": "portal", "kind": "enterprise_portal_interactive", "authProtectedPaths": []},
    {"id": "spa_tabs", "kind": "interactive_spa_workspace", "authProtectedPaths": []},
    {"id": "multilingual_ssr", "kind": "multilingual_rtl_ssr", "authProtectedPaths": []},
    {"id": "auth_guarded", "kind": "authenticated_boundary_app", "authProtectedPaths": ["/dashboard.html"]},
)


class _Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def _start_static_dir_server(directory: Path, *, forbidden_paths: set[str] | None = None) -> tuple[_Server, int]:
    blocked = set(forbidden_paths or ())

    class BoundedFixtureHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, directory=str(directory), **kwargs)

        def do_GET(self) -> None:  # noqa: N802
            req_path = self.path.split("?", 1)[0]
            if req_path in blocked:
                self.send_response(403)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"<!doctype html><html><body><h1>403 Authentication Required</h1></body></html>")
                return
            super().do_GET()

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    srv = _Server(("127.0.0.1", 0), BoundedFixtureHandler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, int(srv.server_port)


def _rel_or_str(p: Path) -> str:
    try:
        return p.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return str(p)


def collect_authorized_evidence(ref_url: str, store: DeepClonerStore, session_id: str, pw: Any, *, app_id: str) -> dict[str, Any]:
    """Capture ONLY authorized HTTP discovery, generic DOM/computed CSS layout, safe click deltas, and static JS AST."""
    parsed_ref = urlsplit(ref_url)
    base_origin = f"{parsed_ref.scheme}://{parsed_ref.netloc}"
    disc = discovery_engine.discover_website(
        ref_url,
        budget=discovery_engine.CrawlBudget(max_pages=10, max_depth=2),
        allowed_origins={base_origin},
    )
    pages_inv = disc["pageInventory"]["pages"]
    route_paths = sorted({p["path"] for p in pages_inv if p.get("httpStatus") == 200})
    blocked_routes = sorted({p["path"] for p in pages_inv if p.get("httpStatus") in (401, 403)})

    browser = pw.chromium.launch(headless=True)
    captured_pages: list[dict[str, Any]] = []
    js_files: list[dict[str, str]] = []
    seen_scripts: set[str] = set()
    ref_screenshots: dict[str, Path] = {}
    art_dir = store.base_dir / "artifacts" / app_id
    art_dir.mkdir(parents=True, exist_ok=True)

    try:
        dom_snap_mobile_cols: str | None = None
        ctx = browser.new_context(viewport={"width": 1280, "height": 800})
        page = ctx.new_page()
        for rpath in route_paths:
            full_url = f"{base_origin}{rpath}"
            page.set_viewport_size({"width": 412, "height": 915})
            page.goto(full_url, wait_until="networkidle")
            dom_snap_mobile_cols = page.evaluate(
                "() => { const g = document.querySelector('main section, main .feature-grid'); return g ? getComputedStyle(g).gridTemplateColumns : null; }"
            )
            page.set_viewport_size({"width": 1280, "height": 800})
            page.goto(full_url, wait_until="networkidle")
            slug = "home" if rpath in ("/", "/index.html") else rpath.strip("/").replace(".", "_").replace("/", "_")
            shot = art_dir / f"ref_{slug}_desktop_chromium.png"
            page.screenshot(path=str(shot), full_page=False)
            ref_screenshots[rpath] = shot

            dom_snap = page.evaluate(
                """() => {
                    const pickStyle = (el) => {
                        if (!el) return {};
                        const s = getComputedStyle(el);
                        return {
                            fontFamily: s.fontFamily,
                            fontSize: s.fontSize,
                            fontWeight: s.fontWeight,
                            lineHeight: s.lineHeight,
                            color: s.color,
                            backgroundColor: s.backgroundColor,
                            padding: s.padding,
                            margin: (s.marginLeft === s.marginRight && parseFloat(s.marginLeft) > 16)
                                ? `${s.marginTop} auto ${s.marginBottom}`
                                : s.margin,
                            marginTop: s.marginTop,
                            marginBottom: s.marginBottom,
                            marginRight: s.marginRight,
                            border: s.border,
                            borderBottom: s.borderBottom,
                            borderRadius: s.borderRadius,
                            gap: s.gap,
                            maxWidth: s.maxWidth,
                            display: s.display,
                            justifyContent: s.justifyContent,
                            alignItems: s.alignItems,
                            gridTemplateColumns: s.gridTemplateColumns,
                            whiteSpace: s.whiteSpace,
                        };
                    };
                    const mainEl = document.querySelector('main');
                    const navLinks = [...document.querySelectorAll('nav a')].map(a => ({
                        text: a.textContent.trim(),
                        href: a.getAttribute('href') || '/',
                        style: pickStyle(a),
                    }));
                    // Capture top-level structural elements inside <main> generically in DOM order
                    const mainBlocks = [];
                    if (mainEl) {
                        for (const child of mainEl.children) {
                            const tag = child.tagName.toLowerCase();
                            if (tag === 'section' || child.classList.contains('feature-grid')) {
                                const cards = [...child.children].map(c => ({
                                    heading: c.querySelector('h2,h3')?.textContent.trim() || '',
                                    headingStyle: pickStyle(c.querySelector('h2,h3')),
                                    body: c.querySelector('p')?.textContent.trim() || '',
                                    bodyStyle: pickStyle(c.querySelector('p')),
                                    style: pickStyle(c),
                                }));
                                mainBlocks.push({ kind: 'grid', style: pickStyle(child), cards });
                            } else if (child.classList.contains('action-bar')) {
                                const items = [...child.children].map(el => ({
                                    tag: el.tagName.toLowerCase(),
                                    id: el.id || null,
                                    type: el.getAttribute('type') || null,
                                    text: el.textContent.trim(),
                                    dataState: el.getAttribute('data-state'),
                                    hidden: Boolean(el.hidden),
                                    style: pickStyle(el),
                                }));
                                mainBlocks.push({ kind: 'action_bar', style: pickStyle(child), items });
                            } else if (child.classList.contains('inputs') || child.querySelector('input, select')) {
                                const controls = [...child.querySelectorAll('label, input, select')].map(el => {
                                    const t = el.tagName.toLowerCase();
                                    const obj = {
                                        tag: t,
                                        id: el.id || null,
                                        forAttr: el.getAttribute('for') || null,
                                        type: el.getAttribute('type') || null,
                                        value: el.value !== undefined ? String(el.value) : null,
                                        text: t === 'label' ? el.textContent.trim() : '',
                                        style: pickStyle(el),
                                    };
                                    if (t === 'select') {
                                        obj.options = [...el.options].map(o => ({ value: o.value, text: o.textContent.trim(), selected: Boolean(o.selected) }));
                                    }
                                    return obj;
                                });
                                mainBlocks.push({ kind: 'inputs_group', style: pickStyle(child), controls });
                            } else {
                                mainBlocks.push({
                                    kind: 'element',
                                    tag,
                                    id: child.id || null,
                                    hidden: Boolean(child.hidden),
                                    dataState: child.getAttribute('data-state'),
                                    text: child.textContent.trim(),
                                    style: pickStyle(child),
                                });
                            }
                        }
                    }
                    const scripts = [...document.querySelectorAll('script[src]')].map(s => s.getAttribute('src'));
                    return {
                        title: document.title,
                        lang: document.documentElement.lang || 'en',
                        dir: document.documentElement.dir || 'ltr',
                        brandText: document.querySelector('.brand-name')?.textContent.trim() || '',
                        brandStyle: pickStyle(document.querySelector('.brand-name')),
                        bodyStyle: pickStyle(document.body),
                        headerStyle: pickStyle(document.querySelector('header')),
                        mainStyle: pickStyle(mainEl),
                        navLinks,
                        mainBlocks,
                        hasParameterizedInputs: document.querySelectorAll('main input, main select, main textarea').length > 0,
                        scripts,
                    };
                }"""
            )
            dom_snap["mobileGridCols"] = dom_snap_mobile_cols

            # Generically probe up to 2 consecutive clicks per safe type="button" trigger to record repeatable/toggle sequences
            button_ids = page.evaluate(
                "() => [...document.querySelectorAll(\"main button[type='button'][id]\")].map(b => b.id)"
            )
            snapshot_expr = (
                "() => Object.fromEntries([...document.querySelectorAll('main [id]')]"
                ".map(el => [el.id, {hidden: Boolean(el.hidden), text: el.textContent.trim(), dataState: el.getAttribute('data-state')}]))"
            )
            transitions: list[dict[str, Any]] = []
            for btn_id in button_ids:
                page.goto(full_url, wait_until="networkidle")
                steps: list[list[dict[str, Any]]] = []
                prev_map = page.evaluate(snapshot_expr)
                for step_idx in range(2):
                    page.click(f"#{btn_id}")
                    cur_map = page.evaluate(snapshot_expr)
                    step_deltas = []
                    for tid, a_val in cur_map.items():
                        b_val = prev_map.get(tid)
                        if b_val is not None:
                            step_deltas.append({
                                "targetId": tid,
                                "afterHidden": a_val["hidden"],
                                "afterText": a_val["text"],
                                "afterDataState": a_val["dataState"],
                                "changedFromPrev": a_val != b_val,
                            })
                    # Retain only targets that changed on click 1 or click 2 in the sequence
                    steps.append(step_deltas)
                    prev_map = cur_map

                changed_ids = {d["targetId"] for st in steps for d in st if d["changedFromPrev"]}
                compact_steps = [
                    [{k: v for k, v in d.items() if k != "changedFromPrev"} for d in st if d["targetId"] in changed_ids]
                    for st in steps
                ]
                # Collapse second step if click 2 is identical to click 1 (idempotent vs toggle)
                is_toggle = len(compact_steps) == 2 and compact_steps[1] != compact_steps[0]
                if not is_toggle:
                    compact_steps = compact_steps[:1]
                transitions.append({
                    "triggerId": btn_id,
                    "mechanism": "RECORDED_UI_STATE_REPLAY",
                    "supportsRepeatToggle": is_toggle,
                    "steps": compact_steps,
                    "deltas": compact_steps[0] if compact_steps else [],
                })

            captured_pages.append({"route": rpath, "url": full_url, "snapshot": dom_snap, "transitions": transitions})
            for src in dom_snap.get("scripts") or []:
                if src and src not in seen_scripts and src.startswith("/"):
                    seen_scripts.add(src)
                    with urlopen(f"{base_origin}{src}", timeout=5) as resp:
                        js_files.append({"path": src.lstrip("/"), "content": resp.read().decode("utf-8", errors="replace")})
        ctx.close()
    finally:
        browser.close()

    design_records = [
        {
            "url": p["url"],
            "route": p["route"],
            "device": "desktop-chromium",
            "computedStyles": {"body": p["snapshot"]["bodyStyle"]},
            "domTree": [
                {"nodeId": "n_hdr", "parentId": None, "tag": "header", "style": {"box": {"x": 0, "y": 0, "w": 1280, "h": 60}, "fontFamily": p["snapshot"]["bodyStyle"].get("fontFamily", "sans-serif"), **p["snapshot"]["headerStyle"]}},
            ],
        }
        for p in captured_pages
    ]
    design = design_intel.build_design_intelligence(mode=design_intel.MODE_FAITHFUL, records=design_records, site_name=app_id)
    js_ast = js_ast_engine.analyze_javascript_bundle(files=js_files) if js_files else None

    bundle = {
        "schema": "deepcloner-authorized-evidence-pack/v2",
        "appId": app_id,
        "collectedAt": datetime.now(timezone.utc).isoformat(),
        "discoveredRoutes": route_paths,
        "blockedRoutes": blocked_routes,
        "pages": captured_pages,
        "designTokens": design["tokens"],
        "jsAstSummary": js_ast["summary"] if js_ast else None,
        "jsParserEngine": js_ast["parserEngine"] if js_ast else None,
        "referenceScreenshots": {k: str(v) for k, v in ref_screenshots.items()},
    }
    ev = store.record_evidence(
        session_id,
        kind="independent_evidence_pack",
        source="playwright_runtime",
        target_ref=ref_url,
        summary=f"Authorized evidence pack for {app_id} ({len(captured_pages)} public, {len(blocked_routes)} blocked)",
        payload=bundle,
    )
    bundle["evidenceId"] = ev["evidenceId"]
    return bundle


def _css_props(st: dict[str, Any], keys: tuple[str, ...]) -> str:
    camel_to_kebab = {
        "fontFamily": "font-family",
        "fontSize": "font-size",
        "fontWeight": "font-weight",
        "lineHeight": "line-height",
        "color": "color",
        "backgroundColor": "background-color",
        "padding": "padding",
        "margin": "margin",
        "marginTop": "margin-top",
        "marginBottom": "margin-bottom",
        "marginRight": "margin-right",
        "border": "border",
        "borderBottom": "border-bottom",
        "borderRadius": "border-radius",
        "gap": "gap",
        "maxWidth": "max-width",
        "display": "display",
        "justifyContent": "justify-content",
        "alignItems": "align-items",
        "gridTemplateColumns": "grid-template-columns",
        "whiteSpace": "white-space",
    }
    return "; ".join(f"{camel_to_kebab[k]}: {st[k]}" for k in keys if st.get(k) not in (None, "", "UNKNOWN"))


def reconstruct_site_from_evidence(evidence_pack: dict[str, Any], out_dir: Path, *, break_visual: bool = False) -> Path:
    """Generic website-agnostic reconstructor driven strictly by captured JSON evidence."""
    out_dir.mkdir(parents=True, exist_ok=True)
    pages = evidence_pack.get("pages") or []
    if not pages:
        return out_dir

    sample_snap = pages[0]["snapshot"]
    body_style = dict(sample_snap.get("bodyStyle") or {})
    if break_visual:
        body_style["backgroundColor"] = "#dc2626"
        body_style["color"] = "#fef08a"
    hdr_style = sample_snap.get("headerStyle") or {}
    brand_style = sample_snap.get("brandStyle") or {}
    main_style = sample_snap.get("mainStyle") or {}
    nav_links = sample_snap.get("navLinks") or []
    nav_style = nav_links[0].get("style") if nav_links else {}

    mobile_cols = sample_snap.get("mobileGridCols") or ""
    mobile_cols_count = len([x for x in mobile_cols.split() if x])
    grid_rule = ".dc-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 16px; margin-top: 20px; }"
    media_rule = "@media (max-width: 768px) { .dc-grid { grid-template-columns: 1fr; } }" if mobile_cols_count == 1 else ""

    css_rules = [
        "* { box-sizing: border-box; }",
        f"body {{ {_css_props(body_style, ('margin', 'fontFamily', 'backgroundColor', 'color', 'lineHeight'))}; }}",
        f".dc-header {{ {_css_props(hdr_style, ('display', 'justifyContent', 'alignItems', 'padding', 'backgroundColor', 'border', 'borderBottom'))}; }}",
        f".dc-brand {{ {_css_props(brand_style, ('fontSize', 'fontWeight', 'fontFamily', 'lineHeight'))}; }}",
        f".dc-nav a {{ text-decoration: none; {_css_props(nav_style or {}, ('color', 'fontWeight'))}; }}",
        f".dc-main {{ {_css_props(main_style, ('maxWidth', 'margin', 'padding'))}; }}",
        grid_rule,
        media_rule,
    ]
    (out_dir / "recon.css").write_text("\n".join(css_rules) + "\n", encoding="utf-8")

    # Write generic cyclic UI state-replay binder from recorded interaction deltas ONLY
    transitions_by_route = {
        p["route"]: p.get("transitions") or []
        for p in pages
    }
    binder_js = (
        "const ROUTE_TRANSITIONS = "
        + json.dumps(transitions_by_route)
        + ";\n"
        + "window.addEventListener('DOMContentLoaded', () => {\n"
        + "  const path = window.location.pathname || '/index.html';\n"
        + "  const list = ROUTE_TRANSITIONS[path] || ROUTE_TRANSITIONS['/index.html'] || [];\n"
        + "  for (const tr of list) {\n"
        + "    const btn = document.getElementById(tr.triggerId);\n"
        + "    if (!btn) continue;\n"
        + "    const steps = (tr.steps && tr.steps.length) ? tr.steps : [tr.deltas || []];\n"
        + "    let clickIdx = 0;\n"
        + "    btn.addEventListener('click', () => {\n"
        + "      const activeDeltas = steps[clickIdx % steps.length] || [];\n"
        + "      clickIdx += 1;\n"
        + "      for (const d of activeDeltas) {\n"
        + "        const target = document.getElementById(d.targetId);\n"
        + "        if (!target) continue;\n"
        + "        target.hidden = Boolean(d.afterHidden);\n"
        + "        if (d.afterText !== undefined && d.afterText !== null) target.textContent = d.afterText;\n"
        + "        if (d.afterDataState !== undefined && d.afterDataState !== null) target.setAttribute('data-state', d.afterDataState);\n"
        + "        else target.removeAttribute('data-state');\n"
        + "      }\n"
        + "    });\n"
        + "  }\n"
        + "});\n"
    )
    (out_dir / "recon-events.js").write_text(binder_js, encoding="utf-8")

    for page in pages:
        rpath = page["route"]
        snap = page["snapshot"]
        rel_name = "index.html" if rpath in ("/", "/index.html") else rpath.lstrip("/")
        nav_html = " ".join(
            f'<a href="{html_lib.escape(lk["href"])}" style="{html_lib.escape(_css_props(lk.get("style") or {}, ("color", "fontWeight", "margin")))}">{html_lib.escape(lk["text"])}</a>'
            for lk in snap.get("navLinks") or []
        )
        blocks_html: list[str] = []
        for blk in snap.get("mainBlocks") or []:
            kind = blk.get("kind")
            if kind == "element":
                tag = blk["tag"] if blk["tag"] in ("h1", "h2", "h3", "p", "div", "span") else "div"
                id_attr = f' id="{html_lib.escape(blk["id"])}"' if blk.get("id") else ""
                hid_attr = " hidden" if blk.get("hidden") else ""
                ds_attr = f' data-state="{html_lib.escape(str(blk["dataState"]))}"' if blk.get("dataState") is not None else ""
                st_str = _css_props(blk.get("style") or {}, ("fontSize", "fontWeight", "lineHeight", "margin", "marginTop", "marginBottom"))
                blocks_html.append(f'<{tag}{id_attr}{hid_attr}{ds_attr} style="{html_lib.escape(st_str)}">{html_lib.escape(blk.get("text", ""))}</{tag}>')
            elif kind == "action_bar":
                parts: list[str] = []
                for it in blk.get("items") or []:
                    tag = it["tag"] if it["tag"] in ("button", "span", "div") else "span"
                    id_attr = f' id="{html_lib.escape(it["id"])}"' if it.get("id") else ""
                    tp_attr = f' type="{html_lib.escape(it["type"])}"' if it.get("type") else ""
                    hid_attr = " hidden" if it.get("hidden") else ""
                    ds_attr = f' data-state="{html_lib.escape(str(it["dataState"]))}"' if it.get("dataState") is not None else ""
                    st_str = _css_props(it.get("style") or {}, ("padding", "backgroundColor", "color", "border", "borderRadius", "fontSize", "fontFamily", "lineHeight", "margin", "marginRight"))
                    parts.append(f'<{tag}{id_attr}{tp_attr}{hid_attr}{ds_attr} style="min-height:44px;{html_lib.escape(st_str)}">{html_lib.escape(it.get("text", ""))}</{tag}>')
                blocks_html.append(f'<div class="action-bar">{" ".join(parts)}</div>')
            elif kind == "inputs_group":
                c_parts: list[str] = []
                for ctrl in blk.get("controls") or []:
                    tag = ctrl["tag"]
                    id_attr = f' id="{html_lib.escape(ctrl["id"])}"' if ctrl.get("id") else ""
                    if tag == "label":
                        for_attr = f' for="{html_lib.escape(ctrl["forAttr"])}"' if ctrl.get("forAttr") else ""
                        c_parts.append(f'<label{for_attr}>{html_lib.escape(ctrl.get("text", ""))}</label>')
                    elif tag == "input":
                        tp = f' type="{html_lib.escape(ctrl.get("type") or "text")}"'
                        val = f' value="{html_lib.escape(ctrl.get("value") or "")}"'
                        c_parts.append(f'<input{id_attr}{tp}{val}>')
                    elif tag == "select":
                        opts = "".join(
                            f'<option value="{html_lib.escape(o["value"])}"{" selected" if o.get("selected") else ""}>{html_lib.escape(o["text"])}</option>'
                            for o in (ctrl.get("options") or [])
                        )
                        c_parts.append(f'<select{id_attr}>{opts}</select>')
                blocks_html.append(f'<div class="inputs">{" ".join(c_parts)}</div>')
            elif kind == "grid":
                cards_html: list[str] = []
                for c in blk.get("cards") or []:
                    cst = _css_props(c.get("style") or {}, ("padding", "backgroundColor", "border", "borderRadius"))
                    hst = _css_props(c.get("headingStyle") or {}, ("fontSize", "fontWeight", "lineHeight", "marginTop", "marginBottom"))
                    pst = _css_props(c.get("bodyStyle") or {}, ("fontSize", "lineHeight", "marginTop", "marginBottom"))
                    cards_html.append(
                        f'<article style="{html_lib.escape(cst)}"><h2 style="{html_lib.escape(hst)}">{html_lib.escape(c.get("heading", ""))}</h2>'
                        f'<p style="{html_lib.escape(pst)}">{html_lib.escape(c.get("body", ""))}</p></article>'
                    )
                gst = _css_props(blk.get("style") or {}, ("gap", "marginTop"))
                blocks_html.append(f'<section class="dc-grid" style="{html_lib.escape(gst)}">{"".join(cards_html)}</section>')

        doc = (
            f'<!doctype html><html lang="{html_lib.escape(snap.get("lang", "en"))}" dir="{html_lib.escape(snap.get("dir", "ltr"))}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{html_lib.escape(snap.get("title", ""))}</title>'
            f'<link rel="stylesheet" href="/recon.css"></head><body>'
            f'<header class="dc-header"><strong class="dc-brand">{html_lib.escape(snap.get("brandText", ""))}</strong>'
            f'<nav class="dc-nav">{nav_html}</nav></header>'
            f'<main class="dc-main">{"".join(blocks_html)}</main>'
            f'<script type="module" src="/recon-events.js"></script></body></html>\n'
        )
        dest = out_dir / rel_name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(doc, encoding="utf-8")
    return out_dir


def _evaluate_app(app_spec: dict[str, Any], pw: Any, store: DeepClonerStore, results_root: Path) -> dict[str, Any]:
    app_id = app_spec["id"]
    ref_dir = ROOT / "benchmark" / "independent_fixtures" / app_id
    if not ref_dir.is_dir():
        raise FileNotFoundError(f"Missing fixture dir: {ref_dir}")

    recon_dir = results_root / f"recon_{app_id}"
    art_dir = results_root / "artifacts" / app_id
    art_dir.mkdir(parents=True, exist_ok=True)

    forbidden = set(app_spec.get("authProtectedPaths") or [])
    ref_srv, ref_port = _start_static_dir_server(ref_dir, forbidden_paths=forbidden)
    ref_url = f"http://127.0.0.1:{ref_port}/index.html"
    recon_srv: _Server | None = None

    try:
        sid = store.create_session(ref_url, mode="full", fidelity="strict")["session_id"]
        evidence_pack = collect_authorized_evidence(ref_url, store, sid, pw, app_id=app_id)
        reconstruct_site_from_evidence(evidence_pack, recon_dir)

        recon_srv, recon_port = _start_static_dir_server(recon_dir)
        visual_results: list[dict[str, Any]] = []
        browser_matrix: dict[str, str] = {}
        interaction_checks: list[dict[str, Any]] = []
        nav_checks: list[dict[str, Any]] = []
        missing_functionality: list[str] = []
        recon_routes_seen: list[str] = []

        # Test Chromium desktop + mobile always; also test Firefox desktop and WebKit mobile when installed!
        profiles = [
            ("chromium", "desktop-chromium", {"width": 1280, "height": 800}),
            ("chromium", "android-phone", {"width": 412, "height": 915}),
            ("firefox", "desktop-firefox", {"width": 1280, "height": 800}),
            ("webkit", "iphone", {"width": 390, "height": 844}),
        ]

        for engine_name, prof_id, vp in profiles:
            try:
                br = getattr(pw, engine_name).launch(headless=True)
            except Exception:
                browser_matrix[prof_id] = "NOT_TESTED"
                continue
            try:
                ctx_ref = br.new_context(viewport=vp)
                ctx_rec = br.new_context(viewport=vp)
                p_ref = ctx_ref.new_page()
                p_rec = ctx_rec.new_page()
                all_prof_ok = True

                for rpath in evidence_pack["discoveredRoutes"]:
                    slug = "home" if rpath in ("/", "/index.html") else rpath.strip("/").replace(".", "_").replace("/", "_")
                    p_ref.goto(f"http://127.0.0.1:{ref_port}{rpath}", wait_until="networkidle")
                    resp = p_rec.goto(f"http://127.0.0.1:{recon_port}{rpath}", wait_until="networkidle")
                    if engine_name == "chromium" and prof_id == "desktop-chromium" and resp and resp.status == 200:
                        recon_routes_seen.append(rpath)

                    orig_shot = art_dir / f"ref_{slug}_{prof_id}.png"
                    recon_shot = art_dir / f"recon_{slug}_{prof_id}.png"
                    diff_shot = art_dir / f"diff_{slug}_{prof_id}.png"
                    p_ref.screenshot(path=str(orig_shot), full_page=False)
                    p_rec.screenshot(path=str(recon_shot), full_page=False)
                    vdiff = component_visual_diff.compare_screen_pair(
                        profile_id=prof_id,
                        actual_engine=engine_name,
                        state=slug,
                        original_path=orig_shot,
                        reconstructed_path=recon_shot,
                        diff_path=diff_shot,
                        dpr=1.0,
                    )
                    visual_results.append({"route": rpath, "diffPath": _rel_or_str(diff_shot), **vdiff})
                    if vdiff["status"] != "PASS":
                        all_prof_ok = False

                # Check nav + observed interaction state equivalence on desktop-chromium
                if prof_id == "desktop-chromium":
                    for page_rec in evidence_pack["pages"]:
                        rpath = page_rec["route"]
                        p_ref.goto(f"http://127.0.0.1:{ref_port}{rpath}", wait_until="networkidle")
                        p_rec.goto(f"http://127.0.0.1:{recon_port}{rpath}", wait_until="networkidle")
                        # Check links between public routes
                        for lk in page_rec["snapshot"].get("navLinks") or []:
                            href = lk["href"]
                            if href in evidence_pack["discoveredRoutes"] and href != rpath:
                                p_rec.goto(f"http://127.0.0.1:{recon_port}{rpath}", wait_until="networkidle")
                                p_rec.click(f"nav a[href='{href}']")
                                p_rec.wait_for_load_state("domcontentloaded")
                                nav_ok = href in p_rec.url
                                nav_checks.append({"flow": f"{rpath}->{href}", "passed": nav_ok})

                        for tr in page_rec.get("transitions") or []:
                            tid = tr["triggerId"]
                            p_ref.goto(f"http://127.0.0.1:{ref_port}{rpath}", wait_until="networkidle")
                            p_rec.goto(f"http://127.0.0.1:{recon_port}{rpath}", wait_until="networkidle")
                            target_ids = sorted({d["targetId"] for st in (tr.get("steps") or [tr.get("deltas") or []]) for d in st})
                            repeat_steps_ok: list[bool] = []
                            for step_num in range(1, 3):
                                p_ref.click(f"#{tid}")
                                p_rec.click(f"#{tid}")
                                step_ok = True
                                for target_id in target_ids:
                                    t_sel = f"#{target_id}"
                                    ref_txt = p_ref.locator(t_sel).inner_text()
                                    rec_txt = p_rec.locator(t_sel).inner_text() if p_rec.locator(t_sel).count() > 0 else ""
                                    ref_vis = not p_ref.locator(t_sel).is_hidden()
                                    rec_vis = p_rec.locator(t_sel).count() > 0 and not p_rec.locator(t_sel).is_hidden()
                                    ref_ds = p_ref.locator(t_sel).get_attribute("data-state")
                                    rec_ds = p_rec.locator(t_sel).get_attribute("data-state") if p_rec.locator(t_sel).count() > 0 else None
                                    if ref_txt != rec_txt or ref_vis != rec_vis or ref_ds != rec_ds:
                                        step_ok = False
                                repeat_steps_ok.append(step_ok)
                            equiv_ok = all(repeat_steps_ok)
                            interaction_checks.append({
                                "route": rpath,
                                "triggerId": tid,
                                "mechanism": tr.get("mechanism", "RECORDED_UI_STATE_REPLAY"),
                                "clicksVerified": len(repeat_steps_ok),
                                "perClickEquivalent": repeat_steps_ok,
                                "equivalent": equiv_ok,
                            })
                            if not equiv_ok:
                                missing_functionality.append(f"{rpath}:#{tid}")

                browser_matrix[prof_id] = "PASS" if all_prof_ok else "FAIL"
                ctx_ref.close()
                ctx_rec.close()
            finally:
                br.close()

        # Verify auth_guarded protected route boundary honestly stayed 403 / not bypassed
        if forbidden:
            for bp in forbidden:
                if bp not in evidence_pack["blockedRoutes"]:
                    missing_functionality.append(f"auth_boundary_not_detected:{bp}")

        has_js_logic = bool(interaction_checks) or bool(evidence_pack.get("jsParserEngine"))
        a11y = a11y_perf_intel.analyze_accessibility(html=(recon_dir / "index.html").read_text(encoding="utf-8"))
        visual_ok = bool(visual_results) and all(v["status"] == "PASS" for v in visual_results)
        nav_ok = all(n["passed"] for n in nav_checks) if nav_checks else True
        inter_ok = all(c["equivalent"] for c in interaction_checks) if interaction_checks else True
        route_ratio = round(len(recon_routes_seen) / max(1, len(evidence_pack["discoveredRoutes"])), 4)
        app_ok = visual_ok and nav_ok and inter_ok and route_ratio == 1.0 and a11y["status"] == "PASS" and not missing_functionality

        # Honest separation: recorded UI replay never masquerades as general business logic equivalence!
        ui_replay_status = "NOT_APPLICABLE" if not interaction_checks else ("PASS" if inter_ok else "FAIL")
        biz_logic_status = "UNSUPPORTED" if has_js_logic else "NOT_APPLICABLE_STATIC_SITE"
        func_status = ("REPLAY_ONLY" if has_js_logic else "PASS") if (nav_ok and inter_ok and not missing_functionality) else "FAIL"

        return {
            "appId": app_id,
            "kind": app_spec["kind"],
            "status": "PASS" if app_ok else "FAIL",
            "evidenceId": evidence_pack["evidenceId"],
            "jsParserEngine": evidence_pack.get("jsParserEngine"),
            "routeCoverage": {"discovered": evidence_pack["discoveredRoutes"], "blockedAuthRoutes": evidence_pack["blockedRoutes"], "reconstructed": recon_routes_seen, "ratio": route_ratio},
            "browserMatrix": browser_matrix,
            "visualAccuracy": visual_results,
            "uiStateReplay": {
                "status": ui_replay_status,
                "mechanism": "RECORDED_UI_STATE_REPLAY",
                "interactionChecks": interaction_checks,
            },
            "businessLogicReconstruction": {
                "status": biz_logic_status,
                "reason": (
                    "Interactive behavior uses recorded click-sequence replay only; general arbitrary client/server business logic is not synthesized."
                    if has_js_logic
                    else "Pure static/SSR HTML navigation app without client JS state calculations."
                ),
            },
            "functionalEquivalence": {
                "status": func_status,
                "behaviorClassification": "RECORDED_UI_STATE_REPLAY" if has_js_logic else "STATIC_NAVIGATION_ONLY",
                "navigationChecks": nav_checks,
                "interactionChecks": interaction_checks,
                "missingFunctionality": missing_functionality,
            },
            "accessibilityStatus": a11y["status"],
        }
    finally:
        ref_srv.shutdown()
        ref_srv.server_close()
        if recon_srv is not None:
            recon_srv.shutdown()
            recon_srv.server_close()


def _run_negative_control(pw: Any, store: DeepClonerStore, results_root: Path) -> dict[str, Any]:
    """Deliberately degrade a reconstructed site and confirm benchmark detects FAIL cleanly."""
    ref_dir = ROOT / "benchmark" / "independent_fixtures" / "portal"
    broken_dir = results_root / "negative_control_broken"
    art_dir = results_root / "artifacts" / "negative_control"
    art_dir.mkdir(parents=True, exist_ok=True)

    ref_srv, ref_port = _start_static_dir_server(ref_dir)
    broken_srv: _Server | None = None
    try:
        sid = store.create_session(f"http://127.0.0.1:{ref_port}/index.html")["session_id"]
        evidence_pack = collect_authorized_evidence(f"http://127.0.0.1:{ref_port}/index.html", store, sid, pw, app_id="neg_ctrl")
        reconstruct_site_from_evidence(evidence_pack, broken_dir, break_visual=True)
        broken_srv, broken_port = _start_static_dir_server(broken_dir)

        br = pw.chromium.launch(headless=True)
        try:
            ctx = br.new_context(viewport={"width": 1280, "height": 800})
            page = ctx.new_page()
            page.goto(f"http://127.0.0.1:{broken_port}/index.html", wait_until="networkidle")
            broken_shot = art_dir / "broken_home.png"
            diff_shot = art_dir / "diff_broken.png"
            page.screenshot(path=str(broken_shot), full_page=False)
            ctx.close()
        finally:
            br.close()

        orig_shot = Path(evidence_pack["referenceScreenshots"]["/index.html"])
        vdiff = component_visual_diff.compare_screen_pair(
            profile_id="desktop-chromium",
            actual_engine="chromium",
            state="negative_control",
            original_path=orig_shot,
            reconstructed_path=broken_shot,
            diff_path=diff_shot,
            dpr=1.0,
        )
        return {
            "negativeControlRejected": vdiff["status"] == "FAIL",
            "brokenVisualStatus": vdiff["status"],
            "brokenPixelMismatch": vdiff.get("pixelMismatchRatio"),
            "brokenSsim": vdiff.get("ssim"),
        }
    finally:
        ref_srv.shutdown()
        ref_srv.server_close()
        if broken_srv is not None:
            broken_srv.shutdown()
            broken_srv.server_close()


def _audit_unseen_dynamic_logic(pw: Any, store: DeepClonerStore, results_root: Path) -> dict[str, Any]:
    """Evaluate a previously unseen parameterized form/calculation/validation fixture and report unsupported logic honestly."""
    ref_dir = ROOT / "benchmark" / "independent_fixtures" / "unseen_invoice_calc"
    recon_dir = results_root / "recon_unseen_invoice_calc"
    ref_srv, ref_port = _start_static_dir_server(ref_dir)
    recon_srv: _Server | None = None
    try:
        ref_url = f"http://127.0.0.1:{ref_port}/index.html"
        sid = store.create_session(ref_url, mode="full", fidelity="strict")["session_id"]
        ev_pack = collect_authorized_evidence(ref_url, store, sid, pw, app_id="unseen_invoice_calc")
        reconstruct_site_from_evidence(ev_pack, recon_dir)
        recon_srv, recon_port = _start_static_dir_server(recon_dir)

        br = pw.chromium.launch(headless=True)
        try:
            ctx_ref = br.new_context(viewport={"width": 1280, "height": 800})
            ctx_rec = br.new_context(viewport={"width": 1280, "height": 800})
            p_ref = ctx_ref.new_page()
            p_rec = ctx_rec.new_page()

            # 1. Repeated recorded toggle (#toggle-tax click 1 -> click 2)
            p_ref.goto(ref_url, wait_until="networkidle")
            p_rec.goto(f"http://127.0.0.1:{recon_port}/index.html", wait_until="networkidle")
            toggle_steps: list[bool] = []
            for _ in range(2):
                p_ref.click("#toggle-tax")
                p_rec.click("#toggle-tax")
                toggle_steps.append(p_ref.locator("#tax-note").is_hidden() == p_rec.locator("#tax-note").is_hidden())
            repeated_toggle_passed = all(toggle_steps)

            # 2. Parameterized unseen valid input (qty=7, tier=enterprise) -> compare ref vs recon live DOM output
            for pg in (p_ref, p_rec):
                pg.goto(pg.url.split("?")[0], wait_until="networkidle")
                pg.fill("#qty", "7")
                pg.select_option("#tier", "enterprise")
                pg.click("#calc-submit")
            unseen_calc_equiv = p_ref.locator("#calc-total").inner_text().strip() == p_rec.locator("#calc-total").inner_text().strip()

            # 3. Client validation & error state (qty=0 invalid input) -> compare error visibility + text live
            for pg in (p_ref, p_rec):
                pg.goto(pg.url.split("?")[0], wait_until="networkidle")
                pg.fill("#qty", "0")
                pg.click("#calc-submit")
            ref_err_vis = not p_ref.locator("#calc-error").is_hidden()
            rec_err_vis = not p_rec.locator("#calc-error").is_hidden()
            validation_equiv = (ref_err_vis == rec_err_vis) and (
                p_ref.locator("#calc-error").inner_text().strip() == p_rec.locator("#calc-error").inner_text().strip()
            )
            ctx_ref.close()
            ctx_rec.close()
        finally:
            br.close()

        unsupported: list[str] = []
        if not unseen_calc_equiv:
            unsupported.append("parameterized_input_calculation")
        if not validation_equiv:
            unsupported.append("client_input_validation_error_states")

        return {
            "fixtureId": "unseen_invoice_calc",
            "behaviorClassification": "RECORDED_UI_STATE_REPLAY",
            "hasParameterizedInputs": bool(ev_pack["pages"][0]["snapshot"].get("hasParameterizedInputs")),
            "repeatedToggleReplay": {"passed": repeated_toggle_passed, "steps": toggle_steps},
            "unseenInputCalculationEquivalent": unseen_calc_equiv,
            "validationErrorStateEquivalent": validation_equiv,
            "dynamicBusinessLogicEquivalence": "PASS" if (unseen_calc_equiv and validation_equiv) else "UNSUPPORTED",
            "unsupportedCapabilities": unsupported,
            "honestUnsupportedReported": (not unseen_calc_equiv) and (not validation_equiv) and bool(unsupported),
        }
    finally:
        ref_srv.shutdown()
        ref_srv.server_close()
        if recon_srv is not None:
            recon_srv.shutdown()
            recon_srv.server_close()


def run_independent_benchmark(out_dir: Path | None = None, *, mode: str = "release") -> dict[str, Any]:
    from playwright.sync_api import sync_playwright

    results_root = Path(out_dir) if out_dir else (ROOT / "benchmark" / "results" / "independent")
    results_root.mkdir(parents=True, exist_ok=True)
    store = DeepClonerStore(results_root)

    with sync_playwright() as pw:
        app_results = [_evaluate_app(spec, pw, store, results_root) for spec in INDEPENDENT_APPS]
        neg_ctrl = _run_negative_control(pw, store, results_root)
        dynamic_audit = _audit_unseen_dynamic_logic(pw, store, results_root)

    all_apps_pass = all(r["status"] == "PASS" for r in app_results)
    overall_pass = (
        all_apps_pass
        and bool(neg_ctrl["negativeControlRejected"])
        and bool(dynamic_audit["repeatedToggleReplay"]["passed"])
        and bool(dynamic_audit["honestUnsupportedReported"])
    )

    report = {
        "schema": "deepcloner-independent-benchmark/v2",
        "benchmarkKind": "independent_evidence_only_reconstruction",
        "mode": mode,
        "releaseGateEligible": mode == "release",
        "sourceIsolated": True,
        "behaviorBoundary": "RECORDED_UI_STATE_REPLAY_ONLY (general client calculations & validation reported UNSUPPORTED honestly)",
        "generalBusinessLogicStatus": "UNSUPPORTED",
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "overallStatus": "PASS" if overall_pass else "FAIL",
        "appsEvaluated": len(app_results),
        "negativeControl": neg_ctrl,
        "dynamicLogicAudit": dynamic_audit,
        "apps": app_results,
        "artifacts": {
            "evidenceDb": _rel_or_str(store.db_path),
        },
    }
    (results_root / "independent-benchmark-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode", choices=("release", "diagnostic"), default="release")
    ap.add_argument("--out-dir", type=Path)
    args = ap.parse_args(argv)

    rep = run_independent_benchmark(out_dir=args.out_dir, mode=args.mode)
    print(json.dumps(rep, indent=2))
    if args.mode == "release" and rep["overallStatus"] != "PASS":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
