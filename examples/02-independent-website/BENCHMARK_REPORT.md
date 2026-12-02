# DeepCloner Benchmark 02 — Independent Generalization Audit

- **Target URL:** `http://127.0.0.1:4180` (`NordicOps Telemetry Portal`)
- **Reconstructed URL:** `http://127.0.0.1:4181` ([reconstructed-app/index.html](file:///C:/Users/Administrator/Downloads/deepcloner-bench/examples/02-independent-website/reconstructed-app/index.html))
- **Fidelity Mode:** `strict`
- **Source Isolation:** Strictly preserved; only the live HTTP target at `http://127.0.0.1:4180` was inspected via Python Playwright.

## Visual Fidelity Results (`COMPONENT_DIFF_REPORT.json`)

Thresholds: `meanNormalizedDiff <= 0.05`, `pixelMismatchRatio <= 0.05`, `windowed SSIM >= 0.95`.

| Profile | Viewport | State | Mean Normalized Diff | Pixel Mismatch Ratio | Windowed SSIM | Status |
| :--- | :--- | :--- | ---: | ---: | ---: | :--- |
| `desktop-chromium` | 1280x800 | `default` | 0.0000 | 0.0000 | 1.0000 | `PASS` |
| `desktop-chromium` | 1280x800 | `filter-degraded` | 0.0000 | 0.0000 | 1.0000 | `PASS` |
| `desktop-chromium` | 1280x800 | `modal-open` | 0.0000 | 0.0000 | 1.0000 | `PASS` |
| `mobile-chromium` | 390x844 | `default` | 0.0000 | 0.0000 | 1.0000 | `PASS` |
| `mobile-chromium` | 390x844 | `drawer-open` | 0.0000 | 0.0000 | 1.0000 | `PASS` |

## Functional E2E, i18n & Strict Fidelity Results

| Check | Result | Details |
| :--- | :--- | :--- |
| `filter_tabs` | `PASS` | `All Clusters` (4), `Degraded` (2), `Healthy` (2) update `.cluster-row` and `#visible-count` |
| `search_filter` | `PASS` | Query `"oslo"` filters to `1 cluster` (`oslo-core-1`); clearing restores `4 clusters` |
| `modal_open_close` | `PASS` | Clicking `Inspect` opens `#detail-modal` with cluster details; `#modal-close` hides it |
| `mobile_drawer_toggle` | `PASS` | `#menu-toggle` toggles `#nav-drawer.is-open` and `aria-expanded` at `390x844` |
| `strict_fidelity.validate_strict_fidelity_html` | `PASS` | Zero unobserved visible UI controls |
| `check_i18n.check` | `PASS` | `src/locales/en.json` valid, loaded via `src/i18n/i18n.js` |
| `evidence_completeness.evaluate_completeness` | `PASS` | 5/5 records complete |
| `asset_pipeline.build_asset_manifest` | `PASS` | `logo.svg` reused verbatim (`AUTHORIZED_OWNER`, SHA-256 verified) |

## Repair Loop (`REPAIR_TASKS.json` & `REPAIR_HISTORY.json`)

- **Iterations Run:** `0` (`PASS_ON_FIRST_VERIFICATION`)
- **Repair Tasks Generated:** `0` across `0` failing screens.

## Quality Gate & Honest Assessment (`quality-gate.json`)

- **`visualFunctionalGate`:** `PASS` (all 5 visual pairs, 4 E2E flows, strict fidelity, and i18n checks passed).
- **`aggregate_final_gate` (`quality-gate.json`):** `BLOCKED`
  - `visualAndFunctional`: `PASS`
  - `evidenceCompleteness`: `PASS`
  - `assetAuthorization`: `PASS`
  - `accessibility`: `BLOCKED` (external `axe` report not generated in this local audit)
  - `performance`: `BLOCKED` (external `lhci` manifest not generated in this local audit)
  - `security`: `BLOCKED` (external `security` gate report not generated in this local audit)
- **Stage 1 Tooling Note:** `node scripts/access_assess.mjs` failed because Node-side `playwright` package is not installed in the skill directory; live reachability and scope assessment were performed via Python Playwright (`C:\Users\Administrator\Downloads\deepcloner-repo\.venv\Scripts\python.exe`).
