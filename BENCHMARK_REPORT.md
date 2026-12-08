# DeepCloner Benchmark & Token Optimization Report (v2.0.0)

## 1. Benchmark Separation Policy

DeepCloner strictly separates **Synthetic Component Benchmarks** (`benchmark/run_benchmarks.py`) from **Independent Source-Isolated Website Reconstruction Benchmarks** (`benchmark/independent_benchmark.py`). Zero HTML/CSS template generators are shared between reference fixtures and reconstructed sites in `independent_benchmark.py`, and `--mode release` (default) exits nonzero on any failure.

---

## 2. Independent Multi-Archetype Reconstruction Benchmark (`benchmark/independent_benchmark.py`)

Evaluated locally in fail-closed `--mode release` against 4 independent source-isolated reference fixtures across **Desktop (`1280x800`)** and **Mobile (`412x915` Android / `390x844` iPhone)** on Chromium, Firefox, and WebKit, reconstructing strictly from captured authorized evidence (`DeepClonerStore` + Mode A tokens + static Babel AST + 2-click cyclic interaction DOM deltas), plus a dedicated audit on a **previously unseen dynamic form/calculation/validation fixture (`unseen_invoice_calc`)**:

| Archetype (`appId`) | Kind | Route Coverage | Auth Boundary | Desktop Chromium SSIM / px | Mobile Chromium SSIM / px | Desktop Firefox SSIM / px | Mobile WebKit SSIM / px | Functional Equiv & A11y | Overall |
|---|---|---|---|---|---|---|---|---|---|
| `portal` | Enterprise interactive portal | `1.0` (`2/2`) | N/A | `1.0` / `0.0` | `1.0` / `0.0` | `0.9947`–`0.9963` / `<=0.0016` | `1.0` / `0.0` | `uiStateReplay: PASS`, `functionalEquivalence: REPLAY_ONLY`, `businessLogic: UNSUPPORTED`, A11y `PASS` | **PASS** (Layout/Replay) |
| `spa_tabs` | Multi-tab / filter SPA | `1.0` (`2/2`) | N/A | `1.0` / `0.0` | `1.0` / `0.0` | `0.9944`–`0.9956` / `<=0.0020` | `1.0` / `0.0` | `uiStateReplay: PASS`, `functionalEquivalence: REPLAY_ONLY`, `businessLogic: UNSUPPORTED`, A11y `PASS` | **PASS** (Layout/Replay) |
| `multilingual_ssr` | Bilingual LTR + RTL (`/ar.html`) | `1.0` (`2/2`) | N/A | `1.0` / `0.0` | `1.0` / `0.0` | `>=0.995` / `<=0.002` | `1.0` / `0.0` | `functionalEquivalence: PASS` (Static), A11y `PASS` | **PASS** |
| `auth_guarded` | Authenticated 403 boundary | `1.0` (`1/1` public) | `/dashboard.html` HTTP 403 preserved | `1.0` / `0.0` | `1.0` / `0.0` | `1.0` / `0.0` | `1.0` / `0.0` | `functionalEquivalence: PASS` (Static + Auth Gate), A11y `PASS` | **PASS** |

- **Negative Control (`break_visual=True`)**: Deliberately broken reconstruction detected cleanly as **`FAIL`** (`negativeControlRejected: true`, `brokenPixelMismatch: 0.7931`, `brokenSsim: 0.6067`).
- **Previously Unseen Dynamic Logic Audit (`unseen_invoice_calc`)**: Repeated toggle (`#toggle-tax`) replayed identically (`RECORDED_UI_STATE_REPLAY`), while unseen parameterized calculation (`qty=7`, `tier=enterprise`) and client validation error state (`qty=0`) honestly reported **`dynamicBusinessLogicEquivalence: "UNSUPPORTED"`** (`unsupportedCapabilities: ["parameterized_input_calculation", "client_input_validation_error_states"]`, `honestUnsupportedReported: true`).
- Report artifact: [benchmark/results/independent/independent-benchmark-report.json](benchmark/results/independent/independent-benchmark-report.json).

---

## 3. Measured Payload Size & Token Optimization (`benchmark/run_token_benchmark.py`)

Byte counts are exact compact canonical UTF-8 JSON bytes. Token figures below use conservative byte-based estimates (`bytes / 3`, labeled `measurementMethod: "byte_estimate_div3"`, `estimated: true`); exact BPE counts via `tiktoken` (`cl100k_base`) run automatically when `tiktoken` is installed (`tokenizerStatus: "NOT_AVAILABLE"` in this environment):

| Scenario | Raw Bytes | Optimized Bytes | Byte Reduction | Est. Tokens (`bytes/3`) | Actual `tiktoken` | Notes |
|---|---:|---:|---:|---:|---|---|
| `large_dom_summary_vs_raw` | 79,123 | 1,368 | **98.27%** | 26,375 -> 456 | `NOT_AVAILABLE` | Retained in SQLite/blobs |
| `large_dom_page_10_vs_raw` | 79,123 | 3,664 | **95.37%** | 26,375 -> 1,222 | `NOT_AVAILABLE` | Paginated `offset`/`limit=10` |
| `large_dom_feature_scoped_vs_raw` | 79,123 | 4,377 | **94.47%** | 26,375 -> 1,459 | `NOT_AVAILABLE` | Filtered by `feature_filter=checkout` |
| `js_ast_30_modules_summary_vs_raw` | 107,730 | 3,550 | **96.70%** | 35,910 -> 1,184 | `NOT_AVAILABLE` | Repeat hit `cacheHitOnRepeat: true` |
| `mcp_catalog_hot_cold_vs_full` | 12,565 | 4,862 | **61.31%** | 4,189 -> 1,621 | `NOT_AVAILABLE` | 5 hot tools vs 14 full tools |

Source artifact: [benchmark/results/token-optimization-results.json](benchmark/results/token-optimization-results.json).

---

## 4. Historical & Synthetic Benchmarks (Separated)

- **Synthetic Component Suite (`benchmark/run_benchmarks.py`, `benchmarkKind: synthetic_component_pipeline`)**: Validates component-level repair loops and pipeline schemas across 10 archetypes (no hardcoded pre-repair `PASS` values).
- **Existing Standalone Benchmarks Preserved**: `examples/01-saucedemo-regen/` (`25/25 PASS`) and `examples/02-independent-website/` (NordicOps `9/9 PASS`).
