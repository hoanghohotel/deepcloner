# DeepCloner Visual Fidelity Report — SauceDemo (`examples/01-saucedemo`)

## 1. Summary
- **Mode**: `strict` (`scripts/strict_fidelity.py` — no unobserved `locale-switcher` UI, no invented SVG product placeholders)
- **Browser Engines**: `chromium` (`desktop-chromium`, `android-phone`) and `webkit` (`ipad-portrait`, `iphone`) via `scripts/device_profiles.py`
- **Asset Authorization**: 7/7 MIT-licensed assets reused verbatim (`ASSET_MANIFEST.json`: `AUTHORIZED_MIT`)
- **Evidence Completeness**: `PASS` (25/25 records in `EVIDENCE_COMPLETENESS_REPORT.md`)
- **Visual Quality Gate**: **`FAIL`** (`0/25` screens satisfy `meanNormalizedDiff <= 0.05` AND `ssim >= 0.90`; `quality-gate.json` = `FAIL`)
- **Functional E2E & i18n**: **`PASS`** across all 4 device profiles

---

## 2. Before-and-After Remediation Comparison

| Metric | v1 Baseline (`1d98d6ca`) | Strict Fidelity Remediated | Delta |
| :--- | :--- | :--- | :--- |
| **Average `meanNormalizedDiff`** (top failing baseline set vs full 25) | `0.1748` | `0.1309` | **`-0.0439` (-25.1%)** |
| **Browser Engines Used** | Chromium for all 4 profiles | Chromium (`desktop-chromium`, `android-phone`) + WebKit (`ipad-portrait`, `iphone`) | **Engine-accurate** |
| **Product Images** | Invented inline SVGs | Exact MIT-licensed JPEGs (`ASSET_MANIFEST.json`) | **Authorized** |
| **Unobserved UI Controls** | Visible `<select id="locale-switcher">` | Removed in `strict` mode (internal `?lang=` / `localStorage` preserved) | **Compliant** |
| **Strict Visual Gate** | Hardcoded `PASS` | Enforced `FAIL` (`0/25` <= 0.05 & SSIM >= 0.90) | **Fail-closed** |

---

## 3. Remaining Visual Gaps (Honest Blockers)
- Remaining `meanNormalizedDiff` (`~0.1309` average) is driven by:
  1. External webfont (`DM Sans`) vs system fallback metrics and exact padding/line-height offsets on `.login-box`, `.inventory_item_description`, and `.footer`.
  2. Minor vertical positioning differences on `product-detail` and `checkout-*` footer placement.
- **Release Gate Decision**: **BLOCKED / DO NOT MERGE PR #9 AS FULL FIDELITY** until remaining component-level layout/typography diffs are brought within `<= 0.05` `meanNormalizedDiff` and `>= 0.90` `ssim`.
