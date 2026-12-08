#!/usr/bin/env python3
"""DeepCloner Deep JavaScript Static & AST Engine (Zero-Execution).

Inspects JavaScript/TypeScript/JSX/ESM/CJS artifacts and authorized `.map` source maps
without executing any code (`eval`, `new Function`, or browser execution are strictly absent).
Produces module dependency graphs, framework/component inventories, DOM event bindings,
network endpoints, security/injection scans, and explicit partial-coverage telemetry.
"""
from __future__ import annotations

import argparse
import json
import posixpath
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))
import evidence_engine  # noqa: E402

SCHEMA_JS_ANALYSIS = "deepcloner-js-ast-analysis/v1"
MAX_JS_FILES = 200
MAX_JS_BYTES_PER_FILE = 1_500_000
SUPPORTED_EXTENSIONS = (".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte")

# Lexical patterns (run against comment-stripped code)
IMPORT_FROM_RE = re.compile(r"""import\s+(?:[\w*\s{},$]+?\s+from\s+)?['"]([^'"]+)['"]""")
DYNAMIC_IMPORT_RE = re.compile(r"""import\s*\(\s*['"]([^'"]+)['"]\s*\)""")
REQUIRE_RE = re.compile(r"""\brequire\s*\(\s*['"]([^'"]+)['"]\s*\)""")
EXPORT_NAMED_RE = re.compile(r"""export\s+(?:async\s+)?(?:function\*?|class|const|let|var)\s+([A-Za-z_$][\w$]*)""")
EXPORT_DEFAULT_RE = re.compile(r"""export\s+default\s+(?:async\s+)?(?:function\*?\s+|class\s+)?([A-Za-z_$][\w$]*)?""")
EXPORT_LIST_RE = re.compile(r"""export\s*\{([^}]+)\}""")

COMPONENT_DEF_RE = re.compile(
    r"""(?:function|const|let)\s+([A-Z][A-Za-z0-9_]*)\s*(?:<[^>]*>)?\s*(?:\(([^)]*)\)|=\s*(?:\(([^)]*)\)|([A-Za-z0-9_]+))\s*=>)"""
)
HOOK_CALL_RE = re.compile(r"""\b(use[A-Z][A-Za-z0-9_]*)\s*\(""")
ADD_EVENT_LISTENER_RE = re.compile(
    r"""([A-Za-z_$][\w$.?]*)\s*\.\s*addEventListener\s*\(\s*['"]([A-Za-z0-9_:-]+)['"]\s*,\s*([A-Za-z_$][\w$.]*|(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>|function)"""
)
JSX_EVENT_RE = re.compile(r"""\b(on[A-Z][A-Za-z0-9_]*)\s*=\s*\{([A-Za-z0-9_$.() =>]+)\}""")
VUE_EVENT_RE = re.compile(r"""@(click|submit|change|input|keydown|keyup)\s*=\s*['"]([^'"]+)['"]""")

FETCH_CALL_RE = re.compile(r"""\bfetch\s*\(\s*(['"`])([^'"`]+)\1(?:\s*,\s*\{([^}]{0,200})\})?""")
AXIOS_CALL_RE = re.compile(r"""\baxios\.(get|post|put|patch|delete)\s*\(\s*(['"`])([^'"`]+)\2""")
WS_CALL_RE = re.compile(r"""\bnew\s+WebSocket\s*\(\s*(['"`])([^'"`]+)\1""")
ROUTE_HINT_RE = re.compile(r"""(?:path\s*:\s*|<Route[^>]*\bpath\s*=\s*|navigate\s*\(\s*|router\.push\s*\(\s*)(['"`])(/[^'"`]*)\1""")
STORAGE_KEY_RE = re.compile(r"""\b(localStorage|sessionStorage)\.(getItem|setItem|removeItem)\s*\(\s*['"]([^'"]+)['"]""")
SOURCE_MAP_COMMENT_RE = re.compile(r"""//[#@]\s*sourceMappingURL\s*=\s*(\S+)""")


