# DeepCloner v1.6.0 Benchmark 01 — SauceDemo (`examples/01-saucedemo`)

## 1. Benchmark Scope & Source Isolation
- **Target**: `https://www.saucedemo.com/`
- **Pinned Reference Build**: `https://github.com/saucelabs/sample-app-web` at commit `ea55cbfd6abdc59380ef66a751de11d3e37a2ad2` (MIT License, Copyright (c) 2019 Sauce Labs; preserved in `THIRD_PARTY_NOTICES.md`).
- **Source Isolation**: The reference build was compiled and served locally in an isolated directory (`http://127.0.0.1:4175`). The reconstruction agent read **only** captured browser evidence (`evidence/observed-catalog.json`, `evidence/blueprint/`, `evidence/multi-device/`, and `evidence/screenshots/original/`) and never read upstream application source code.
- **Synthetic Data Only**: Standard synthetic test accounts (`standard_user` / `secret_sauce`, `locked_out_user`) and synthetic checkout inputs (`QA Tester`, `94107`).

---

## 2. Classification of Findings (OBSERVED / INFERRED / PROPOSED / UNKNOWN)

| Category | Status | Details |
| :--- | :--- | :--- |
| **Routes & Navigation** | `OBSERVED` | 7 routes captured in `evidence/blueprint/blueprint.json` and `routes.mmd`: `/`, `/inventory.html`, `/inventory-item.html`, `/cart.html`, `/checkout-step-one.html`, `/checkout-step-two.html`, `/checkout-complete.html`. |
| **Product Catalog (6 items)** | `OBSERVED` | Names, descriptions, and prices captured from live DOM in `evidence/observed-catalog.json`. |
| **Layout Strategy** | `OBSERVED` | `evidence/multi-device/layout-strategy.json` classifies `RESPONSIVE_WEB_DESIGN` across 4 independent device contexts (`desktop-chromium`, `ipad-portrait`, `android-phone`, `iphone`) — no separate mobile codebase or mobile subdomain observed. |
| **Client-side State & Tax** | `INFERRED` | Cart persistence, sort order, and 8% tax calculation inferred from observed UI transitions and checkout totals. |
| **Original Backend / DB** | `UNKNOWN` | Frontend observations do not reveal any private backend or database; reconstructed app uses client-side `localStorage` state. |
| **Multilingual Translations** | `PROPOSED` | `src/locales/en.json` is `OBSERVED_SOURCE`; `src/locales/vi.json` and `src/locales/zh-CN.json` are `PROPOSED_TRANSLATION_UNVERIFIED` (recorded in `src/i18n/catalog-meta.json`). |

---

## 3. Multi-Device Survey & Functional E2E Results

Executed via `examples/01-saucedemo/tests/run_benchmark_qa.py` against the reconstructed app (`http://127.0.0.1:4176`):

| Device Profile | Capture Source | Viewport | Flows Verified | Horizontal Overflow | Result |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `desktop-chromium` | `emulated` | `1440x900` | Login (`locked_out_user` + `standard_user`), Inventory (6 items), Sort (`lohi`/`hilo`), Detail, Cart, Locale Switch (`en`/`vi`/`zh-CN`), Checkout (Step 1 validation + Step 2 + Complete), Burger Menu, Logout | None | **PASS** |
| `ipad-portrait` | `emulated` | `820x1180` (2x DPR) | Login, Inventory, Sort, Detail, Cart | None | **PASS** |
| `android-phone` | `emulated` | `412x915` (2.625x DPR) | Login, Inventory, Sort, Detail, Cart | None | **PASS** |
| `iphone` | `emulated` | `390x844` (3x DPR) | Login, Inventory, Sort, Detail, Cart | None | **PASS** |

---

## 4. Visual Comparison Summary (`evidence/visual-diff-summary.json`)

25 original vs. reconstructed screenshot pairs were captured and diffed (`evidence/screenshots/diffs/`):
- **Desktop (`desktop-chromium`, 1440×900)**: `meanNormalizedDiff` ranges from **`0.0426`** (`checkout-complete.png`) and **`0.0464`** (`checkout-step-two.png`) to **`0.1837`** (`product-detail.png`) and **`0.2326`** (`menu-open.png`).
- **Reason for non-zero pixel diff**: Clean-room reconstruction uses original inline SVG product illustrations (`src/data/catalog.mjs`) rather than copying upstream product photographs, plus WCAG 2 AA accessible styling and a visible `<select id="locale-switcher">` control.

---

## 5. Quality Gates & Honest Limitations

| Gate | Status | Notes |
| :--- | :--- | :--- |
| **JS Syntax (`node --check`)** | **PASS** | 5 `.mjs` modules verified locally and in CI. |
| **i18n Catalog (`scripts/check_i18n.py`)** | **PASS** | `en`, `vi`, `zh-CN` keys 100% consistent; `vi`/`zh-CN` labeled `PROPOSED_TRANSLATION_UNVERIFIED`. |
| **Playwright Functional E2E (4 profiles)** | **PASS** | Executed locally (`run_benchmark_qa.py`) and in `.github/workflows/benchmark-saucedemo.yml`. |
| **Accessibility (`axe-core`) & Lighthouse CI** | **CI** | Executed in `.github/workflows/benchmark-saucedemo.yml` on GitHub Actions (`ubuntu-24.04`). |
| **Security QA (Gitleaks, Semgrep, Trivy, CodeQL)** | **CI** | Executed automatically on PR via `.github/workflows/security-qa.yml`. |
| **Physical Hardware Devices** | **NOT_TESTED** | Only emulated browser profiles (`captureSource: "emulated"`) were executed. |
