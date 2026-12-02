# DeepCloner Fresh SauceDemo Regeneration Benchmark Report (`01-saucedemo-regen`)

## 1. Execution Summary
- **Target URL**: `http://127.0.0.1:4182` (live Playwright inspection only; strictly source-isolated)
- **Reconstructed URL**: `http://127.0.0.1:4183`
- **Fidelity Mode**: `strict` (`src/i18n/` + `src/locales/en.json`, zero unobserved UI controls, zero invented SVGs)
- **Device Profiles**: `desktop-chromium` (`1280x800`, `chromium`, DPR `1.0`) and `mobile-chromium` (`390x844`, `chromium`, DPR `1.0`, `hasTouch=true`)
- **Thresholds**: `meanNormalizedDiff <= 0.05`, `pixelMismatchRatio <= 0.05`, `windowed SSIM >= 0.95`

## 2. Evidence & Asset Gates
- **Evidence Completeness**: `PASS` (`12 / 12` records complete across `desktop-chromium` and `mobile-chromium` for all 6 states) — [EVIDENCE_COMPLETENESS_REPORT.md](file:///C:/Users/Administrator/Downloads/deepcloner-bench/examples/01-saucedemo-regen/evidence/EVIDENCE_COMPLETENESS_REPORT.md)
- **Asset Authorization**: `PASS` (`8 / 8` authorized assets reused verbatim; `0` blocked) — [ASSET_MANIFEST.json](file:///C:/Users/Administrator/Downloads/deepcloner-bench/examples/01-saucedemo-regen/ASSET_MANIFEST.json)
- **i18n Catalog Check**: `PASS` (`src/locales/en.json` validated via `check_i18n.py`)
- **Strict Fidelity HTML Check**: `PASS` (`validate_strict_fidelity_html` reported 0 violations)

## 3. Visual Repair Loop Summary
- **Iteration 0 (Initial Pass)**: `9 / 12` screens passed; `3` failed (`desktop-chromium:inventory`, `desktop-chromium:menu-open`, `mobile-chromium:inventory`), `beforeAvgMeanDiff = 0.0322`.
  - `visual_repair_loop.py` generated `276` repair tasks across the 3 failing screens in [REPAIR_TASKS.json](file:///C:/Users/Administrator/Downloads/deepcloner-bench/examples/01-saucedemo-regen/REPAIR_TASKS.json).
- **Iteration 1 Repairs Applied**:
  1. Removed duplicate `inventory_container` class from outer `[data-test='inventory-container']` wrapper (eliminated 40px vertical shift on desktop and mobile inventory).
  2. Removed unobserved `.bm-overlay` element from `renderHeader()` (eliminated grey overlay in `desktop-chromium:menu-open`).
  3. Added `width: 100%; height: 100%;` to `img.bm-icon` to match the `20x20` container box.
  4. Fixed literal currency symbol in `src/locales/en.json` for `checkout2.itemTotal`, `checkout2.tax`, and `checkout2.total` (`$${amount}`).
- **Iteration 1 (Post-Repair)**: `12 / 12` screens passed; `afterAvgMeanDiff = 0.0004` — [REPAIR_HISTORY.json](file:///C:/Users/Administrator/Downloads/deepcloner-bench/examples/01-saucedemo-regen/REPAIR_HISTORY.json).

## 4. Per-Screen Visual Metrics (Post-Repair)

| Profile | State | Status | `meanNormalizedDiff` | `pixelMismatchRatio` | `ssim` |
| :--- | :--- | :--- | ---: | ---: | ---: |
| `desktop-chromium` | `login` | `PASS` | `0.0000` | `0.0000` | `1.0000` |
| `desktop-chromium` | `inventory` | `PASS` | `0.0000` | `0.0000` | `1.0000` |
| `desktop-chromium` | `menu-open` | `PASS` | `0.0002` | `0.0023` | `0.9998` |
| `desktop-chromium` | `cart` | `PASS` | `0.0003` | `0.0008` | `0.9982` |
| `desktop-chromium` | `checkout-step-one` | `PASS` | `0.0000` | `0.0000` | `1.0000` |
| `desktop-chromium` | `logged-out` | `PASS` | `0.0000` | `0.0000` | `1.0000` |
| `mobile-chromium` | `login` | `PASS` | `0.0000` | `0.0000` | `1.0000` |
| `mobile-chromium` | `inventory` | `PASS` | `0.0000` | `0.0000` | `1.0000` |
| `mobile-chromium` | `menu-open` | `PASS` | `0.0007` | `0.0076` | `0.9990` |
| `mobile-chromium` | `cart` | `PASS` | `0.0020` | `0.0063` | `0.9848` |
| `mobile-chromium` | `checkout-step-one` | `PASS` | `0.0012` | `0.0038` | `0.9902` |
| `mobile-chromium` | `logged-out` | `PASS` | `0.0000` | `0.0000` | `1.0000` |

## 5. Functional E2E Verification (`7 / 7 PASS`)
- `login_invalid_locked_out`: `PASS`
- `login_valid_standard`: `PASS`
- `inventory_sort_lohi`: `PASS`
- `add_to_cart_and_badge`: `PASS`
- `checkout_flow_e2e`: `PASS`
- `logout_flow`: `PASS`
- `strict_fidelity_html`: `PASS`

## 6. Quality Gates & Honest Blockers
- **`visual-functional-gate.json`**: `PASS` (all 12 required screen pairs, 7 E2E checks, and i18n check passed)
- **`quality-gate.json` (`aggregate_final_gate`)**: `BLOCKED`
  - Passing checks: `visualAndFunctional: PASS`, `evidenceCompleteness: PASS`, `assetAuthorization: PASS`
  - Blocking checks: `accessibility: BLOCKED`, `performance: BLOCKED`, `security: BLOCKED` (no `axe_report_path`, `lighthouse_manifest_path`, or `security_gate_path` was generated in this local Playwright run; fail-closed gate preserved without faking `PASS`).
