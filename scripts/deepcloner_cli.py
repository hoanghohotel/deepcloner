#!/usr/bin/env python3
"""DeepCloner Unified CLI Runtime (shared contracts with MCP Server)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from deepcloner_core.contracts import (  # noqa: E402
    CONTRACTS_BY_CLI,
    TOOL_CONTRACTS,
    catalog_digest_sha256,
    render_mcp_tools_markdown,
)
from deepcloner_core.errors import DeepClonerError  # noqa: E402
from deepcloner_core.handlers import ToolDispatcher  # noqa: E402
from deepcloner_core.token_budget import DEFAULT_AGENT_BYTE_BUDGET  # noqa: E402
import mcp_doctor  # noqa: E402
import mcp_server  # noqa: E402


def _parse_args_payload(args: argparse.Namespace) -> dict[str, Any]:
    if args.input_file:
        return json.loads(Path(args.input_file).read_text(encoding="utf-8"))
    if args.json_args:
        return json.loads(args.json_args)
    return {}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workspace", type=Path, default=Path.cwd(), help="Workspace root holding .deepcloner/")
    ap.add_argument("--profile", choices=("full", "hot-cold"), default="full")
    ap.add_argument("--byte-budget", type=int, default=DEFAULT_AGENT_BYTE_BUDGET)

    sub = ap.add_subparsers(dest="command", required=True)
    for c in TOOL_CONTRACTS:
        p = sub.add_parser(c.cli_command, help=c.description)
        p.add_argument("--json", dest="json_args", default="", help="JSON object matching tool input schema")
        p.add_argument("--input-file", type=Path, help="Path to JSON input arguments file")

    p_srv = sub.add_parser("mcp-serve", help="Run DeepCloner stdio MCP server")
    p_srv.add_argument("--profile", dest="srv_profile", choices=("full", "hot-cold"), default="hot-cold")

    p_doc = sub.add_parser("mcp-doctor", help="Run live stdio MCP doctor checks")
    p_doc.add_argument("--profile", dest="doc_profile", choices=("full", "hot-cold"), default="hot-cold")

    p_docs = sub.add_parser("generate-docs", help="Render MCP_TOOLS.md from canonical contract registry")
    p_docs.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1] / "MCP_TOOLS.md")

    sub.add_parser("catalog-digest", help="Print canonical SHA-256 catalog digest")

    ns = ap.parse_args(argv)
    if ns.command == "mcp-serve":
        return mcp_server.serve_stdio(ns.workspace, profile=ns.srv_profile, byte_budget=ns.byte_budget)
    if ns.command == "mcp-doctor":
        rep = mcp_doctor.run_stdio_doctor(workspace=ns.workspace, profile=ns.doc_profile)
        print(json.dumps(rep, indent=2))
        return 0 if rep["status"] == "PASS" else 1
    if ns.command == "generate-docs":
        ns.out.parent.mkdir(parents=True, exist_ok=True)
        ns.out.write_text(render_mcp_tools_markdown(), encoding="utf-8")
        print(json.dumps({"written": str(ns.out), "catalogDigestSha256": catalog_digest_sha256()}))
        return 0
    if ns.command == "catalog-digest":
        print(json.dumps({"catalogDigestSha256": catalog_digest_sha256(), "toolCount": len(TOOL_CONTRACTS)}))
        return 0

    contract = CONTRACTS_BY_CLI[ns.command]
    dispatcher = ToolDispatcher(ns.workspace, profile=ns.profile, byte_budget=ns.byte_budget)
    try:
        payload = _parse_args_payload(ns)
        out = dispatcher.dispatch(contract.name, payload)
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0
    except DeepClonerError as exc:
        print(json.dumps(exc.to_dict(), indent=2, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
