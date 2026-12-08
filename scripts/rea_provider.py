#!/usr/bin/env python3
"""Optional morluto/rea (`rea-agents`) provider adapter for DeepCloner Next Generation.

Audits and consumes genuine REA CLI contracts (`--version`, `capabilities --json`,
`analyze-javascript-application`) with:
- strict sanitized subprocess environment (zero leaked tokens/credentials)
- explicit semantic version and advertised capability verification
- canonical normalization and retention into DeepClonerStore
- honest distinction between `REA_LIVE_VERIFIED` and `FALLBACK_NATIVE_ONLY`
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))
import evidence_engine  # noqa: E402
from deepcloner_core.errors import CancellationToken, DeepClonerError, run_cancellable_popen  # noqa: E402

MIN_SUPPORTED_REA_MAJOR = 7
MAX_REA_STDOUT_BYTES = 10 * 1024 * 1024
ENV_SECRET_KEY_RE = re.compile(
    r"(?i)(?:token|secret|password|passwd|api[_-]?key|auth|credential|session|cookie|private[_-]?key|aws_|github_|openai_|anthropic_)"
)


def _sanitized_subprocess_env(base_env: dict[str, str] | None = None) -> dict[str, str]:
    """Strip secrets/API credentials from child provider processes cleanly."""
    src = dict(os.environ if base_env is None else base_env)
    return {k: v for k, v in src.items() if not ENV_SECRET_KEY_RE.search(k)}


def _resolve_rea_command(env: dict[str, str] | None = None) -> list[str]:
    environ = os.environ if env is None else env
    override = environ.get("DEEPCLONER_REA_CMD", "").strip()
    if override:
        parts = shlex.split(override, posix=(os.name != "nt"))
        # Strip wrapping quotes if caller passed a quoted Windows path
        return [p.strip('"').strip("'") for p in parts if p]
    for candidate in ("rea-agents", "rea"):
        resolved = shutil.which(candidate, path=environ.get("PATH"))
        if resolved:
            return [resolved]
    return []


def _parse_semver(raw: str) -> tuple[int, int, int] | None:
    m = re.search(r"\b(\d+)\.(\d+)\.(\d+)\b", raw or "")
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


_WIN_SHELL_META_RE = re.compile(r"[&|;><^%\r\n]")


def _run_rea_cmd(
    cmd_parts: list[str],
    args: list[str],
    *,
    env: dict[str, str] | None = None,
    timeout_sec: float = 10.0,
    cancel_token: CancellationToken | None = None,
) -> subprocess.CompletedProcess[str]:
    safe_env = _sanitized_subprocess_env(env)
    resolved_cmd = list(cmd_parts)
    if os.name == "nt" and resolved_cmd[0].lower().endswith((".cmd", ".bat")):
        for tok in [*resolved_cmd, *args]:
            if _WIN_SHELL_META_RE.search(str(tok)):
                raise ValueError(f"Refusing unsafe shell metacharacter in Windows .cmd invocation: {tok!r}")
        resolved_cmd = ["cmd.exe", "/d", "/s", "/c", *resolved_cmd]
    return run_cancellable_popen(
        [*resolved_cmd, *args],
        env=safe_env,
        timeout_sec=timeout_sec,
        max_stdout_bytes=MAX_REA_STDOUT_BYTES,
        cancel_token=cancel_token,
    )


def probe_rea_capability(
    *,
    env: dict[str, str] | None = None,
    timeout_sec: float = 8.0,
    cancel_token: CancellationToken | None = None,
) -> dict[str, Any]:
    """Detect installed REA runtime, verify version compatibility, and inspect real advertised capabilities."""
    cmd_parts = _resolve_rea_command(env)
    if not cmd_parts:
        return {
            "provider": "rea",
            "available": False,
            "status": "NOT_AVAILABLE",
            "version": None,
            "semverCompatible": False,
            "operations": [],
            "catalogDigestSha256": None,
            "reason": "Optional REA CLI not installed; using DeepCloner native static AST engine.",
        }

    try:
        ver_proc = _run_rea_cmd(cmd_parts, ["--version"], env=env, timeout_sec=timeout_sec, cancel_token=cancel_token)
        ver_raw = (ver_proc.stdout or ver_proc.stderr or "").strip()
        if ver_proc.returncode != 0 or not ver_raw:
            return {
                "provider": "rea",
                "available": False,
                "status": "UNSUPPORTED",
                "command": cmd_parts,
                "version": None,
                "semverCompatible": False,
                "operations": [],
                "reason": f"REA --version failed with exit code {ver_proc.returncode}",
            }
        ver_line = evidence_engine.redact_sensitive_text(ver_raw.splitlines()[0][:80])
        parsed_ver = _parse_semver(ver_line)
        semver_ok = bool(parsed_ver and parsed_ver[0] >= MIN_SUPPORTED_REA_MAJOR)
        if not semver_ok:
            return {
                "provider": "rea",
                "available": False,
                "status": "VERSION_INCOMPATIBLE",
                "command": cmd_parts,
                "version": ver_line,
                "semverCompatible": False,
                "operations": [],
                "reason": f"REA version {ver_line!r} does not satisfy >= {MIN_SUPPORTED_REA_MAJOR}.0.0.",
            }

        cap_proc = _run_rea_cmd(cmd_parts, ["capabilities", "--json"], env=env, timeout_sec=timeout_sec, cancel_token=cancel_token)
        operations: set[str] = set()
        catalog_sha: str | None = None
        package_ver = ver_line
        if cap_proc.returncode == 0 and cap_proc.stdout.strip():
            try:
                cap_json = json.loads(cap_proc.stdout)
                for prov in cap_json.get("capabilities") or []:
                    for grp in prov.get("groups") or []:
                        if grp.get("available"):
                            for op in grp.get("operations") or []:
                                operations.add(str(op))
                si = cap_json.get("server_identity") or {}
                pkg = si.get("package") or {}
                if pkg.get("version"):
                    package_ver = str(pkg["version"])
                catalog_sha = ((si.get("catalog") or {}).get("digests") or {}).get("tools_sha256")
            except json.JSONDecodeError:
                pass

        # Also check `--help` to confirm standalone CLI command `analyze-javascript-application` exists
        help_proc = _run_rea_cmd(cmd_parts, ["--help"], env=env, timeout_sec=timeout_sec, cancel_token=cancel_token)
        help_text = (help_proc.stdout or "") + "\n" + (help_proc.stderr or "")
        cli_supports_js = "analyze-javascript-application" in help_text
        if cli_supports_js:
            operations.add("analyze_javascript_application")
        if "analyze-web-bundle" in help_text:
            operations.add("analyze_web_bundle")

        if not cli_supports_js:
            return {
                "provider": "rea",
                "available": False,
                "status": "CAPABILITY_MISMATCH",
                "command": cmd_parts,
                "version": package_ver,
                "semverCompatible": True,
                "operations": sorted(operations),
                "catalogDigestSha256": catalog_sha,
                "reason": "Installed REA CLI lacks `analyze-javascript-application` command.",
            }

        return {
            "provider": "rea",
            "available": True,
            "status": "AVAILABLE",
            "command": cmd_parts,
            "version": package_ver,
            "semverCompatible": True,
            "operations": sorted(operations),
            "catalogDigestSha256": catalog_sha,
            "reason": "Compatible REA CLI verified via --version, capabilities --json, and --help.",
        }
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {
            "provider": "rea",
            "available": False,
            "status": "ERROR_FALLBACK",
            "command": cmd_parts,
            "version": None,
            "semverCompatible": False,
            "operations": [],
            "reason": f"REA probe error ({exc}); using native analysis.",
        }


def _extract_json_from_stdout(stdout_text: str) -> dict[str, Any]:
    raw = (stdout_text or "").strip()
    if not raw:
        raise ValueError("Empty stdout from REA CLI")
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    # Handle any multi-line noise gracefully by searching last JSON object
    for line in reversed(raw.splitlines()):
        s = line.strip()
        if s.startswith("{") and s.endswith("}"):
            parsed = json.loads(s)
            if isinstance(parsed, dict):
                return parsed
    raise ValueError("No valid JSON object returned by REA CLI")


def normalize_rea_application_evidence(rea_payload: dict[str, Any]) -> dict[str, Any]:
    """Normalize real REA `analyze-javascript-application` JSON into DeepCloner's schema."""
    safe = evidence_engine.redact_sensitive_data(rea_payload)
    norm = safe.get("normalized_result") or {}
    app_graph = norm.get("graph") or norm.get("application_graph") or {}
    sem_graph = norm.get("semantic_graph") or {}
    route_inv = norm.get("route_inventory") or {}
    stats = norm.get("statistics") or {}

    raw_nodes = app_graph.get("nodes") or []
    raw_edges = app_graph.get("edges") or []
    raw_routes = route_inv.get("routes") or []

    norm_nodes = []
    for n in raw_nodes[:500]:
        obs = (n.get("observations") or [{}])[0]
        props = obs.get("properties") or {}
        lbl = obs.get("label") or props.get("path") or n.get("label") or n.get("path") or n.get("name") or ""
        norm_nodes.append({
            "id": str(n.get("node_id") or n.get("id") or ""),
            "kind": str(n.get("kind") or "unknown"),
            "label": str(lbl),
        })

    norm_edges = []
    for e in raw_edges[:1000]:
        src = e.get("source_node_id") or e.get("from_node_id") or e.get("from") or ""
        dst = e.get("target_node_id") or e.get("to_node_id") or e.get("to") or ""
        rel = e.get("relation") or e.get("kind") or "rea_link"
        if src and dst:
            norm_edges.append({"from": str(src), "to": str(dst), "relation": str(rel)})

    return {
        "schema": "deepcloner-rea-normalized-evidence/v1",
        "reaEvidenceId": safe.get("evidence_id"),
        "reaFormatVersion": safe.get("evidence_format"),
        "reaProvider": safe.get("provider") or {},
        "rootArtifactSha256": norm.get("root_artifact_sha256"),
        "confidence": safe.get("confidence", "derived"),
        "authority": safe.get("authority", "shipped-artifact"),
        "limitations": safe.get("limitations") or [],
        "counts": {
            "applicationNodes": len(raw_nodes),
            "applicationEdges": len(raw_edges),
            "parsedJavascriptFiles": int(stats.get("parsed_javascript_files", 0)),
            "visitedAstNodes": int(stats.get("visited_ast_nodes", 0)),
            "semanticFamilies": len((sem_graph.get("coverage") or {}).get("families") or []),
            "routePatterns": len(raw_routes),
            "sources": len(route_inv.get("sources") or []),
        },
        "nodes": norm_nodes,
        "edges": norm_edges,
        "routes": raw_routes,
    }


