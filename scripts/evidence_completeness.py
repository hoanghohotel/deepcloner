"""Evidence Completeness Engine for DeepCloner Full Fidelity reconstruction."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REQUIRED_RECORD_FIELDS = (
    "route",
    "device",
    "browserEngine",
    "locale",
    "theme",
    "interactionState",
    "viewport",
    "domTree",
    "domHierarchy",
    "computedStyles",
    "stylesheets",
    "cssVariables",
    "boundingBoxes",
    "loadedFonts",
    "images",
    "svgs",
    "scrollPosition",
    "runtimeMetadata",
)

BROWSER_COLLECTOR_JS = r"""() => {
  const MAX_NODES = 350;
  const pickElStyle = (el) => {
    const cs = getComputedStyle(el);
    const rect = el.getBoundingClientRect();
    const before = getComputedStyle(el, '::before');
    const after = getComputedStyle(el, '::after');
    return {
      box: { x: Math.round(rect.x), y: Math.round(rect.y), width: Math.round(rect.width), height: Math.round(rect.height) },
      display: cs.display,
      position: cs.position,
      zIndex: cs.zIndex,
      flexDirection: cs.flexDirection,
      justifyContent: cs.justifyContent,
      alignItems: cs.alignItems,
      gridTemplateColumns: cs.gridTemplateColumns,
      gap: cs.gap,
      padding: cs.padding,
      margin: cs.margin,
      border: cs.border,
      borderRadius: cs.borderRadius,
      boxShadow: cs.boxShadow,
      backgroundColor: cs.backgroundColor,
      backgroundImage: cs.backgroundImage !== 'none' ? cs.backgroundImage : '',
      color: cs.color,
      fontFamily: cs.fontFamily,
      fontSize: cs.fontSize,
      fontWeight: cs.fontWeight,
      lineHeight: cs.lineHeight,
      letterSpacing: cs.letterSpacing,
      pseudoBefore: before && before.content !== 'none' ? before.content : '',
      pseudoAfter: after && after.content !== 'none' ? after.content : ''
    };
  };

  const domTree = [];
  const idMap = new WeakMap();
  let nextId = 1;
  const walk = (el, parentId) => {
    if (!el || domTree.length >= MAX_NODES) return;
    if (el.nodeType !== 1) return;
    const tag = el.tagName.toLowerCase();
    if (tag === 'script' || tag === 'style' || tag === 'noscript') return;
    const nodeId = `n${nextId++}`;
    idMap.set(el, nodeId);
    domTree.push({
      nodeId,
      parentId,
      tag,
      id: el.id || '',
      classes: typeof el.className === 'string' ? el.className.split(/\s+/).filter(Boolean).slice(0, 8) : [],
      dataTest: el.getAttribute('data-test') || '',
      style: pickElStyle(el)
    });
    for (const child of Array.from(el.children)) {
      if (domTree.length >= MAX_NODES) break;
      walk(child, nodeId);
    }
  };
  walk(document.body, null);

  const header = document.querySelector('header, .primary_header, .header_container');
  const mainEl = document.querySelector('main, #inventory_container, .login_wrapper');
  const footer = document.querySelector('footer, .footer');

  const cssVariables = {};
  const rootStyle = getComputedStyle(document.documentElement);
  for (let i = 0; i < rootStyle.length; i++) {
    const prop = rootStyle[i];
    if (prop.startsWith('--')) cssVariables[prop] = rootStyle.getPropertyValue(prop).trim();
  }

  const stylesheets = [];
  const mediaQueries = [];
  for (const sheet of Array.from(document.styleSheets || [])) {
    const info = { href: sheet.href || 'inline', rulesCount: 0, accessible: true };
    try {
      const rules = Array.from(sheet.cssRules || []);
      info.rulesCount = rules.length;
      for (const r of rules) {
        if (r.type === CSSRule.MEDIA_RULE && r.conditionText) mediaQueries.push(r.conditionText);
      }
    } catch {
      info.accessible = false;
    }
    stylesheets.push(info);
  }

  const loadedFonts = [];
  if (document.fonts) {
    for (const f of Array.from(document.fonts)) {
      if (f.status === 'loaded') loadedFonts.push({ family: f.family, weight: f.weight, style: f.style });
    }
  }

  const images = Array.from(document.querySelectorAll('img')).map((img) => ({
    src: img.getAttribute('src') || '',
    currentSrc: img.currentSrc || '',
    srcset: img.getAttribute('srcset') || '',
    alt: img.getAttribute('alt') || '',
    naturalWidth: img.naturalWidth,
    naturalHeight: img.naturalHeight,
    box: (() => { const r = img.getBoundingClientRect(); return { x: Math.round(r.x), y: Math.round(r.y), width: Math.round(r.width), height: Math.round(r.height) }; })()
  }));

  const svgs = Array.from(document.querySelectorAll('svg')).map((s) => ({
    width: s.getAttribute('width') || '',
    height: s.getAttribute('height') || '',
    viewBox: s.getAttribute('viewBox') || '',
    className: typeof s.className === 'string' ? s.className : (s.getAttribute('class') || '')
  }));

  const componentSelectors = {
    header: 'header, .primary_header, .header_container',
    navigation: 'nav, .bm-menu-wrap, .primary_header',
    loginForm: '.login-box, form',
    productCards: '.inventory_item',
    productDetail: '.inventory_details_container',
    shoppingCart: '.cart_contents_container',
    menuDrawer: '.bm-menu-wrap',
    checkoutForms: '.checkout_info_container, .checkout_summary_container',
    footer: 'footer, .footer'
  };
  const boundingBoxes = {};
  for (const [k, sel] of Object.entries(componentSelectors)) {
    const el = document.querySelector(sel);
    if (el) {
      const r = el.getBoundingClientRect();
      if (r.width > 0 && r.height > 0) {
        boundingBoxes[k] = { x: Math.round(r.x), y: Math.round(r.y), width: Math.round(r.width), height: Math.round(r.height) };
      }
    }
  }

  const domHierarchy = {
    totalElements: document.querySelectorAll('*').length,
    capturedNodes: domTree.length,
    title: document.title,
    lang: document.documentElement.getAttribute('lang') || '',
    dir: document.documentElement.getAttribute('dir') || 'ltr',
    headings: Array.from(document.querySelectorAll('h1,h2,h3,.title')).map((h) => h.textContent.trim()).filter(Boolean),
    buttons: Array.from(document.querySelectorAll('button, input[type="submit"]')).map((b) => (b.textContent || b.value || '').trim()).filter(Boolean)
  };

  return {
    url: location.pathname || '/',
    route: location.pathname || '/',
    domTree,
    domHierarchy,
    computedStyles: {
      body: pickElStyle(document.body),
      header: header ? pickElStyle(header) : null,
      main: mainEl ? pickElStyle(mainEl) : null,
      footer: footer ? pickElStyle(footer) : null
    },
    stylesheets,
    mediaQueries: Array.from(new Set(mediaQueries)),
    cssVariables,
    boundingBoxes,
    loadedFonts,
    images,
    svgs,
    scrollPosition: { x: Math.round(window.scrollX), y: Math.round(window.scrollY) },
    runtimeMetadata: {
      innerWidth: window.innerWidth,
      innerHeight: window.innerHeight,
      devicePixelRatio: window.devicePixelRatio,
      userAgent: navigator.userAgent
    }
  };
}"""


def validate_record_completeness(record: dict[str, Any]) -> list[str]:
    """Validate evidence coverage and correctness for a single state record."""
    missing: list[str] = []
    for field in REQUIRED_RECORD_FIELDS:
        if field not in record or record[field] is None:
            missing.append(field)
    if isinstance(record.get("domTree"), list):
        if len(record["domTree"]) == 0:
            missing.append("domTree.nonEmpty")
        else:
            sample = record["domTree"][0]
            if not sample.get("nodeId") or not isinstance(sample.get("style"), dict):
                missing.append("domTree.nodeStyle")
    if isinstance(record.get("domHierarchy"), dict):
        if int(record["domHierarchy"].get("totalElements", 0)) <= 0:
            missing.append("domHierarchy.totalElements")
    if isinstance(record.get("computedStyles"), dict):
        if not record["computedStyles"].get("body"):
            missing.append("computedStyles.body")
    return missing


def evaluate_completeness(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate completeness across all captured evidence records."""
    if not records:
        return {
            "schema": "deepcloner-evidence-completeness/v1",
            "status": "BLOCKED",
            "totalRecords": 0,
            "completeRecords": 0,
            "incompleteRecords": [],
            "reason": "No evidence records captured.",
        }

    incomplete: list[dict[str, Any]] = []
    for idx, rec in enumerate(records):
        missing = validate_record_completeness(rec)
        if missing:
            incomplete.append({
                "index": idx,
                "device": rec.get("device"),
                "route": rec.get("route"),
                "interactionState": rec.get("interactionState"),
                "missingFields": missing,
            })

    status = "PASS" if not incomplete else "BLOCKED"
    return {
        "schema": "deepcloner-evidence-completeness/v1",
        "status": status,
        "totalRecords": len(records),
        "completeRecords": len(records) - len(incomplete),
        "incompleteRecords": incomplete,
    }


def write_completeness_report(report: dict[str, Any], md_path: Path, json_path: Path | None = None) -> None:
    if json_path is not None:
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    lines = [
        "# Evidence Completeness Report",
        "",
        f"- **Status**: `{report['status']}`",
        f"- **Total Records**: {report['totalRecords']}",
        f"- **Complete Records**: {report['completeRecords']}",
        f"- **Incomplete Records**: {len(report['incompleteRecords'])}",
        "",
    ]
    if report["incompleteRecords"]:
        lines.append("## Missing Evidence")
        for item in report["incompleteRecords"]:
            lines.append(
                f"- `{item['device']}` `{item['route']}` (`{item['interactionState']}`): "
                f"missing {', '.join(item['missingFields'])}"
            )
    else:
        lines.append("All captured records satisfy required DOM tree, computed CSS, font, bounding-box, image, and runtime metadata checks.")
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
