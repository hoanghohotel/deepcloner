"""DeepCloner Unified Next-Generation Core Package.

Shared across CLI (`scripts/deepcloner_cli.py`), MCP Server (`scripts/mcp_server.py`),
browser capture tools, JS AST analyzer, and quality gates.
"""
from __future__ import annotations

from .errors import DeepClonerError, ErrorTag
from .snapshots import SnapshotManager, compare_snapshots
from .store import DeepClonerStore, frame_untrusted_payload, scan_prompt_injection
from .token_budget import (
    DEFAULT_AGENT_BYTE_BUDGET,
    ESTIMATED_JSON_BYTES_PER_TOKEN,
    TokenBudgetManager,
    estimate_json_tokens,
)
from .workflow import MODES, STAGES, WorkflowEngine

__all__ = [
    "DEFAULT_AGENT_BYTE_BUDGET",
    "ESTIMATED_JSON_BYTES_PER_TOKEN",
    "MODES",
    "STAGES",
    "DeepClonerError",
    "DeepClonerStore",
    "ErrorTag",
    "SnapshotManager",
    "TokenBudgetManager",
    "WorkflowEngine",
    "compare_snapshots",
    "estimate_json_tokens",
    "frame_untrusted_payload",
    "scan_prompt_injection",
]
