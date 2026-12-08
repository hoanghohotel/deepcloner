#!/usr/bin/env python3
"""Measured Token Optimization Benchmark Suite for DeepCloner Next Generation.

Compares raw evidence payload delivery (baseline) against DeepCloner Next-Gen
token-optimized delivery (`summary`, `page`, `feature_filter`, `hot-cold` MCP
catalog discovery, and SHA-256 incremental cache reuse).
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from deepcloner_core import DeepClonerStore, TokenBudgetManager  # noqa: E402
from deepcloner_core.contracts import HOT_TOOL_NAMES, TOOL_CONTRACTS, catalog_payload  # noqa: E402
from deepcloner_core.handlers import ToolDispatcher  # noqa: E402
from deepcloner_core.token_budget import canonical_json_bytes, estimate_json_tokens  # noqa: E402
import js_ast_engine  # noqa: E402


def run_token_benchmark() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as td:
        store = DeepClonerStore(td)
        sid = store.create_session("https://shop.example.com/", mode="full")["session_id"]

        # Scenario 1: Large DOM hierarchy dump (240 nodes)
        dom_payload = {
            "nodes": [
                {
                    "nodeId": f"n{i}",
                    "tag": "button" if i % 12 == 0 else "div",
                    "feature": "checkout" if i < 12 else "product-grid",
                    "classes": ["card", "shadow-sm", "p-4", f"item-{i}"],
                    "text": ("Add to cart checkout flow " if i < 12 else "Catalog card content ") * 6,
                    "style": {"display": "flex", "padding": "16px", "color": "#111827", "backgroundColor": "#ffffff"},
                }
                for i in range(240)
            ]
        }
        ev_dom = store.record_evidence(
            sid, kind="dom_capture", source="dom_inspector", target_ref="/catalog", summary="240 DOM nodes", payload=dom_payload
        )
        raw_dom_bytes = canonical_json_bytes(dom_payload)
        raw_dom_tokens = estimate_json_tokens(dom_payload)
        dom_summary = store.inspect_evidence_view(ev_dom["evidenceId"], detail="summary")
        dom_page = store.inspect_evidence_view(ev_dom["evidenceId"], detail="page", collection_key="nodes", limit=10)
        dom_scoped = store.inspect_evidence_view(ev_dom["evidenceId"], detail="page", collection_key="nodes", feature_filter="checkout", limit=12)

        # Scenario 2: Multi-file JS bundle AST + dependency graph (30 modules)
        js_files = [
            {
                "path": f"src/features/mod_{i}.jsx",
                "content": (
                    "import React, { useState } from 'react';\n"
                    f"import {{ helper{i} }} from './mod_{(i + 1) % 30}';\n"
                    f"export function Widget{i}({{ item, onSelect }}) {{\n"
                    "  const [open, setOpen] = useState(false);\n"
                    f"  const submit = () => fetch('/api/v1/widgets/{i}', {{ method: 'POST' }});\n"
                    f"  return <button onClick={{submit}}>Action {i}</button>;\n"
                    "}\n"
                ),
            }
            for i in range(30)
        ]
        dispatcher = ToolDispatcher(td, profile="hot-cold")
        js_full = js_ast_engine.analyze_javascript_bundle(files=js_files)
        js_full_bytes = canonical_json_bytes(js_full)
        js_full_tokens = estimate_json_tokens(js_full)
        js_summary = dispatcher.dispatch("analyze_javascript", {"session_id": sid, "files": js_files, "detail": "summary"})
        js_cached = dispatcher.dispatch("analyze_javascript", {"session_id": sid, "files": js_files, "detail": "summary"})

        # Scenario 3: MCP Tool Catalog startup context (`full` vs `hot-cold`)
        full_schemas = catalog_payload(TOOL_CONTRACTS)
        hot_schemas = [t for t in full_schemas if t["name"] in HOT_TOOL_NAMES]
        full_cat_tokens = estimate_json_tokens(full_schemas)
        hot_cat_tokens = estimate_json_tokens(hot_schemas)
        cat_reduction = round((1.0 - (hot_cat_tokens / full_cat_tokens)) * 100.0, 2)

        scenarios = [
            {
                "scenario": "large_dom_summary_vs_raw",
                "rawBytes": raw_dom_bytes,
                "rawEstimatedTokens": raw_dom_tokens,
                "optimizedBytes": dom_summary["deliveredBytes"],
                "optimizedEstimatedTokens": dom_summary["estimatedDeliveredTokens"],
                "tokenReductionPercent": dom_summary["tokenReductionPercent"],
            },
            {
                "scenario": "large_dom_page_10_vs_raw",
                "rawBytes": raw_dom_bytes,
                "rawEstimatedTokens": raw_dom_tokens,
                "optimizedBytes": dom_page["deliveredBytes"],
                "optimizedEstimatedTokens": dom_page["estimatedDeliveredTokens"],
                "tokenReductionPercent": dom_page["tokenReductionPercent"],
            },
            {
                "scenario": "large_dom_feature_scoped_vs_raw",
                "rawBytes": raw_dom_bytes,
                "rawEstimatedTokens": raw_dom_tokens,
                "optimizedBytes": dom_scoped["deliveredBytes"],
                "optimizedEstimatedTokens": dom_scoped["estimatedDeliveredTokens"],
                "tokenReductionPercent": dom_scoped["tokenReductionPercent"],
            },
            {
                "scenario": "js_ast_30_modules_summary_vs_raw",
                "rawBytes": js_full_bytes,
                "rawEstimatedTokens": js_full_tokens,
                "optimizedBytes": js_summary["deliveredBytes"],
                "optimizedEstimatedTokens": js_summary["estimatedDeliveredTokens"],
                "tokenReductionPercent": js_summary["tokenReductionPercent"],
                "cacheHitOnRepeat": js_cached["cacheHit"],
            },
            {
                "scenario": "mcp_catalog_hot_cold_vs_full",
                "rawBytes": canonical_json_bytes(full_schemas),
                "rawEstimatedTokens": full_cat_tokens,
                "optimizedBytes": canonical_json_bytes(hot_schemas),
                "optimizedEstimatedTokens": hot_cat_tokens,
                "tokenReductionPercent": cat_reduction,
            },
        ]

        return {
            "schema": "deepcloner-token-benchmark/v1",
            "bytesPerTokenAssumption": 3,
            "cacheStats": dispatcher.store.cache_stats(),
            "scenarios": scenarios,
        }


def main() -> int:
    res = run_token_benchmark()
    out_path = ROOT / "benchmark" / "results" / "token-optimization-results.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