def enrich_javascript_with_rea(
    source_dir: str | Path | None,
    *,
    env: dict[str, str] | None = None,
    semantic_analysis: str = "structure-only",
    timeout_sec: float = 30.0,
    cancel_token: CancellationToken | None = None,
) -> dict[str, Any]:
    """Execute documented REA `analyze-javascript-application` CLI when installed and compatible."""
    if cancel_token is not None:
        cancel_token.check_cancelled()
    probe = probe_rea_capability(env=env, cancel_token=cancel_token)
    if not probe["available"]:
        return {
            "status": "FALLBACK_NATIVE_ONLY",
            "used": False,
            "fallback": True,
            "providerStatus": probe["status"],
            "reaVersion": probe.get("version"),
            "reason": probe["reason"],
            "normalizedEvidence": None,
        }
    if not source_dir or not Path(source_dir).is_dir():
        return {
            "status": "FALLBACK_NATIVE_ONLY",
            "used": False,
            "fallback": True,
            "providerStatus": "NO_LOCAL_SOURCE_DIR",
            "reaVersion": probe.get("version"),
            "reason": "REA analyze-javascript-application requires a valid local directory; falling back to native AST.",
            "normalizedEvidence": None,
        }

    abs_dir = str(Path(source_dir).resolve())
    sem_mode = semantic_analysis if semantic_analysis in ("structure-only", "complete") else "structure-only"
    try:
        proc = _run_rea_cmd(
            probe["command"],
            [
                "analyze-javascript-application",
                abs_dir,
                "--artifact-format",
                "directory",
                "--semantic-analysis",
                sem_mode,
                "--detail",
                "complete",
                "--json",
            ],
            env=env,
            timeout_sec=timeout_sec,
            cancel_token=cancel_token,
        )
        if proc.returncode != 0:
            err_msg = evidence_engine.redact_sensitive_text((proc.stderr or proc.stdout or "")[:300])
            return {
                "status": "FALLBACK_NATIVE_ONLY",
                "used": False,
                "fallback": True,
                "providerStatus": "COMMAND_FAILED_FALLBACK",
                "reaVersion": probe["version"],
                "reason": f"REA exited {proc.returncode}: {err_msg}",
                "normalizedEvidence": None,
            }
        parsed = _extract_json_from_stdout(proc.stdout)
        normalized = normalize_rea_application_evidence(parsed)
        return {
            "status": "REA_LIVE_VERIFIED",
            "used": True,
            "fallback": False,
            "providerStatus": "PASS",
            "reaVersion": probe["version"],
            "catalogDigestSha256": probe.get("catalogDigestSha256"),
            "normalizedEvidence": normalized,
        }
    except DeepClonerError:
        raise
    except (OSError, subprocess.TimeoutExpired, ValueError, json.JSONDecodeError) as exc:
        return {
            "status": "FALLBACK_NATIVE_ONLY",
            "used": False,
            "fallback": True,
            "providerStatus": "PARSE_OR_TIMEOUT_FALLBACK",
            "reaVersion": probe.get("version"),
            "reason": f"REA execution unavailable ({exc}); using native AST engine.",
            "normalizedEvidence": None,
        }


