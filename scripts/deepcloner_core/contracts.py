"""Single-source-of-truth contract catalog driving DeepCloner CLI, MCP Server, schemas, and docs.

Adapted from morluto/rea (`src/contracts/catalog/catalogIdentity.ts`, `catalogDiscovery.ts`, MIT).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ToolContract:
    name: str
    cli_command: str
    family: str
    hot: bool
    read_only: bool
    returns_target_content: bool
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]


def _obj_schema(properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": properties,
        **({"required": required} if required else {}),
    }


TOOL_CONTRACTS: tuple[ToolContract, ...] = (
    ToolContract(
        name="inspect_session",
        cli_command="inspect-session",
        family="session",
        hot=True,
        read_only=False,
        returns_target_content=False,
        description="Create, open, list, check workflow stages, or advance verified stage transitions in a retained SQLite analysis session.",
        input_schema=_obj_schema(
            {
                "action": {
                    "type": "string",
                    "enum": ["create", "get", "list", "workflow_status", "advance_stage", "jobs", "job_create", "job_progress", "job_cancel"],
                },
                "session_id": {"type": "string", "minLength": 1},
                "target_url": {"type": "string", "minLength": 1},
                "mode": {"type": "string", "enum": ["foundation", "selective", "full", "extend"]},
                "fidelity": {"type": "string", "enum": ["strict", "extended"]},
                "stage_num": {"type": "integer", "minimum": 1, "maximum": 17},
                "to_status": {"type": "string", "enum": ["PENDING", "IN_PROGRESS", "PASS", "PARTIAL", "BLOCKED", "FAIL", "NOT_TESTED", "SKIPPED"]},
                "evidence_ids": {"type": "array", "items": {"type": "string"}},
                "notes": {"type": "string"},
                "job_id": {"type": "string", "minLength": 1},
                "operation": {"type": "string", "minLength": 1},
                "progress_pct": {"type": "integer", "minimum": 0, "maximum": 100},
                "progress_message": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200},
            },
            required=["action"],
        ),
        output_schema=_obj_schema({"status": {"type": "string"}, "session": {"type": "object"}}, required=["status"]),
    ),
    ToolContract(
        name="search_evidence",
        cli_command="search-evidence",
        family="session",
        hot=True,
        read_only=True,
        returns_target_content=True,
        description="Search retained evidence records in a session by kind, keyword, or verification status with deterministic pagination.",
        input_schema=_obj_schema(
            {
                "session_id": {"type": "string", "minLength": 1},
                "kind": {"type": "string"},
                "query": {"type": "string"},
                "verification_status": {"type": "string", "enum": ["VERIFIED", "INFERRED", "UNKNOWN", "CONFLICTED"]},
                "offset": {"type": "integer", "minimum": 0},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
            },
            required=["session_id"],
        ),
        output_schema=_obj_schema({"totalCount": {"type": "integer"}, "items": {"type": "array"}}, required=["totalCount", "items"]),
    ),
    ToolContract(
        name="inspect_evidence_view",
        cli_command="inspect-evidence-view",
        family="session",
        hot=True,
        read_only=True,
        returns_target_content=True,
        description="Inspect retained evidence payload under token-budget delivery ('summary', 'page', 'complete', or 'auto') with feature filtering.",
        input_schema=_obj_schema(
            {
                "evidence_id": {"type": "string", "minLength": 1},
                "detail": {"type": "string", "enum": ["auto", "summary", "page", "complete"]},
                "byte_budget": {"type": "integer", "minimum": 512, "maximum": 1048576},
                "offset": {"type": "integer", "minimum": 0},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                "collection_key": {"type": "string"},
                "feature_filter": {"type": "string"},
            },
            required=["evidence_id"],
        ),
        output_schema=_obj_schema({"deliveryMode": {"type": "string"}, "estimatedDeliveredTokens": {"type": "integer"}}, required=["deliveryMode"]),
    ),
    ToolContract(
        name="discover_tools",
        cli_command="discover-tools",
        family="catalog",
        hot=True,
        read_only=True,
        returns_target_content=False,
        description="Progressive tool catalog search & schema loader. Search cold tools by keyword or supply exact names to activate them for this MCP connection.",
        input_schema=_obj_schema(
            {
                "query": {"type": "string"},
                "names": {"type": "array", "items": {"type": "string"}, "minLength": 1},
                "offset": {"type": "integer", "minimum": 0},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20},
            },
        ),
        output_schema=_obj_schema({"profile": {"type": "string"}, "tools": {"type": "array"}}, required=["profile", "tools"]),
    ),
    ToolContract(
        name="assess_access",
        cli_command="assess-access",
        family="discovery",
        hot=True,
        read_only=True,
        returns_target_content=False,
        description="Inspect host runtime capabilities (Python/Node/Playwright/REA) and evaluate authorized target scope without bypassing controls.",
        input_schema=_obj_schema(
            {
                "target_url": {"type": "string", "minLength": 1},
                "auth_mode": {"type": "string", "enum": ["public", "interactive", "resume", "manual_bundle"]},
                "session_id": {"type": "string"},
            },
            required=["target_url"],
        ),
        output_schema=_obj_schema({"capabilities": {"type": "object"}, "accessPolicy": {"type": "object"}}, required=["capabilities"]),
    ),
    ToolContract(
        name="discover_routes",
        cli_command="discover-routes",
        family="discovery",
        hot=False,
        read_only=False,
        returns_target_content=True,
        description="Analyze HTML pages or pre-collected URL sets via DeepCloner discovery engine to infer route patterns, templates, and navigation graphs.",
        input_schema=_obj_schema(
            {
                "session_id": {"type": "string", "minLength": 1},
                "pages": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "base_url": {"type": "string"},
                "detail": {"type": "string", "enum": ["auto", "summary", "page", "complete"]},
                "byte_budget": {"type": "integer", "minimum": 512},
            },
            required=["session_id", "pages"],
        ),
        output_schema=_obj_schema({"evidenceId": {"type": "string"}, "deliveryMode": {"type": "string"}}, required=["evidenceId"]),
    ),
    ToolContract(
        name="capture_browser",
        cli_command="capture-browser",
        family="capture",
        hot=False,
        read_only=False,
        returns_target_content=True,
        description="Ingest reviewed browser companion captures or DOM/CSS snapshots into content-addressed storage and validate Stage 9 completeness.",
        input_schema=_obj_schema(
            {
                "session_id": {"type": "string", "minLength": 1},
                "capture_json": {"type": "object"},
                "capture_path": {"type": "string"},
                "detail": {"type": "string", "enum": ["auto", "summary", "page", "complete"]},
                "byte_budget": {"type": "integer", "minimum": 512},
            },
            required=["session_id"],
        ),
        output_schema=_obj_schema({"evidenceId": {"type": "string"}, "completenessStatus": {"type": "string"}}, required=["evidenceId"]),
    ),
    ToolContract(
        name="analyze_design",
        cli_command="analyze-design",
        family="analysis",
        hot=False,
        read_only=False,
        returns_target_content=True,
        description="Extract design tokens, typography, color roles, and component specs with hard isolation between Mode A (faithful) and Mode B (design_inspired).",
        input_schema=_obj_schema(
            {
                "session_id": {"type": "string", "minLength": 1},
                "capture": {"type": "object"},
                "design_mode": {"type": "string", "enum": ["faithful", "design_inspired"]},
                "profile_name": {"type": "string"},
                "detail": {"type": "string", "enum": ["auto", "summary", "page", "complete"]},
            },
            required=["session_id", "capture"],
        ),
        output_schema=_obj_schema({"evidenceId": {"type": "string"}, "designMode": {"type": "string"}}, required=["evidenceId"]),
    ),
    ToolContract(
        name="analyze_javascript",
        cli_command="analyze-javascript",
        family="analysis",
        hot=False,
        read_only=False,
        returns_target_content=True,
        description="Perform zero-execution static AST/module/component/event/network analysis on JavaScript/TS/JSX bundles, optional source maps, and optional REA provider enrichment.",
        input_schema=_obj_schema(
            {
                "session_id": {"type": "string", "minLength": 1},
                "files": {"type": "array", "items": {"type": "object"}},
                "source_dir": {"type": "string"},
                "use_rea_provider": {"type": "boolean"},
                "use_fallback": {"type": "boolean"},
                "max_files": {"type": "integer", "minimum": 1},
                "max_bytes_per_file": {"type": "integer", "minimum": 1},
                "semantic_analysis": {"type": "string", "enum": ["structure-only", "complete"]},
                "detail": {"type": "string", "enum": ["auto", "summary", "page", "complete"]},
                "byte_budget": {"type": "integer", "minimum": 512},
            },
            required=["session_id"],
        ),
        output_schema=_obj_schema({"evidenceId": {"type": "string"}, "coverage": {"type": "object"}}, required=["evidenceId"]),
    ),
    ToolContract(
        name="inspect_network",
        cli_command="inspect-network",
        family="analysis",
        hot=False,
        read_only=False,
        returns_target_content=True,
        description="Classify REST/GraphQL/WebSocket request observations, redact secrets/PII, and store API inventory + data dependencies.",
        input_schema=_obj_schema(
            {
                "session_id": {"type": "string", "minLength": 1},
                "requests": {"type": "array", "items": {"type": "object"}},
                "detail": {"type": "string", "enum": ["auto", "summary", "page", "complete"]},
            },
            required=["session_id", "requests"],
        ),
        output_schema=_obj_schema({"evidenceId": {"type": "string"}, "endpointCount": {"type": "integer"}}, required=["evidenceId"]),
    ),
    ToolContract(
        name="trace_feature",
        cli_command="trace-feature",
        family="analysis",
        hot=False,
        read_only=True,
        returns_target_content=True,
        description="Trace a user-facing feature across the SQLite relationship graph linking UI triggers, handlers, modules, API calls, and evidence IDs.",
        input_schema=_obj_schema(
            {
                "session_id": {"type": "string", "minLength": 1},
                "feature_query": {"type": "string", "minLength": 1},
                "max_depth": {"type": "integer", "minimum": 1, "maximum": 8},
                "detail": {"type": "string", "enum": ["auto", "summary", "page", "complete"]},
            },
            required=["session_id", "feature_query"],
        ),
        output_schema=_obj_schema({"edgeCount": {"type": "integer"}, "coverage": {"type": "string"}}, required=["edgeCount", "coverage"]),
    ),
    ToolContract(
        name="compare_snapshots",
        cli_command="compare-snapshots",
        family="session",
        hot=False,
        read_only=False,
        returns_target_content=False,
        description="Create, export, import (with SHA-256 tamper verification), or structurally diff immutable session snapshots.",
        input_schema=_obj_schema(
            {
                "action": {"type": "string", "enum": ["create", "export", "import", "diff"]},
                "session_id": {"type": "string"},
                "snapshot_id": {"type": "string"},
                "base_snapshot_id": {"type": "string"},
                "target_snapshot_id": {"type": "string"},
                "file_path": {"type": "string"},
                "label": {"type": "string"},
            },
            required=["action"],
        ),
        output_schema=_obj_schema({"status": {"type": "string"}}, required=["status"]),
    ),
    ToolContract(
        name="generate_blueprint",
        cli_command="generate-blueprint",
        family="reconstruction",
        hot=False,
        read_only=False,
        returns_target_content=True,
        description="Generate traceable component/route/architecture blueprint from retained capture evidence without inventing backend internals.",
        input_schema=_obj_schema(
            {
                "session_id": {"type": "string", "minLength": 1},
                "capture": {"type": "object"},
                "project_dir": {"type": "string"},
                "detail": {"type": "string", "enum": ["auto", "summary", "page", "complete"]},
            },
            required=["session_id"],
        ),
        output_schema=_obj_schema({"evidenceId": {"type": "string"}}, required=["evidenceId"]),
    ),
    ToolContract(
        name="verify_reconstruction",
        cli_command="verify-reconstruction",
        family="verification",
        hot=False,
        read_only=False,
        returns_target_content=False,
        description="Run functional equivalence, design-token/selector alignment, a11y, security redaction, and final quality gates.",
        input_schema=_obj_schema(
            {
                "session_id": {"type": "string", "minLength": 1},
                "original_capture": {"type": "object"},
                "reconstructed_capture": {"type": "object"},
                "expected_routes": {"type": "array", "items": {"type": "string"}},
                "expected_interactions": {"type": "array", "items": {"type": "string"}},
                "strict": {"type": "boolean"},
            },
            required=["session_id", "original_capture", "reconstructed_capture"],
        ),
        output_schema=_obj_schema({"status": {"type": "string"}, "evidenceId": {"type": "string"}}, required=["status", "evidenceId"]),
    ),
)

CONTRACTS_BY_NAME: dict[str, ToolContract] = {c.name: c for c in TOOL_CONTRACTS}
CONTRACTS_BY_CLI: dict[str, ToolContract] = {c.cli_command: c for c in TOOL_CONTRACTS}
HOT_TOOL_NAMES: frozenset[str] = frozenset(c.name for c in TOOL_CONTRACTS if c.hot)


def catalog_payload(contracts: tuple[ToolContract, ...] = TOOL_CONTRACTS) -> list[dict[str, Any]]:
    return [
        {
            "name": c.name,
            "cliCommand": c.cli_command,
            "family": c.family,
            "hot": c.hot,
            "returnsTargetContent": c.returns_target_content,
            "description": c.description,
            "annotations": {
                "readOnlyHint": c.read_only,
                "idempotentHint": c.read_only,
                "openWorldHint": False,
            },
            "inputSchema": c.input_schema,
            "outputSchema": c.output_schema,
        }
        for c in contracts
    ]


def catalog_digest_sha256(contracts: tuple[ToolContract, ...] = TOOL_CONTRACTS) -> str:
    canonical = json.dumps(catalog_payload(contracts), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def validate_tool_arguments(contract: ToolContract, args: Any) -> list[str]:
    """Fail-closed lightweight JSON-Schema validator matching contract definitions."""
    if not isinstance(args, dict):
        return ["arguments must be a JSON object"]
    schema = contract.input_schema
    errors: list[str] = []
    props = schema.get("properties", {})
    required = schema.get("required", [])
    for req in required:
        if req not in args or args[req] is None:
            errors.append(f"missing required property {req!r}")
    if schema.get("additionalProperties") is False:
        unknown = sorted(set(args.keys()) - set(props.keys()))
        if unknown:
            errors.append(f"unexpected properties: {', '.join(unknown)}")
    for k, val in args.items():
        if k not in props:
            continue
        spec = props[k]
        if val is None:
            errors.append(f"{k!r} cannot be null")
            continue
        expected_type = spec.get("type")
        if expected_type == "string":
            if not isinstance(val, str):
                errors.append(f"{k!r} must be string")
            elif spec.get("minLength") and len(val) < int(spec["minLength"]):
                errors.append(f"{k!r} length must be >= {spec['minLength']}")
        elif expected_type == "integer":
            if isinstance(val, bool) or not isinstance(val, int):
                errors.append(f"{k!r} must be integer")
            else:
                if "minimum" in spec and val < int(spec["minimum"]):
                    errors.append(f"{k!r} must be >= {spec['minimum']}")
                if "maximum" in spec and val > int(spec["maximum"]):
                    errors.append(f"{k!r} must be <= {spec['maximum']}")
        elif expected_type == "boolean":
            if not isinstance(val, bool):
                errors.append(f"{k!r} must be boolean")
        elif expected_type == "array":
            if not isinstance(val, list):
                errors.append(f"{k!r} must be array")
        elif expected_type == "object":
            if not isinstance(val, dict):
                errors.append(f"{k!r} must be object")
        if "enum" in spec and val not in spec["enum"]:
            errors.append(f"{k!r} must be one of {spec['enum']}")
    return errors


def render_mcp_tools_markdown() -> str:
    """Generate MCP_TOOLS.md directly from TOOL_CONTRACTS (single source of truth)."""
    digest = catalog_digest_sha256()
    lines = [
        "# DeepCloner MCP Tools & Shared Contract Reference",
        "",
        f"- **Catalog Digest (SHA-256)**: `{digest}`",
        f"- **Total Contracts**: `{len(TOOL_CONTRACTS)}`",
        f"- **Hot Startup Tools (`profile=hot-cold`)**: `{len(HOT_TOOL_NAMES)}` (`{', '.join(sorted(HOT_TOOL_NAMES))}`)",
        "- **Default Transport**: Local `stdio` JSON-RPC 2.0 (`python scripts/mcp_server.py` or `python scripts/deepcloner_cli.py mcp-serve`)",
        "",
        "| Tool Name | CLI Command | Family | Startup Profile | Target Content Provenance | Read-Only |",
        "|---|---|---|---|---|---|",
    ]
    for c in TOOL_CONTRACTS:
        lines.append(
            f"| `{c.name}` | `{c.cli_command}` | `{c.family}` | "
            f"{'hot' if c.hot else 'cold (via `discover_tools`)'} | "
            f"{'untrusted-framed' if c.returns_target_content else 'internal'} | `{c.read_only}` |"
        )
    lines.append("")
    lines.append("## Detailed Contract Specifications")
    lines.append("")
    for c in TOOL_CONTRACTS:
        lines.extend([
            f"### `{c.name}` (`cli: {c.cli_command}`)",
            "",
            f"{c.description}",
            "",
            "- **Family**: `" + c.family + "`",
            "- **Required Inputs**: `" + (", ".join(c.input_schema.get("required", [])) or "none") + "`",
            "- **Input Properties**: `" + ", ".join(sorted(c.input_schema.get("properties", {}).keys())) + "`",
            "",
        ])
    return "\n".join(lines)
