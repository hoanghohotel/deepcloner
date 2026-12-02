# DeepCloner v1.6.0 Benchmark 01 — SauceDemo Historical Baseline (`examples/01-saucedemo`, Frozen)

> **Policy Note (Historical Baseline vs Active Release Benchmarks):** This directory is preserved intact as the **historical pre-remediation baseline** (`2/25` visual screens passing, `23/25` failing). It is intentionally frozen so historical failures and evidence remain auditable. Active release validation is executed by the reproducible CI benchmarks [examples/01-saucedemo-regen/](../01-saucedemo-regen/) (25-screen fresh regeneration) and [examples/02-independent-website/](../02-independent-website/) (independent adaptive NordicOps portal).

## 1. Separated Release Gates

| Release Gate | Status | Evidence |
| :--- | :--- | :--- |
| **Gate 1: Skill Contract** | **PASS** | `SKILL.md` defines 17 mandatory stages with progressive disclosure (`references/full-fidelity-workflow.md`). Zero website-specific selectors in `scripts/*.py` (`tests/test_skill_generalization.py`). |
| **Gate 2: Capture Engine** | **PASS** | `scripts/evidence_completeness.py` captures & validates full `domTree` (`nodeId`, `parentId`, styles, `domTruncated`), `loadedFonts`, `images`, `svgs`, and semantic `boundingBoxes`. |
| **Gate 3: Visual Metric** | **PASS** | `scripts/component_visual_diff.py` enforces DPR-scaled bounding boxes, 9x9 windowed SSIM, and fail-closed `evaluate_visual_functional_gate` / `aggregate_final_gate`. |
| **Gate 4: Repair Workflow** | **PASS** | `scripts/visual_repair_loop.py` generates full-DOM and component repair tasks from `domTree`, `computedStyles`, `images`, `svgs`, and diff metrics. |
| **Gate 5: Actual AI Execution** | **NOT_TESTED** (in frozen baseline) | This frozen baseline predates isolated Skill-installed subagent execution; see `examples/01-saucedemo-regen/` and `examples/02-independent-website/`. |
| **Gate 6: Generated App Quality** | **FAIL** | Functional E2E & `check_i18n.py` pass on all 4 profiles, and `desktop-chromium:login` + `desktop-chromium:logged-out` pass (`meanNormalizedDiff=0.0088`, `pixelMismatchRatio=0.0184`, `SSIM=0.9507`), but `23/25` screens fail visual thresholds. |
| **Gate 7: Cross-Website Generalization** | **NOT_TESTED** (in frozen baseline) | `test_capture_and_screenshot_stability` only checks capture/screenshot stability on `tests/fixtures/index.html`; independent website reconstruction is tracked in `examples/02-independent-website/`. |
| **Gate 8: Distribution Compatibility** | **NOT_TESTED** (in frozen baseline) | Verified separately via `scripts/build_distributions.py` and `universal_installer.py` isolated workspace installation. |

## 2. Root-Cause Classification of Benchmark 01 Failures
- **Skill / Capture Engine Deficiencies Resolved**: Added 17-stage `SKILL.md`, removed hardcoded SauceDemo selectors from `scripts/evidence_completeness.py`, added `domTree` node/parent validation, DPR coordinate scaling, windowed SSIM, `ASSET_MANIFEST.json`, `Strict Fidelity Mode`, and generic `visual_repair_loop.generate_repair_tasks(...)`.
- **Remaining App-Level Blockers**: `23/25` SauceDemo screens still exceed strict visual thresholds (`<= 0.05` diff, `<= 0.05` mismatch, `>= 0.95` SSIM). PR #9 remains blocked from merge as Full Fidelity.
