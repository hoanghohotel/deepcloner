# DeepCloner Benchmark & Token Optimization Report (v2.0.0)

## 1. Benchmark Separation Policy

DeepCloner strictly separates **Synthetic Component Benchmarks** (`benchmark/run_benchmarks.py`) from **Independent Source-Isolated Website Reconstruction Benchmarks** (`benchmark/independent_benchmark.py`). Zero HTML/CSS template generators are shared between reference fixtures and reconstructed sites in `independent_benchmark.py`.

---

## 2. Independent Source-Isolated Reconstruction Benchmark (`benchmark/independent_benchmark.py`)

Evaluated locally with real headless Chromium (Playwright), serving the standalone hand-authored reference app (`benchmark/independent_fixtures/portal/`) on `ref_port` and reconstructing a standalone HTML/CSS app strictly from captured authorized JSON evidence (`DeepClonerStore` + Mode A tokens + static Babel AST) on `recon_port`:

| Dimension | Measured Outcome | Honest Notes & Evidence |
|---|---|---|
| **Source Isolation** | `sourceIsolated: true` | Zero shared template generators or direct filesystem reads of reference fixture |
| **Route Coverage** | **100% (`2/2`)** | Discovered & served `/index.html`, `/catalog.html` |
| **Navigation E2E** | **PASS (`1/1`)** | Clicking `a[href='/catalog.html']` navigated cleanly in Chromium |
| **Visual Accuracy (`/index.html`)** | `SSIM: 0.9981`, `dHash: 0.9688`, `pixelMismatch: 0.0741` (`FAIL > 0.05`) | Diff artifact saved at `benchmark/results/independent/artifacts/diff_home.png` |
| **Visual Accuracy (`/catalog.html`)** | `SSIM: 0.9957`, `dHash: 1.0`, `pixelMismatch: 0.0747` (`FAIL > 0.05`) | Diff artifact saved at `benchmark/results/independent/artifacts/diff_catalog_html.png` |
| **Functional Equivalence** | **FAIL (`1/3` checks)** | Static evidence reconstruction honestly omitted unrecovered client JS handlers (`#toggle-summary` state reveal and `#calc-quote` `$228/mo` calculation reported in `missingFunctionality`) |
| **Accessibility** | **PASS** | Validated via `a11y_perf_intel.analyze_accessibility()` |

Report artifact: [benchmark/results/independent/independent-benchmark-report.json](benchmark/results/independent/independent-benchmark-report.json).

---

## 3. Measured Payload Size & Token Optimization (`benchmark/run_token_benchmark.py`)

Byte counts are exact compact canonical UTF-8 JSON bytes. Token figures below use conservative byte-based estimates (`bytes / 3`, labeled `measurementMethod: "byte_estimate_div3"`, `estimated: true`); exact BPE counts via `tiktoken` (`cl100k_base`) run automatically when `tiktoken` is installed (currently `tokenizerStatus: "NOT_AVAILABLE"` in this environment):

| Scenario | Raw Bytes | Optimized Bytes | Byte Reduction | Est. Tokens (`bytes/3`) | Actual `tiktoken` | Notes |
|---|---:|---:|---:|---:|---|---|
| `large_dom_summary_vs_raw` | 79,123 | 1,368 | **98.27%** | 26,375 -> 456 | `NOT_AVAILABLE` | Retained in SQLite/blobs |
| `large_dom_page_10_vs_raw` | 79,123 | 3,664 | **95.37%** | 26,375 -> 1,222 | `NOT_AVAILABLE` | Paginated `offset`/`limit=10` |
| `large_dom_feature_scoped_vs_raw` | 79,123 | 4,377 | **94.47%** | 26,375 -> 1,459 | `NOT_AVAILABLE` | Filtered by `feature_filter=checkout` |
| `js_ast_30_modules_summary_vs_raw` | 100,766 | 3,450 | **96.58%** | 33,589 -> 1,150 | `NOT_AVAILABLE` | Repeat hit `cacheHitOnRepeat: true` |
| `mcp_catalog_hot_cold_vs_full` | 12,342 | 4,639 | **62.41%** | 4,114 -> 1,547 | `NOT_AVAILABLE` | 5 hot tools vs 14 full tools |

Source artifact: [benchmark/results/token-optimization-results.json](benchmark/results/token-optimization-results.json).

---

## 4. Historical & Synthetic Benchmarks (Separated)

- **Synthetic Component Suite (`benchmark/run_benchmarks.py`, `benchmarkKind: synthetic_component_pipeline`)**: Validates component-level repair loops and pipeline schemas across 10 archetypes (no longer hardcoding pre-repair `PASS` values).
- **Existing Standalone Benchmarks Preserved**: `examples/01-saucedemo-regen/` (`25/25 PASS`) and `examples/02-independent-website/` (NordicOps `9/9 PASS`).
