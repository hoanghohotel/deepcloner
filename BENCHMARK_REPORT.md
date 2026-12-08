# DeepCloner Benchmark & Token Optimization Report (v2.0.0)

## 1. Measured Token Optimization (`benchmark/run_token_benchmark.py`)

Measured locally against `deepcloner_core` using conservative JSON estimation (`ESTIMATED_JSON_BYTES_PER_TOKEN = 3`, matching REA `agentResultBudget`):

| Scenario | Raw Payload Bytes | Raw Est. Tokens | Optimized Bytes | Optimized Est. Tokens | Token Reduction | Notes |
|---|---:|---:|---:|---:|---:|---|
| `large_dom_summary_vs_raw` (240 DOM nodes) | 79,123 | 26,375 | 1,368 | 456 | **98.27%** | Retained in SQLite/blobs; continuation via `parentEvidenceId` |
| `large_dom_page_10_vs_raw` (`limit=10` page) | 79,123 | 26,375 | 3,664 | 1,222 | **95.37%** | Deterministic paginated slice (`offset`/`limit`) |
| `large_dom_feature_scoped_vs_raw` (`feature_filter=checkout`) | 79,123 | 26,375 | 4,377 | 1,459 | **94.47%** | Scoped to target feature nodes only |
| `js_ast_30_modules_summary_vs_raw` (30 JSX modules) | 35,980 | 11,994 | 3,191 | 1,064 | **91.13%** | Second call achieved `cacheHit: true` via SHA-256 index |
| `mcp_catalog_hot_cold_vs_full` (14 contracts vs 5 hot tools) | 12,342 | 4,114 | 4,639 | 1,547 | **62.40%** | Remaining 9 tools loaded on demand via `discover_tools` |

Source artifact: [benchmark/results/token-optimization-results.json](benchmark/results/token-optimization-results.json).

---

## 2. Website Archetype & Historical Benchmarks Preserved

- **10 Website Archetypes (`benchmark/run_benchmarks.py`)**: All `10 / 10` archetypes (`01-landing` through `10-complex-multi-route`) evaluated with `PASS` in [benchmark/regression-report.md](benchmark/regression-report.md).
- **Historical & Real-Site Benchmarks**: `examples/01-saucedemo-regen/` (`25/25 PASS`) and `examples/02-independent-website/` (NordicOps `9/9 PASS`) remain preserved and unchanged.
- **Paid External API Calls**: `0` (all local SQLite, AST, visual SSIM/dHash, MCP stdio, and distribution checks run locally without AI API keys).
