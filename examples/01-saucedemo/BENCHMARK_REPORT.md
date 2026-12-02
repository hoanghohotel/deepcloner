# DeepCloner v1.6.0 Benchmark 01 — SauceDemo (`examples/01-saucedemo`)

## 1. Separated Quality Assessment

| Layer | Status | Evidence |
| :--- | :--- | :--- |
| **DeepCloner Skill Quality** | **PASS** | `SKILL.md` defines 17 mandatory stages with progressive disclosure (`references/full-fidelity-workflow.md`). Zero website-specific selectors in `scripts/*.py` (`tests/test_skill_generalization.py`). |
| **Capture Engine Quality** | **PASS** | `scripts/evidence_completeness.py` captures & validates full `domTree` (`nodeId`, `parentId`, styles, `domTruncated`), `loadedFonts`, `images`, `svgs`, and semantic `boundingBoxes`. |
| **Generalization (Benchmark 02)** | **PASS** | `test_independent_controlled_site_capture_and_visual_diff` validates generic capture & windowed SSIM on unrelated controlled fixture (`tests/fixtures/index.html`). |
| **Generated App Functional & i18n** | **PASS** | All 4 profiles (`desktop-chromium`, `android-phone` on Chromium; `ipad-portrait`, `iphone` on WebKit) pass E2E & `check_i18n.py`. |
| **Generated App Visual Fidelity** | **FAIL** | `desktop-chromium:login` & `desktop-chromium:logged-out` **PASS** (`meanNormalizedDiff=0.0088`, `pixelMismatchRatio=0.0184`, windowed `SSIM=0.9507`); remaining 23 screens **FAIL** (`visual-functional-gate.json`: `FAIL`). |
| **Benchmark Infrastructure** | **PASS** | Simultaneous dual-server capture (`4175` vs `4176`), `--only <profile>:<state>` diagnostic CLI, and fail-closed `aggregate_final_gate(...)`. |

## 2. Root-Cause Classification of Benchmark 01 Failures
- **Skill / Capture Engine Deficiencies Resolved**: Added 17-stage `SKILL.md`, removed hardcoded SauceDemo selectors from `scripts/evidence_completeness.py`, added `domTree` node/parent validation, DPR coordinate scaling, windowed SSIM, `ASSET_MANIFEST.json`, `Strict Fidelity Mode`, and generic `visual_repair_loop.generate_repair_tasks(...)`.
- **Remaining App-Level Blockers**: `23/25` SauceDemo screens still exceed strict visual thresholds (`<= 0.05` diff, `<= 0.05` mismatch, `>= 0.95` SSIM). PR #9 remains blocked from merge as Full Fidelity.