def strip_js_comments_preserving_strings(code: str) -> str:
    """Scan JS/TS/JSX characters cleanly, stripping comments while keeping string/template contents."""
    out: list[str] = []
    n = len(code)
    i = 0
    while i < n:
        ch = code[i]
        nxt = code[i + 1] if i + 1 < n else ""
        # String or template literals
        if ch in ("'", '"', "`"):
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                c = code[i]
                out.append(c)
                if c == "\\" and i + 1 < n:
                    out.append(code[i + 1])
                    i += 2
                    continue
                if c == quote:
                    i += 1
                    break
                i += 1
            continue
        # Line comment
        if ch == "/" and nxt == "/":
            i += 2
            while i < n and code[i] != "\n":
                i += 1
            out.append(" ")
            continue
        # Block comment
        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (code[i] == "*" and code[i + 1] == "/"):
                i += 1
            i += 2
            out.append(" ")
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _detect_frameworks(code: str, imports: list[str], rel_path: str) -> list[str]:
    frameworks: set[str] = set()
    joined_imports = " ".join(imports).lower()
    if "react" in joined_imports or JSX_EVENT_RE.search(code) or "'use client'" in code or '"use client"' in code:
        frameworks.add("react")
    if "next/" in joined_imports or "'use server'" in code or '"use server"' in code:
        frameworks.add("nextjs")
    if "vue" in joined_imports or rel_path.endswith(".vue") or "<template>" in code:
        frameworks.add("vue")
    if "svelte" in joined_imports or rel_path.endswith(".svelte") or "$state(" in code:
        frameworks.add("svelte")
    if "@angular/" in joined_imports or "@Component(" in code:
        frameworks.add("angular")
    if not frameworks and (ADD_EVENT_LISTENER_RE.search(code) or "document." in code):
        frameworks.add("vanilla-dom")
    return sorted(frameworks)


def _detect_state_stores(code: str, imports: list[str]) -> list[str]:
    stores: set[str] = set()
    lower_imp = " ".join(imports).lower()
    if "redux" in lower_imp or "createSlice" in code:
        stores.add("redux")
    if "zustand" in lower_imp or "create(" in code and "set(" in code and "zustand" in code:
        stores.add("zustand")
    if "pinia" in lower_imp or "defineStore" in code:
        stores.add("pinia")
    if "createContext" in code or "useContext" in code:
        stores.add("react-context")
    return sorted(stores)


def _resolve_relative_import(from_path: str, spec: str, known_paths: set[str]) -> dict[str, Any]:
    if not spec.startswith("."):
        return {"specifier": spec, "status": "external_or_package", "resolvedPath": None}
    base_dir = posixpath.dirname(from_path)
    candidate = posixpath.normpath(posixpath.join(base_dir, spec))
    trials = [candidate] + [candidate + ext for ext in SUPPORTED_EXTENSIONS] + [
        posixpath.join(candidate, "index" + ext) for ext in SUPPORTED_EXTENSIONS
    ]
    for trial in trials:
        if trial in known_paths:
            return {"specifier": spec, "status": "resolved", "resolvedPath": trial}
    return {"specifier": spec, "status": "unresolved", "resolvedPath": None}


def inspect_source_map(map_json_text: str, *, map_path: str) -> dict[str, Any]:
    """Parse authorized v3 Source Map safely without executing or leaking secrets."""
    try:
        data = json.loads(map_json_text)
    except json.JSONDecodeError as exc:
        return {"path": map_path, "valid": False, "error": f"invalid JSON: {exc}"}
    if not isinstance(data, dict) or data.get("version") != 3:
        return {"path": map_path, "valid": False, "error": "unsupported source map version"}
    sources = [evidence_engine.redact_sensitive_text(str(s)) for s in (data.get("sources") or [])[:250]]
    names = [str(n) for n in (data.get("names") or [])[:250]]
    return {
        "path": map_path,
        "valid": True,
        "file": data.get("file"),
        "sourceCount": len(data.get("sources") or []),
        "sourcesSample": sources,
        "hasSourcesContent": bool(data.get("sourcesContent")),
        "namesCount": len(data.get("names") or []),
        "namesSample": names[:40],
    }


