#!/usr/bin/env python3
"""DeepCloner Deep JavaScript/TypeScript AST Engine (Zero-Execution).

Primary parser: real Babel AST (`@babel/parser` via Node subprocess worker `scripts/js_ast_babel_worker.mjs`).
Explicit fallback: pure-Python lexical scanner (`python_lexical_fallback`) used ONLY when Node or
`@babel/parser` is unavailable (never silently mislabeled as AST-backed).

Never executes downloaded/target JS/TS code (`@babel/parser.parse` builds inert syntax trees only).
Includes real v3 Source Map Base64-VLQ decoding, function identities, source locations (`loc`),
AST call graphs, Vue/Svelte SFC `<script>` extraction, dynamic imports, and symlink path checks.
"""
from __future__ import annotations

import argparse
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _SCRIPTS_DIR.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))
import evidence_engine  # noqa: E402
from deepcloner_core.errors import CancellationToken, DeepClonerError, run_cancellable_popen  # noqa: E402

SCHEMA_JS_ANALYSIS = "deepcloner-js-ast-analysis/v2"
MAX_JS_FILES = 200
MAX_JS_BYTES_PER_FILE = 1_500_000
MAX_WORKER_STDOUT_BYTES = 10 * 1024 * 1024
SUPPORTED_EXTENSIONS = (".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte")
BABEL_WORKER_PATH = _SCRIPTS_DIR / "js_ast_babel_worker.mjs"

_ENV_SECRET_RE = re.compile(
    r"(?i)(?:token|secret|password|passwd|api[_-]?key|auth|credential|session|cookie|private[_-]?key|aws_|github_|openai_|anthropic_)"
)

_B64_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
_B64_LOOKUP = {ch: idx for idx, ch in enumerate(_B64_CHARS)}

# Fallback lexical regexes (used strictly when Node/@babel/parser unavailable)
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


def _sanitized_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if not _ENV_SECRET_RE.search(k)}


def decode_vlq_mappings(mappings: str, sources: list[str], names: list[str], *, max_segments: int = 20000) -> list[dict[str, Any]]:
    """Decode v3 Source Map Base64-VLQ `mappings` into sorted generated->original segments."""
    segments: list[dict[str, Any]] = []
    if not mappings or not sources:
        return segments
    gen_line = 1
    prev_gen_col = 0
    prev_src_idx = 0
    prev_orig_line = 0
    prev_orig_col = 0
    prev_name_idx = 0

    for line_str in mappings.split(";"):
        prev_gen_col = 0
        if line_str:
            for seg in line_str.split(","):
                if not seg:
                    continue
                vals: list[int] = []
                idx = 0
                while idx < len(seg):
                    result = 0
                    shift = 0
                    while idx < len(seg):
                        ch = seg[idx]
                        idx += 1
                        digit = _B64_LOOKUP.get(ch)
                        if digit is None:
                            return segments
                        continuation = digit & 32
                        result += (digit & 31) << shift
                        shift += 5
                        if not continuation:
                            break
                    neg = (result & 1) == 1
                    val = -(result >> 1) if neg else (result >> 1)
                    vals.append(val)
                if not vals:
                    continue
                prev_gen_col += vals[0]
                if len(vals) >= 4:
                    prev_src_idx += vals[1]
                    prev_orig_line += vals[2]
                    prev_orig_col += vals[3]
                    name_str: str | None = None
                    if len(vals) >= 5:
                        prev_name_idx += vals[4]
                        if 0 <= prev_name_idx < len(names):
                            name_str = names[prev_name_idx]
                    src_str = sources[prev_src_idx] if 0 <= prev_src_idx < len(sources) else None
                    segments.append({
                        "genLine": gen_line,
                        "genColumn": prev_gen_col,
                        "source": src_str,
                        "origLine": prev_orig_line + 1,
                        "origColumn": prev_orig_col,
                        "name": name_str,
                    })
                    if len(segments) >= max_segments:
                        return segments
        gen_line += 1
    return segments


def resolve_source_map_position(decoded_segments: list[dict[str, Any]], gen_line: int, gen_col: int) -> dict[str, Any] | None:
    """Resolve generated `(line, column)` to the nearest preceding original source mapping."""
    best: dict[str, Any] | None = None
    for seg in decoded_segments:
        if seg["genLine"] == gen_line and seg["genColumn"] <= gen_col:
            best = seg
        elif seg["genLine"] > gen_line:
            break
    return best


