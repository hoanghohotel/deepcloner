# DeepCloner v1.6.0 Benchmark 01 — SauceDemo (`examples/01-saucedemo`)

## 1. Benchmark Scope & Source Isolation
- **Target**: `https://www.saucedemo.com/`
- **Pinned Reference Build**: `https://github.com/saucelabs/sample-app-web` at commit `ea55cbfd6abdc59380ef66a751de11d3e37a2ad2` (MIT License, Copyright (c) 2019 Sauce Labs; preserved in `THIRD_PARTY_NOTICES.md`).
- **Source Isolation**: Reference build served locally in an isolated directory (`http://127.0.0.1:4175`). Reconstruction read **only** captured browser evidence (`evidence/strict-evidence.json`, `evidence/blueprint/`, `evidence/multi-device/`, `evidence/screenshots/original/`).
- **Strict Fidelity Policy**: Internal i18n (`?lang=`, `localStorage`) enabled with zero unobserved UI controls; exact MIT-licensed product images reused (`ASSET_MANIFEST.json`).

---

## 2. Quality Gate Status (`quality-gate.json`)

| Gate | Status | Notes |
| :--- | :--- | :--- |
| **Required Screenshot Pairs (25/25)** | **PASS** | `desktop-chromium` (10), `ipad-portrait` (5), `android-phone` (5), `iphone` (5) — zero missing pairs, zero dimension mismatches. |
| **Evidence Completeness** | **PASS** | `EVIDENCE_COMPLETENESS_REPORT.md`: 25/25 complete records. |
| **Asset Authorization** | **PASS** | `ASSET_MANIFEST.json`: 7/7 `AUTHORIZED_MIT`, 0 `ASSET_RIGHTS_BLOCKED`. |
| **Functional E2E (4 profiles, Chromium + WebKit)** | **PASS** | All 8 flows verified on `desktop-chromium` (`chromium`), `android-phone` (`chromium`), `ipad-portrait` (`webkit`), `iphone` (`webkit`). |
| **i18n Catalog (`scripts/check_i18n.py`)** | **PASS** | `en` (`OBSERVED_SOURCE`), `vi` & `zh-CN` (`PROPOSED_TRANSLATION_UNVERIFIED`). |
| **Visual Fidelity (`<= 0.05` diff & `>= 0.90` SSIM)** | **FAIL** | `0/25` screens currently meet strict thresholds (`avg meanNormalizedDiff = 0.1309`, improved from `0.1748`). See `VISUAL_FIDELITY_REPORT.md` & `REPAIR_HISTORY.json`. |
| **Accessibility (`axe-core`) & Security QA** | **CI** | Executed in `.github/workflows/benchmark-saucedemo.yml` & `.github/workflows/security-qa.yml`. |
| **Overall Benchmark Gate** | **FAIL** | Fail-closed: PR #9 must NOT be merged as Full Fidelity while `visualFidelity` is `FAIL`. |