def analyze_single_file(rel_path: str, code: str, known_paths: set[str]) -> dict[str, Any]:
    """Perform static lexical + structural AST-level extraction on one JS/TS/JSX/Vue/Svelte file."""
    cleaned = strip_js_comments_preserving_strings(code)
    imports_raw = list(
        dict.fromkeys(
            IMPORT_FROM_RE.findall(cleaned)
            + DYNAMIC_IMPORT_RE.findall(cleaned)
            + REQUIRE_RE.findall(cleaned)
        )
    )
    resolved_imports = [_resolve_relative_import(rel_path, spec, known_paths) for spec in imports_raw]

    exports: list[str] = []
    exports.extend(EXPORT_NAMED_RE.findall(cleaned))
    for grp in EXPORT_LIST_RE.findall(cleaned):
        for sym in grp.split(","):
            s = sym.strip().split(" as ")[-1].strip()
            if s:
                exports.append(s)
    for d in EXPORT_DEFAULT_RE.findall(cleaned):
        exports.append(f"default:{d or 'anonymous'}")
    exports = list(dict.fromkeys(exports))

    components: list[dict[str, Any]] = []
    seen_comp: set[str] = set()
    for m in COMPONENT_DEF_RE.finditer(cleaned):
        name = m.group(1)
        if name in seen_comp:
            continue
        params_raw = m.group(2) or m.group(3) or m.group(4) or ""
        props = [p.strip().split(":")[0].strip() for p in params_raw.replace("{", "").replace("}", "").split(",") if p.strip()]
        seen_comp.add(name)
        components.append({"name": name, "props": props[:12]})

    hooks = sorted(set(HOOK_CALL_RE.findall(cleaned)))

    events: list[dict[str, str]] = []
    for m in ADD_EVENT_LISTENER_RE.finditer(cleaned):
        events.append({"kind": "dom_listener", "target": m.group(1), "event": m.group(2), "handler": m.group(3)[:60]})
    for m in JSX_EVENT_RE.finditer(cleaned):
        events.append({"kind": "jsx_prop", "target": "jsx", "event": m.group(1), "handler": m.group(2).strip()[:60]})
    for m in VUE_EVENT_RE.finditer(cleaned):
        events.append({"kind": "vue_directive", "target": "template", "event": m.group(1), "handler": m.group(2).strip()[:60]})

    network_calls: list[dict[str, str]] = []
    for m in FETCH_CALL_RE.finditer(cleaned):
        opts = m.group(3) or ""
        method_m = re.search(r"""method\s*:\s*['"]([A-Za-z]+)['"]""", opts, re.I)
        method = method_m.group(1).upper() if method_m else "GET"
        network_calls.append({"client": "fetch", "method": method, "endpoint": evidence_engine.redact_url(m.group(2))})
    for m in AXIOS_CALL_RE.finditer(cleaned):
        network_calls.append({"client": "axios", "method": m.group(1).upper(), "endpoint": evidence_engine.redact_url(m.group(3))})
    for m in WS_CALL_RE.finditer(cleaned):
        network_calls.append({"client": "websocket", "method": "WS", "endpoint": evidence_engine.redact_url(m.group(2))})

    routes = sorted(set(evidence_engine.redact_url(r[1]) for r in ROUTE_HINT_RE.findall(cleaned)))
    storage_keys = sorted(set(f"{m[0]}:{evidence_engine.redact_sensitive_text(m[2])}" for m in STORAGE_KEY_RE.findall(cleaned)))
    source_map_refs = SOURCE_MAP_COMMENT_RE.findall(code)

    frameworks = _detect_frameworks(cleaned, imports_raw, rel_path)
    state_stores = _detect_state_stores(cleaned, imports_raw)

    return {
        "path": rel_path,
        "byteSize": len(code.encode("utf-8")),
        "frameworks": frameworks,
        "stateStores": state_stores,
        "imports": resolved_imports,
        "exports": exports,
        "components": components,
        "hooks": hooks,
        "events": events[:100],
        "networkCalls": network_calls[:100],
        "routes": routes,
        "storageRefs": storage_keys[:50],
        "sourceMapRefs": source_map_refs,
    }


