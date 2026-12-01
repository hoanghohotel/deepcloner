# DeepCloner Visual Fidelity Report — SauceDemo (`examples/01-saucedemo`)

## 1. Execution Method
- **Simultaneous Dual-Server Capture**: Original reference (`saucelabs/sample-app-web@ea55cbf`, port `4175`) and reconstructed app (`examples/01-saucedemo/app`, port `4176`) captured in the exact same browser environment (`document.fonts.ready`, `reduced_motion="reduce"`).
- **Browser Engines**: `chromium` (`desktop-chromium`, `android-phone`) and `webkit` (`ipad-portrait`, `iphone`) via `scripts/device_profiles.py`.
- **Validated Metrics**: `meanNormalizedDiff <= 0.05`, `pixelMismatchRatio <= 0.05`, and windowed `SSIM >= 0.95` (`scripts/component_visual_diff.py`).

## 2. Verified Screen Results (25 Mandatory Pairs in `mandatory-screens.json`)
- **Passed (`1 / 25`)**:
  - `desktop-chromium:login`: **`PASS`** (`meanNormalizedDiff = 0.0088`, `pixelMismatchRatio = 0.0184`, windowed `SSIM = 0.9507`)
- **Failed (`24 / 25`)**:
  - Remaining screens (`desktop-chromium:inventory`, `product-detail`, `cart`, `menu-open`, `checkout-*`, `logged-out`, and `ipad-portrait` / `android-phone` / `iphone` screens) exceed strict thresholds (`COMPONENT_DIFF_REPORT.json`).
- **Visual & Functional Gate (`visual-functional-gate.json`)**: `overallStatus: "FAIL"` (`requiredPairsComplete: PASS`, `functionalE2E: PASS`, `i18n: PASS`, `visualFidelity: FAIL`).
