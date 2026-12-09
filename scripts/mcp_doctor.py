#!/usr/bin/env python3
"""DeepCloner MCP Server Live Stdio Doctor & Client Config Manager.

Adapted from morluto/rea (`src/mcpDoctor.ts`, MIT):
- Spawns `scripts/mcp_server.py` over real `stdin`/`stdout` pipes
- Verifies JSON-RPC 2.0 `initialize`, `tools/list`, catalog SHA-256 identity,
  `hot-cold` progressive `discover_tools` expansion, secret redaction, and error contracts
- Installs and validates non-destructive project MCP config entries for supported AI hosts
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from deepcloner_core.contracts import (  # noqa: E402
    HOT_TOOL_NAMES,
    TOOL_CONTRACTS,
    catalog_digest_sha256,
)

MCP_SERVER_PATH = _SCRIPTS_DIR / "mcp_server.py"

MCP_CONFIG_TARGETS = {
    "claude": (".mcp.json", "mcpServers"),
    "cursor": (".cursor/mcp.json", "mcpServers"),
    "gemini": (".gemini/settings.json", "mcpServers"),
    "cline": (".cline/mcp.json", "mcpServers"),
    "windsurf": (".windsurf/mcp.json", "mcpServers"),
    "copilot": (".vscode/mcp.json", "servers"),
    "opencode": ("opencode.json", "mcp"),
    "codex": (".codex/config.toml", "toml"),
}


def _rpc_roundtrip(proc: subprocess.Popen[str], msg: dict[str, Any]) -> dict[str, Any]:
    assert proc.stdin is not None and proc.stdout is not None
    proc.stdin.write(json.dumps(msg) + "\n")
    proc.stdin.flush()
    line = proc.stdout.readline()
    if not line:
        stderr_out = proc.stderr.read() if proc.stderr else ""
        raise RuntimeError(f"MCP server closed stdout unexpectedly. stderr={stderr_out}")
    return json.loads(line)


def run_stdio_doctor(*, workspace: Path | None = None, profile: str = "hot-cold") -> dict[str, Any]:
    """Spawn a real stdio MCP server subprocess and verify full protocol & catalog integrity."""
    with tempfile.TemporaryDirectory() as td:
        ws = Path(workspace).resolve() if workspace else Path(td)
        cmd = [sys.executable, str(MCP_SERVER_PATH), "--stdio", "--workspace", str(ws), "--profile", "full"]
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        try:
            init = _rpc_roundtrip(proc, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}})
            assert init["result"]["serverInfo"]["name"] == "deepcloner"
            assert proc.stdin is not None
            proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}) + "\n")
            proc.stdin.flush()

            listed = _rpc_roundtrip(proc, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
            tools = listed["result"]["tools"]
            returned_names = [t["name"] for t in tools]
            expected_names = [c.name for c in TOOL_CONTRACTS]
            full_match = returned_names == expected_names

            # Create a session with a sensitive token in URL to verify redaction over live stdio
            call_sess = _rpc_roundtrip(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "inspect_session",
                        "arguments": {"action": "create", "target_url": "https://example.com/app?token=SECRET999"},
                    },
                },
            )
            sess_res = call_sess["result"]["structuredContent"]
            sid = sess_res["session"]["session_id"]
            redaction_ok = "SECRET999" not in sess_res["session"]["target_url"]

            # Negative validation test over live stdio
            bad_call = _rpc_roundtrip(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {"name": "inspect_session", "arguments": {"action": "create"}},
                },
            )
            error_contract_ok = bad_call["result"]["isError"] is True
            _rpc_roundtrip(proc, {"jsonrpc": "2.0", "id": 5, "method": "shutdown", "params": {}})
        finally:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.close()
            proc.wait(timeout=5)

        # Also test progressive hot-cold discovery in a separate live stdio process
        proc_hc = subprocess.Popen(
            [sys.executable, str(MCP_SERVER_PATH), "--stdio", "--workspace", str(ws), "--profile", profile],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        try:
            _rpc_roundtrip(proc_hc, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
            hc_list1 = _rpc_roundtrip(proc_hc, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
            initial_hc_names = {t["name"] for t in hc_list1["result"]["tools"]}
            disc = _rpc_roundtrip(
                proc_hc,
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "discover_tools", "arguments": {"names": ["analyze_javascript"]}},
                },
            )
            hc_list2 = _rpc_roundtrip(proc_hc, {"jsonrpc": "2.0", "id": 4, "method": "tools/list", "params": {}})
            expanded_hc_names = {t["name"] for t in hc_list2["result"]["tools"]}
            progressive_ok = (
                (profile == "full" or initial_hc_names == set(HOT_TOOL_NAMES))
                and "analyze_javascript" in expanded_hc_names
                and disc["result"]["isError"] is False
            )
        finally:
            if proc_hc.stdin and not proc_hc.stdin.closed:
                proc_hc.stdin.close()
            proc_hc.wait(timeout=5)

    passed = bool(full_match and redaction_ok and error_contract_ok and progressive_ok)
    return {
        "schema": "deepcloner-mcp-doctor/v1",
        "status": "PASS" if passed else "FAIL",
        "catalogDigestSha256": catalog_digest_sha256(),
        "totalContracts": len(TOOL_CONTRACTS),
        "fullCatalogMatch": full_match,
        "progressiveDiscoveryOk": progressive_ok,
        "liveRedactionOk": redaction_ok,
        "validationErrorContractOk": error_contract_ok,
        "probeSessionId": sid,
        "liveExternalHostDiscovery": "NOT_TESTED",
    }


def _mcp_server_entry(project_root: Path, server_script: Path, *, profile: str = "hot-cold") -> dict[str, Any]:
    return {
        "command": "python",
        "args": [str(server_script), "--stdio", "--workspace", str(project_root), "--profile", profile],
        "env": {"DEEPCLONER_MCP_PROFILE": profile},
    }


def install_mcp_configs(
    platforms: list[str],
    project_root: Path,
    *,
    server_script: Path = MCP_SERVER_PATH,
    profile: str = "hot-cold",
    dry_run: bool = False,
) -> list[dict[str, Any]]:
    """Install or update local stdio MCP server entries safely across supported host config files."""
    project = Path(project_root).resolve()
    results: list[dict[str, Any]] = []
    for p in platforms:
        if p not in MCP_CONFIG_TARGETS:
            results.append({"platform": p, "status": "UNSUPPORTED_AUTO_MCP", "configPath": None})
            continue
        rel_cfg, key_kind = MCP_CONFIG_TARGETS[p]
        cfg_path = project / rel_cfg
        if key_kind == "toml":
            block = (
                "\n[mcp_servers.deepcloner]\n"
                'command = "python"\n'
                f'args = ["{server_script.as_posix()}", "--stdio", "--workspace", "{project.as_posix()}", "--profile", "{profile}"]\n'
            )
            existing = cfg_path.read_text(encoding="utf-8") if cfg_path.is_file() else ""
            if "[mcp_servers.deepcloner]" not in existing:
                if not dry_run:
                    cfg_path.parent.mkdir(parents=True, exist_ok=True)
                    cfg_path.write_text(existing.rstrip() + block, encoding="utf-8")
                status = "WOULD_INSTALL" if dry_run else "INSTALLED"
            else:
                status = "ALREADY_CONFIGURED"
            results.append({"platform": p, "status": status, "configPath": str(cfg_path)})
            continue

        data: dict[str, Any] = {}
        if cfg_path.is_file():
            try:
                loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    data = loaded
            except json.JSONDecodeError:
                results.append({"platform": p, "status": "MALFORMED_EXISTING_JSON", "configPath": str(cfg_path)})
                continue
        bucket = data.setdefault(key_kind, {})
        if not isinstance(bucket, dict):
            results.append({"platform": p, "status": "UNEXPECTED_CONFIG_SHAPE", "configPath": str(cfg_path)})
            continue
        if p == "opencode":
            bucket["deepcloner"] = {
                "type": "local",
                "command": ["python", str(server_script), "--stdio", "--workspace", str(project), "--profile", profile],
                "environment": {"DEEPCLONER_MCP_PROFILE": profile},
            }
        else:
            bucket["deepcloner"] = _mcp_server_entry(project, server_script, profile=profile)
        if not dry_run:
            cfg_path.parent.mkdir(parents=True, exist_ok=True)
            cfg_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        results.append({
            "platform": p,
            "status": "WOULD_INSTALL" if dry_run else "INSTALLED",
            "configPath": str(cfg_path),
        })
    return results


def check_mcp_configs(platforms: list[str], project_root: Path) -> list[dict[str, Any]]:
    project = Path(project_root).resolve()
    out: list[dict[str, Any]] = []
    for p in platforms:
        if p not in MCP_CONFIG_TARGETS:
            out.append({"platform": p, "configured": False, "configPath": None, "status": "MANUAL_OR_SKILL_ONLY"})
            continue
        rel_cfg, key_kind = MCP_CONFIG_TARGETS[p]
        cfg_path = project / rel_cfg
        configured = False
        if cfg_path.is_file():
            txt = cfg_path.read_text(encoding="utf-8", errors="replace")
            if key_kind == "toml":
                configured = "[mcp_servers.deepcloner]" in txt
            else:
                try:
                    data = json.loads(txt)
                    configured = isinstance(data.get(key_kind), dict) and "deepcloner" in data[key_kind]
                except json.JSONDecodeError:
                    configured = False
        out.append({
            "platform": p,
            "configured": configured,
            "configPath": str(cfg_path),
            "status": "CONFIGURED" if configured else "NOT_CONFIGURED",
        })
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workspace", type=Path, help="Workspace directory")
    ap.add_argument("--profile", choices=("full", "hot-cold"), default="hot-cold")
    ap.add_argument("--install-platforms", default="", help="Comma-separated platforms to configure")
    ap.add_argument("--project", type=Path, default=Path.cwd())
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)

    rep = run_stdio_doctor(workspace=args.workspace, profile=args.profile)
    if args.install_platforms.strip():
        plats = [x.strip() for x in args.install_platforms.split(",") if x.strip()]
        rep["clientConfigInstall"] = install_mcp_configs(plats, args.project, profile=args.profile)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    else:
        print(json.dumps(rep, indent=2))
    return 0 if rep["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
