#!/usr/bin/env python3
"""Measured Token Optimization Benchmark Suite for DeepCloner Next Generation.

Compares raw evidence payload delivery (baseline) against DeepCloner Next-Gen
token-optimized delivery (`summary`, `page`, `feature_filter`, `hot-cold` MCP
catalog discovery, and SHA-256 incremental cache reuse).

Explicitly distinguishes conservative byte-based estimates (`bytes / 3`,
`estimated: true`) from exact BPE tokenizer counts (`tiktoken_cl100k_base`
when `tiktoken` is installed, otherwise `"NOT_AVAILABLE"`).
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from deepcloner_core import DeepClonerStore  # noqa: E402
from deepcloner_core.contracts import HOT_TOOL_NAMES, TOOL_CONTRACTS, catalog_payload  # noqa: E402
from deepcloner_core.handlers import ToolDispatcher  # noqa: E402
from deepcloner_core.token_budget import (  # noqa: E402
    canonical_json_bytes,
    estimate_json_tokens,
    measure_actual_tokens,
)
import js_ast_engine  # noqa: E402


def _measure_pair(name: str, raw_obj: Any, opt_obj: Any, *, extras: dict[str, Any] | None = None) -> dict[str, Any]:
    raw_bytes = canonical_json_bytes(raw_obj)
    opt_bytes = canonical_json_bytes(opt_obj)
    raw_est = estimate_json_tokens(raw_obj)
    opt_est = estimate_json_tokens(opt_obj)
    raw_tok = measure_actual_tokens(raw_obj)
    opt_tok = measure_actual_tokens(opt_obj)

    entry: dict[str, Any] = {
        "scenario": name,
        "rawBytes": raw_bytes,
        "optimizedBytes": opt_bytes,
        "byteReductionPercent": round(max(0.0, (1.0 - (opt_bytes / raw_bytes)) * 100.0), 2) if raw_bytes else 0.0,
        "byteEstimatedTokens": {
            "measurementMethod": "byte_estimate_div3",
            "estimated": True,
            "rawEstimatedTokens": raw_est,
            "optimizedEstimatedTokens": opt_est,
            "tokenReductionPercent": round(max(0.0, (1.0 - (opt_est / raw_est)) * 100.0), 2) if raw_est else 0.0,
        },
        "actualTokenizerTokens": {
            "tokenizerMethod": raw_tok["tokenizerMethod"],
            "estimated": raw_tok["estimated"],
            "rawTokens": raw_tok["actualTokenizerTokens"],
            "optimizedTokens": opt_tok["actualTokenizerTokens"],
            "tokenReductionPercent": (
                round(max(0.0, (1.0 - (opt_tok["actualTokenizerTokens"] / raw_tok["actualTokenizerTokens"])) * 100.0), 2)
                if raw_tok["actualTokenizerTokens"] and opt_tok["actualTokenizerTokens"] is not None
                else None
            ),
        },
        # Backward-compatible flat keys clearly labeled as byte-based estimates:
        "rawEstimatedTokens": raw_est,
        "optimizedEstimatedTokens": opt_est,
        "tokenReductionPercent": round(max(0.0, (1.0 - (opt_est / raw_est)) * 100.0), 2) if raw_est else 0.0,
    }
    if extras:
        entry.update(extras)
    return entry


def run_token_benchmark() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as td:
        store = DeepClonerStore(td)
        sid = store.create_session("https://shop.example.com/", mode="full")["session_id"]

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
        dom_summary = store.inspect_evidence_view(ev_dom["evidenceId"], detail="summary")
        dom_page = store.inspect_evidence_view(ev_dom["evidenceId"], detail="page", collection_key="nodes", limit=10)
        dom_scoped = store.inspect_evidence_view(ev_dom["evidenceId"], detail="page", collection_key="nodes", feature_filter="checkout", limit=12)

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
        js_summary = dispatcher.dispatch("analyze_javascript", {"session_id": sid, "files": js_files, "detail": "summary"})
        js_cached = dispatcher.dispatch("analyze_javascript", {"session_id": sid, "files": js_files, "detail": "summary"})

        full_schemas = catalog_payload(TOOL_CONTRACTS)
        hot_schemas = [t for t in full_schemas if t["name"] in HOT_TOOL_NAMES]

        scenarios = [
            _measure_pair("large_dom_summary_vs_raw", dom_payload, dom_summary["data"]),
            _measure_pair("large_dom_page_10_vs_raw", dom_payload, dom_page["data"]),
            _measure_pair("large_dom_feature_scoped_vs_raw", dom_payload, dom_scoped["data"]),
            _measure_pair(
                "js_ast_30_modules_summary_vs_raw",
                js_full,
                js_summary["data"],
                extras={"cacheHitOnRepeat": js_cached["cacheHit"]},
            ),
            _measure_pair("mcp_catalog_hot_cold_vs_full", full_schemas, hot_schemas),
        ]

        return {
            "schema": "deepcloner-token-benchmark/v2",
            "bytesPerTokenAssumption": 3,
            "byteEstimateLabel": "Conservative byte-based heuristic (UTF-8 compact JSON bytes / 3)",
            "tokenizerStatus": measure_actual_tokens("probe")["tokenizerMethod"],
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