def retain_rea_evidence(store: Any, session_id: str, rea_result: dict[str, Any], *, target_ref: str) -> str | None:
    """Persist verified REA evidence and its graph edges into DeepClonerStore cleanly."""
    norm = rea_result.get("normalizedEvidence")
    if not rea_result.get("used") or not isinstance(norm, dict):
        return None
    ev = store.record_evidence(
        session_id,
        kind="rea_javascript_application",
        source="static_analysis",
        target_ref=target_ref,
        summary=f"REA v{rea_result.get('reaVersion')} application graph ({norm['counts']['applicationNodes']} nodes, {norm['counts']['applicationEdges']} edges)",
        payload=norm,
        verification_status="VERIFIED",
        confidence=0.90,
        untrusted_target=True,
    )
    eid = ev["evidenceId"]
    node_labels = {n["id"]: n["label"] for n in norm.get("nodes", []) if n.get("id")}
    for edge in norm.get("edges", []):
        from_lbl = f"rea:{node_labels.get(edge['from'], edge['from'])}"
        to_lbl = f"rea:{node_labels.get(edge['to'], edge['to'])}"
        store.add_edge(
            session_id,
            from_node=from_lbl,
            to_node=to_lbl,
            relation=f"rea:{edge['relation']}",
            evidence_id=eid,
        )
    return eid