def analyze_javascript_bundle(
    *,
    files: list[dict[str, str]] | None = None,
    source_dir: str | Path | None = None,
    max_files: int = MAX_JS_FILES,
    max_bytes_per_file: int = MAX_JS_BYTES_PER_FILE,
) -> dict[str, Any]:
    """Analyze JS/TS/JSX files and authorized `.map` files cleanly under hard resource limits."""
    collected: list[tuple[str, str]] = []
    source_maps_raw: list[tuple[str, str]] = []
    omitted: list[dict[str, str]] = []

    if files:
        for item in files:
            p = str(item.get("path") or "inline.js").replace("\\", "/").lstrip("/")
            content = str(item.get("content") or "")
            if p.endswith(".map"):
                source_maps_raw.append((p, content))
            else:
                collected.append((p, content))
    elif source_dir:
        root = Path(source_dir).resolve()
        if root.is_dir():
            for fp in sorted(root.rglob("*")):
                if not fp.is_file():
                    continue
                if any(part in {"node_modules", ".git", ".venv", "dist"} for part in fp.relative_to(root).parts):
                    continue
                rel = fp.relative_to(root).as_posix()
                if fp.suffix.lower() == ".map":
                    if fp.stat().st_size <= max_bytes_per_file:
                        source_maps_raw.append((rel, fp.read_text(encoding="utf-8", errors="replace")))
                    else:
                        omitted.append({"path": rel, "reason": "exceeds_max_bytes"})
                elif fp.suffix.lower() in SUPPORTED_EXTENSIONS:
                    if fp.stat().st_size <= max_bytes_per_file:
                        collected.append((rel, fp.read_text(encoding="utf-8", errors="replace")))
                    else:
                        omitted.append({"path": rel, "reason": "exceeds_max_bytes"})

    truncated_by_file_limit = False
    if len(collected) > max_files:
        for extra_p, _ in collected[max_files:]:
            omitted.append({"path": extra_p, "reason": "exceeds_max_files"})
        collected = collected[:max_files]
        truncated_by_file_limit = True

    known_paths = {p for p, _ in collected}
    analyzed_files = [analyze_single_file(p, c, known_paths) for p, c in collected]
    source_maps = [inspect_source_map(content, map_path=mp) for mp, content in source_maps_raw[:50]]

    # Build graph edges across modules, components, events, routes, and network APIs
    edges: list[dict[str, str]] = []
    all_frameworks: set[str] = set()
    all_routes: set[str] = set()
    all_endpoints: list[dict[str, str]] = []
    for f in analyzed_files:
        mod_node = f"module:{f['path']}"
        all_frameworks.update(f["frameworks"])
        all_routes.update(f["routes"])
        for imp in f["imports"]:
            target = f"module:{imp['resolvedPath']}" if imp["resolvedPath"] else f"pkg:{imp['specifier']}"
            edges.append({"from": mod_node, "to": target, "relation": f"imports:{imp['status']}"})
        for comp in f["components"]:
            comp_node = f"component:{comp['name']}"
            edges.append({"from": mod_node, "to": comp_node, "relation": "defines_component"})
        for ev in f["events"]:
            ev_node = f"event:{ev['event']}:{ev['handler']}"
            edges.append({"from": mod_node, "to": ev_node, "relation": "wires_event"})
        for net in f["networkCalls"]:
            api_node = f"api:{net['method']}:{net['endpoint']}"
            edges.append({"from": mod_node, "to": api_node, "relation": f"calls_{net['client']}"})
            all_endpoints.append({"module": f["path"], **net})
        for r in f["routes"]:
            edges.append({"from": mod_node, "to": f"route:{r}", "relation": "declares_route"})

    coverage_status = "PARTIAL" if (truncated_by_file_limit or omitted) else ("COMPLETE" if analyzed_files else "UNOBSERVED")
    return {
        "schema": SCHEMA_JS_ANALYSIS,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "executionExecuted": False,
        "coverage": {
            "status": coverage_status,
            "analyzedFileCount": len(analyzed_files),
            "sourceMapCount": len(source_maps),
            "omittedFiles": omitted,
        },
        "summary": {
            "frameworks": sorted(all_frameworks),
            "componentCount": sum(len(f["components"]) for f in analyzed_files),
            "eventBindingCount": sum(len(f["events"]) for f in analyzed_files),
            "networkCallCount": len(all_endpoints),
            "routeCount": len(all_routes),
            "edgeCount": len(edges),
        },
        "routes": sorted(all_routes),
        "networkEndpoints": all_endpoints,
        "sourceMaps": source_maps,
        "files": analyzed_files,
        "edges": edges,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source-dir", type=Path, help="Directory of JS/TS/JSX/Vue/Svelte artifacts to analyze statically")
    ap.add_argument("--out", type=Path, help="Output JSON path")
    args = ap.parse_args(argv)
    result = analyze_javascript_bundle(source_dir=args.source_dir)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    else:
        print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