def inspect_source_map(map_json_text: str, *, map_path: str) -> dict[str, Any]:
    """Parse authorized v3 Source Map safely with real Base64-VLQ coordinate decoding."""
    try:
        data = json.loads(map_json_text)
    except json.JSONDecodeError as exc:
        return {"path": map_path, "valid": False, "error": f"invalid JSON: {exc}"}
    if not isinstance(data, dict) or data.get("version") != 3:
        return {"path": map_path, "valid": False, "error": "unsupported source map version"}
    sources = [evidence_engine.redact_sensitive_text(str(s)) for s in (data.get("sources") or [])[:500]]
    names = [str(n) for n in (data.get("names") or [])[:1000]]
    raw_mappings = str(data.get("mappings") or "")
    decoded = decode_vlq_mappings(raw_mappings, sources, names)
    return {
        "path": map_path,
        "valid": True,
        "file": data.get("file"),
        "sourceCount": len(data.get("sources") or []),
        "sourcesSample": sources[:250],
        "hasSourcesContent": bool(data.get("sourcesContent")),
        "namesCount": len(data.get("names") or []),
        "namesSample": names[:40],
        "decodedSegmentCount": len(decoded),
        "decodedSample": decoded[:15],
        "_decodedSegments": decoded,
    }


def strip_js_comments_preserving_strings(code: str) -> str:
    """Scan JS/TS/JSX characters cleanly, stripping comments while keeping string literals."""
    out: list[str] = []
    n = len(code)
    i = 0
    while i < n:
        ch = code[i]
        nxt = code[i + 1] if i + 1 < n else ""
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
        if ch == "/" and nxt == "/":
            i += 2
            while i < n and code[i] != "\n":
                i += 1
            out.append(" ")
            continue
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


def _resolve_relative_import(from_path: str, spec: str, known_paths: set[str], *, kind: str = "import", loc: dict[str, Any] | None = None) -> dict[str, Any]:
    if not spec.startswith("."):
        return {"specifier": spec, "kind": kind, "status": "external_or_package", "resolvedPath": None, **({"loc": loc} if loc else {})}
    base_dir = posixpath.dirname(from_path)
    candidate = posixpath.normpath(posixpath.join(base_dir, spec))
    trials = [candidate] + [candidate + ext for ext in SUPPORTED_EXTENSIONS] + [
        posixpath.join(candidate, "index" + ext) for ext in SUPPORTED_EXTENSIONS
    ]
    for trial in trials:
        if trial in known_paths:
            return {"specifier": spec, "kind": kind, "status": "resolved", "resolvedPath": trial, **({"loc": loc} if loc else {})}
    return {"specifier": spec, "kind": kind, "status": "unresolved", "resolvedPath": None, **({"loc": loc} if loc else {})}


def _detect_frameworks_fallback(code: str, imports: list[str], rel_path: str) -> list[str]:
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


