#!/usr/bin/env python3
"""Optional morluto/rea provider adapter for DeepCloner Next Generation.

Detects an installed REA CLI (`rea`, `rea-agents`, or `DEEPCLONER_REA_CMD`) with
strict capability & version probing. Always degrades cleanly to DeepCloner's
zero-dependency native JS AST engine when REA is absent or incompatible.
Never requires native desktop disassemblers/decompilers for websites.
"""
from __future__ import annotations

import json
import os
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


def probe_rea_capability(*, env: dict[str, str] | None = None, timeout_sec: float = 3.0) -> dict[str, Any]:
    """Detect whether optional REA runtime exists and which web/JS commands it exposes."""
    environ = env if env is not None else os.environ
    override = environ.get("DEEPCLONER_REA_CMD", "").strip()
    cmd_parts: list[str] = []
    if override:
        cmd_parts = shlex.split(override)
    else:
        for candidate in ("rea-agents", "rea"):
            resolved = shutil.which(candidate)
            if resolved:
                cmd_parts = [resolved]
                break

    if not cmd_parts:
        return {
            "provider": "rea",
            "available": False,
            "status": "NOT_AVAILABLE",
            "version": None,
            "capabilities": [],
            "reason": "Optional REA CLI not installed; using DeepCloner native static JS AST engine.",
        }

    try:
        proc = subprocess.run(
            [*cmd_parts, "--version"],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
        ver_text = (proc.stdout or proc.stderr or "").strip()
        if proc.returncode != 0 or not ver_text:
            return {
                "provider": "rea",
                "available": False,
                "status": "UNSUPPORTED",
                "command": cmd_parts,
                "version": ver_text or None,
                "capabilities": [],
                "reason": f"REA probe exited with code {proc.returncode}",
            }
        # Optional capability check via `--help` output keywords (never executes target code)
        help_proc = subprocess.run(
            [*cmd_parts, "--help"],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
        help_txt = (help_proc.stdout or "") + "\n" + (help_proc.stderr or "")
        caps = [c for c in ("javascript", "source-maps", "mcp", "doctor", "browser") if c in help_txt.lower()]
        return {
            "provider": "rea",
            "available": True,
            "status": "AVAILABLE",
            "command": cmd_parts,
            "version": evidence_engine.redact_sensitive_text(ver_text.splitlines()[0][:80]),
            "capabilities": caps,
            "reason": "Optional REA provider detected cleanly.",
        }
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {
            "provider": "rea",
            "available": False,
            "status": "ERROR_FALLBACK",
            "command": cmd_parts,
            "version": None,
            "capabilities": [],
            "reason": f"REA probe fallback: {exc}",
        }


def enrich_javascript_with_rea(
    source_dir: str | Path | None,
    *,
    env: dict[str, str] | None = None,
    timeout_sec: float = 10.0,
) -> dict[str, Any]:
    """Run optional REA JS inspection if installed and compatible; otherwise report graceful fallback."""
    probe = probe_rea_capability(env=env)
    if not probe["available"]:
        return {
            "used": False,
            "fallback": True,
            "providerStatus": probe["status"],
            "reason": probe["reason"],
            "observations": [],
        }
    if not source_dir or not Path(source_dir).is_dir():
        return {
            "used": False,
            "fallback": True,
            "providerStatus": "NO_LOCAL_SOURCE_DIR",
            "reason": "REA provider requires a valid local source_dir; falling back to inline AST engine.",
            "observations": [],
        }

    # Only invoke read-only doctor/js inspection if advertised
    if "javascript" not in probe["capabilities"] and "mcp" not in probe["capabilities"]:
        return {
            "used": False,
            "fallback": True,
            "providerStatus": "CAPABILITY_MISMATCH",
            "reason": "Detected REA binary does not advertise javascript analysis capability.",
            "observations": [],
        }

    try:
        proc = subprocess.run(
            [*probe["command"], "inspect-javascript", str(Path(source_dir).resolve()), "--json"],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
        if proc.returncode != 0:
            return {
                "used": False,
                "fallback": True,
                "providerStatus": "COMMAND_UNSUPPORTED_FALLBACK",
                "reason": f"REA subcommand exited {proc.returncode}; falling back to DeepCloner native AST engine.",
                "observations": [],
            }
        parsed = json.loads(proc.stdout)
        return {
            "used": True,
            "fallback": False,
            "providerStatus": "PASS",
            "version": probe["version"],
            "observations": evidence_engine.redact_sensitive_data(parsed),
        }
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        return {
            "used": False,
            "fallback": True,
            "providerStatus": "PARSE_OR_TIMEOUT_FALLBACK",
            "reason": f"REA output unavailable ({exc}); using DeepCloner native AST engine.",
            "observations": [],
        }
