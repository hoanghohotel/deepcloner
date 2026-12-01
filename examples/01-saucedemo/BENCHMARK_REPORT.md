# DeepCloner v1.6.0 Benchmark 01 — SauceDemo (`examples/01-saucedemo`)

## 1. Benchmark Scope & Source Isolation
- **Target**: `https://www.saucedemo.com/`
- **Pinned Reference Build**: `https://github.com/saucelabs/sample-app-web` at commit `ea55cbfd6abdc59380ef66a751de11d3e37a2ad2` (MIT License, Copyright (c) 2019 Sauce Labs; preserved in `THIRD_PARTY_NOTICES.md`).
- **Simultaneous Capture**: Both `saucelabs/sample-app-web@ea55cbf` (port `4175`) and `examples/01-saucedemo/app` (port `4176`) are captured in the same environment with identical Chromium/WebKit engines.

## 2. Separated Gate Architecture
1. **Visual & Functional Gate (`visual-functional-gate.json`)**:
   - `requiredPairsComplete`: **PASS** (25/25 mandatory pairs)
   - `functionalE2E`: **PASS** (all 4 profiles on real Chromium & WebKit)
   - `i18n`: **PASS** (internal `?lang=` & `localStorage`, zero unobserved UI controls)
   - `visualFidelity`: **FAIL** (`1/25` screens pass strict thresholds: `desktop-chromium:login` **PASS** at `meanNormalizedDiff=0.0088`, `pixelMismatchRatio=0.0184`, windowed `SSIM=0.9507`; remaining 24 screens **FAIL**).
2. **Evidence & Asset Gates**:
   - `evidenceCompleteness` (`evidence/evidence-completeness.json`): **PASS** (25/25 records with DOM tree, computed styles, fonts, bounding boxes).
   - `assetAuthorization` (`ASSET_MANIFEST.json`): **PASS** (7/7 MIT-licensed assets reused verbatim).
3. **Final Aggregated Quality Gate**:
   - Enforced by `component_visual_diff.aggregate_final_gate(...)` consuming actual visual/functional, completeness, asset, `axe-core`, Lighthouse CI, and Security QA results. Missing or failed files fail/block the gate.
   - **PR #9 remains blocked from merge** until all 25 mandatory screens pass strict visual thresholds.