def _analyze_file_lexical_fallback(rel_path: str, code: str, known_paths: set[str]) -> dict[str, Any]:
    """Explicit fallback lexical analyzer when Node/@babel/parser is unavailable."""
    cleaned = strip_js_comments_preserving_strings(code)
    imports_raw: list[tuple[str, str]] = []
    seen_specs: set[tuple[str, str]] = set()
    for regex, kind in ((IMPORT_FROM_RE, "esm_import"), (DYNAMIC_IMPORT_RE, "dynamic_import"), (REQUIRE_RE, "commonjs_require")):
        for spec in regex.findall(cleaned):
            if (spec, kind) not in seen_specs:
                seen_specs.add((spec, kind))
                imports_raw.append((spec, kind))
    resolved_imports = [_resolve_relative_import(rel_path, sp, known_paths, kind=kd) for sp, kd in imports_raw]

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
    functions: list[dict[str, Any]] = []
    seen_comp: set[str] = set()
    for m in COMPONENT_DEF_RE.finditer(cleaned):
        name = m.group(1)
        if name in seen_comp:
            continue
        params_raw = m.group(2) or m.group(3) or m.group(4) or ""
        props = [p.strip().split(":")[0].strip() for p in params_raw.replace("{", "").replace("}", "").split(",") if p.strip()]
        seen_comp.add(name)
        line_no = cleaned[: m.start()].count("\n") + 1
        fn_id = f"fn:{rel_path}:{name}:{line_no}:0"
        functions.append({"functionId": fn_id, "name": name, "kind": "lexical_component_or_fn", "params": props[:12], "loc": {"startLine": line_no, "startColumn": 0}})
        components.append({"name": name, "functionId": fn_id, "props": props[:12]})

    hooks = sorted(set(HOOK_CALL_RE.findall(cleaned)))
    events: list[dict[str, Any]] = []
    for m in ADD_EVENT_LISTENER_RE.finditer(cleaned):
        events.append({"kind": "dom_listener", "target": m.group(1), "event": m.group(2), "handler": m.group(3)[:60], "loc": None})
    for m in JSX_EVENT_RE.finditer(cleaned):
        events.append({"kind": "jsx_prop", "target": "jsx", "event": m.group(1), "handler": m.group(2).strip()[:60], "loc": None})
    for m in VUE_EVENT_RE.finditer(cleaned):
        events.append({"kind": "vue_directive", "target": "template", "event": m.group(1), "handler": m.group(2).strip()[:60], "loc": None})

    network_calls: list[dict[str, Any]] = []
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
    return {
        "path": rel_path,
        "byteSize": len(code.encode("utf-8")),
        "parseOk": True,
        "astBacked": False,
        "parserEngine": "python_lexical_fallback",
        "frameworks": _detect_frameworks_fallback(cleaned, [sp for sp, _ in imports_raw], rel_path),
        "stateStores": [],
        "bundleMarkers": [],
        "imports": resolved_imports,
        "exports": exports,
        "functions": functions,
        "callLinks": [],
        "components": components,
        "hooks": hooks,
        "events": events[:100],
        "networkCalls": network_calls[:100],
        "routes": routes,
        "storageRefs": storage_keys[:50],
        "sourceMapRefs": SOURCE_MAP_COMMENT_RE.findall(code),
    }


def _babel_parser_available() -> tuple[bool, str | None]:
    node_exe = shutil.which("node")
    if not node_exe or not BABEL_WORKER_PATH.is_file():
        return False, None
    if (_ROOT_DIR / "node_modules" / "@babel" / "parser").is_dir():
        return True, node_exe
    # Also check Node module resolution without loading anything unsafe
    proc = subprocess.run(
        [node_exe, "-e", "require.resolve('@babel/parser')"],
        cwd=str(_ROOT_DIR),
        capture_output=True,
        text=True,
        env=_sanitized_env(),
        shell=False,
        timeout=5.0,
        check=False,
    )
    return proc.returncode == 0, node_exe


def _run_babel_worker(
    node_exe: str,
    items: list[tuple[str, str]],
    timeout_sec: float = 25.0,
    cancel_token: CancellationToken | None = None,
) -> tuple[list[dict[str, Any]], str | None]:
    payload = json.dumps({"files": [{"path": p, "content": c} for p, c in items]})
    proc = run_cancellable_popen(
        [node_exe, str(BABEL_WORKER_PATH)],
        input_text=payload,
        cwd=_ROOT_DIR,
        env=_sanitized_env(),
        timeout_sec=timeout_sec,
        max_stdout_bytes=MAX_WORKER_STDOUT_BYTES,
        cancel_token=cancel_token,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Babel worker failed ({proc.returncode}): {proc.stderr[:300]}")
    parsed = json.loads(proc.stdout)
    ver = parsed.get("babelVersion")
    return list(parsed.get("results") or []), (str(ver) if ver else None)


def analyze_javascript_bundle(
    *,
    files: list[dict[str, str]] | None = None,
    source_dir: str | Path | None = None,
    max_files: int = MAX_JS_FILES,
    max_bytes_per_file: int = MAX_JS_BYTES_PER_FILE,
    use_fallback: bool = False,
    cancel_token: CancellationToken | None = None,
) -> dict[str, Any]:
    """Analyze JS/TS/JSX/Vue/Svelte files & `.map` files statically under strict safety & resource bounds."""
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
                if fp.is_symlink() or any(par.is_symlink() for par in fp.parents if par != root and root in par.parents):
                    omitted.append({"path": fp.name, "reason": "symlink_rejected"})
                    continue
                if not fp.is_file():
                    continue
                resolved_fp = fp.resolve()
                if not resolved_fp.is_relative_to(root):
                    omitted.append({"path": fp.name, "reason": "outside_root_rejected"})
                    continue
                rel = resolved_fp.relative_to(root).as_posix()
                if any(part in {"node_modules", ".git", ".venv", "dist"} for part in Path(rel).parts):
                    continue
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
    raw_by_path = dict(collected)

    babel_ok, node_exe = (False, None) if use_fallback else _babel_parser_available()
    analyzed_files: list[dict[str, Any]] = []
    parser_engine_used = "babel_ast" if (babel_ok and node_exe and collected) else "python_lexical_fallback"

    parser_version: str | None = None
    if parser_engine_used == "babel_ast" and node_exe:
        try:
            worker_results, parser_version = _run_babel_worker(node_exe, collected, cancel_token=cancel_token)
            for item in worker_results:
                if cancel_token is not None:
                    cancel_token.check_cancelled()
                p = item["path"]
                raw_code = raw_by_path.get(p, "")
                if not item.get("parseOk"):
                    fb = _analyze_file_lexical_fallback(p, raw_code, known_paths)
                    fb["babelParseError"] = item.get("parseError")
                    analyzed_files.append(fb)
                    continue
                item["byteSize"] = len(raw_code.encode("utf-8"))
                item["imports"] = [
                    _resolve_relative_import(p, imp["specifier"], known_paths, kind=imp.get("kind", "import"), loc=imp.get("loc"))
                    for imp in (item.get("imports") or [])
                ]
                item["networkCalls"] = [
                    {**nc, "endpoint": evidence_engine.redact_url(str(nc.get("endpoint", "")))}
                    for nc in (item.get("networkCalls") or [])
                ]
                item["routes"] = [evidence_engine.redact_url(r) for r in (item.get("routes") or [])]
                item["storageRefs"] = [evidence_engine.redact_sensitive_text(s) for s in (item.get("storageRefs") or [])]
                item["sourceMapRefs"] = SOURCE_MAP_COMMENT_RE.findall(raw_code)
                analyzed_files.append(item)
        except DeepClonerError:
            raise
        except Exception as exc:
            parser_engine_used = "python_lexical_fallback"
            analyzed_files = [_analyze_file_lexical_fallback(p, c, known_paths) for p, c in collected]
            for f in analyzed_files:
                f["babelFallbackReason"] = str(exc)
    else:
        analyzed_files = [_analyze_file_lexical_fallback(p, c, known_paths) for p, c in collected]

    # Parse authorized source maps + correlate generated function locations via VLQ segments
    source_maps_internal = [inspect_source_map(content, map_path=mp) for mp, content in source_maps_raw[:50]]
    map_lookup: dict[str, list[dict[str, Any]]] = {}
    for sm in source_maps_internal:
        if sm.get("valid"):
            base_js = sm["path"][:-4] if sm["path"].endswith(".map") else sm["path"]
            map_lookup[base_js] = sm.get("_decodedSegments", [])

    for f in analyzed_files:
        segs = map_lookup.get(f["path"])
        if not segs and f.get("sourceMapRefs"):
            ref = posixpath.normpath(posixpath.join(posixpath.dirname(f["path"]), f["sourceMapRefs"][0]))
            for sm in source_maps_internal:
                if sm["path"] == ref and sm.get("valid"):
                    segs = sm.get("_decodedSegments", [])
                    break
        if segs:
            for fn in f.get("functions", []):
                loc = fn.get("loc")
                if loc:
                    orig = resolve_source_map_position(segs, int(loc["startLine"]), int(loc["startColumn"]))
                    if orig:
                        fn["originalMapping"] = {
                            "source": orig["source"],
                            "origLine": orig["origLine"],
                            "origColumn": orig["origColumn"],
                            "name": orig["name"],
                        }

    source_maps = [{k: v for k, v in sm.items() if k != "_decodedSegments"} for sm in source_maps_internal]

    edges: list[dict[str, Any]] = []
    all_frameworks: set[str] = set()
    all_routes: set[str] = set()
    all_endpoints: list[dict[str, Any]] = []
    for f in analyzed_files:
        mod_node = f"module:{f['path']}"
        all_frameworks.update(f.get("frameworks", []))
        all_routes.update(f.get("routes", []))
        for imp in f.get("imports", []):
            target = f"module:{imp['resolvedPath']}" if imp.get("resolvedPath") else f"pkg:{imp['specifier']}"
            edges.append({"from": mod_node, "to": target, "relation": f"imports:{imp['status']}"})
        for fn in f.get("functions", []):
            edges.append({"from": mod_node, "to": fn["functionId"], "relation": "defines_function"})
            if fn.get("originalMapping") and fn["originalMapping"].get("source"):
                edges.append({"from": fn["functionId"], "to": f"source:{fn['originalMapping']['source']}", "relation": "sourcemap_origin"})
        for cl in f.get("callLinks", []):
            edges.append({"from": cl["fromFunctionId"], "to": f"symbol:{cl.get('resolvedTarget') or cl['callee']}", "relation": cl.get("relation", "calls")})
        for comp in f.get("components", []):
            edges.append({"from": mod_node, "to": f"component:{comp['name']}", "relation": "defines_component"})
        for ev in f.get("events", []):
            edges.append({"from": mod_node, "to": f"event:{ev['event']}:{ev['handler']}", "relation": "wires_event"})
        for net in f.get("networkCalls", []):
            edges.append({"from": mod_node, "to": f"api:{net['method']}:{net['endpoint']}", "relation": f"calls_{net['client']}"})
            all_endpoints.append({"module": f["path"], **net})
        for r in f.get("routes", []):
            edges.append({"from": mod_node, "to": f"route:{r}", "relation": "declares_route"})

    ast_files_count = sum(1 for f in analyzed_files if f.get("astBacked"))
    partial_error_count = sum(1 for f in analyzed_files if f.get("parseErrors") or f.get("babelParseError"))
    alias_calls_total = sum(int((f.get("semanticMetrics") or {}).get("resolvedAliasCalls", 0)) for f in analyzed_files)
    indirect_calls_total = sum(int((f.get("semanticMetrics") or {}).get("indirectOrDynamicCalls", 0)) for f in analyzed_files)
    coverage_status = "PARTIAL" if (truncated_by_file_limit or omitted or partial_error_count > 0) else ("COMPLETE" if analyzed_files else "UNOBSERVED")
    return {
        "schema": SCHEMA_JS_ANALYSIS,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "executionExecuted": False,
        "parserEngine": parser_engine_used,
        "parserVersion": parser_version,
        "astBacked": parser_engine_used == "babel_ast" and ast_files_count == len(analyzed_files) and bool(analyzed_files),
        "coverage": {
            "status": coverage_status,
            "analyzedFileCount": len(analyzed_files),
            "astBackedFileCount": ast_files_count,
            "partialParseErrorFiles": partial_error_count,
            "sourceMapCount": len(source_maps),
            "omittedFiles": omitted,
        },
        "summary": {
            "frameworks": sorted(all_frameworks),
            "functionCount": sum(len(f.get("functions", [])) for f in analyzed_files),
            "callLinkCount": sum(len(f.get("callLinks", [])) for f in analyzed_files),
            "resolvedAliasCalls": alias_calls_total,
            "indirectOrDynamicCalls": indirect_calls_total,
            "analysisDepth": "ast_syntactic_plus_lexical_binding" if parser_engine_used == "babel_ast" else "lexical_regex_fallback",
            "componentCount": sum(len(f.get("components", [])) for f in analyzed_files),
            "eventBindingCount": sum(len(f.get("events", [])) for f in analyzed_files),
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
    ap.add_argument("--fallback-lexical", action="store_true", help="Force Python lexical fallback instead of Babel AST")
    ap.add_argument("--out", type=Path, help="Output JSON path")
    args = ap.parse_args(argv)
    result = analyze_javascript_bundle(source_dir=args.source_dir, use_fallback=args.fallback_lexical)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    else:
        print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
