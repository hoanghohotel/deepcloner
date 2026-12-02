# DeepCloner Full Fidelity & Visual Repair Workflow (Progressive Reference)

Load this reference during Stages 4–16 of `SKILL.md`.

## 1. Browser Engine & Device Profile Policy
- Always launch the exact `browserEngine` declared in `scripts/device_profiles.py`:
  - `chromium`: `desktop-chromium`, `android-phone`, `android-tablet`
  - `firefox`: `desktop-firefox`
  - `webkit`: `desktop-webkit`, `iphone`, `ipad-portrait`, `ipad-landscape`
- Never describe Chromium with a mobile User-Agent as Safari/WebKit.
- Wait for `document.fonts.ready` and use `reduced_motion="reduce"` for deterministic captures.

## 2. Generic Semantic Component Discovery
Core `scripts/evidence_completeness.py` discovers components using semantic HTML, ARIA landmarks, and repeated-element geometry (`header`, `nav`, `main`, `form`, `aside`/`dialog`/`menu`, `footer`, and repeated card/list containers) rather than website-specific CSS classes.

## 3. Strict Fidelity vs Extended Mode
- `strict` (`scripts/strict_fidelity.py`):
  - Internal i18n (`src/i18n/`, `src/locales/*.json`) is mandatory without injecting unobserved visible language-switcher controls.
  - Only authorized assets in `ASSET_MANIFEST.json` may be reused; never invent substitute SVG illustrations.
- `extended`:
  - Permits documented enhancements (e.g., visible locale switcher or accessibility/UI additions) clearly separated from strict parity metrics.

## 4. Generic Visual Repair Loop (`scripts/visual_repair_loop.py`)
1. Capture original and reconstructed applications simultaneously in the same environment.
2. Run `scripts/component_visual_diff.py` (DPR-scaled bounding boxes + windowed SSIM).
3. Run `python scripts/visual_repair_loop.py --orig-evidence <orig.json> --recon-evidence <recon.json> --diff-report <COMPONENT_DIFF_REPORT.json> --out <REPAIR_TASKS.json>` (or `generate_repair_tasks(...)`) to match full `domTree` nodes, detect missing/extra elements, diff per-element computed styles (`display`, `position`, `height`, `minHeight`, `flexDirection`, `fontFamily`, `fontSize`, `padding`, `margin`, `backgroundColor`, `border`, `box` — catching sticky-footer / `100vh` wrapper divergence across viewports), and diff image/SVG asset references with `evidenceId` / `nodeId`.
4. Apply minimal targeted edits, recapture, record `REPAIR_HISTORY.json`, and verify functional + i18n + accessibility regressions within the iteration budget.

## 5. Fail-Closed Quality Gates
- Separate `evaluate_visual_functional_gate(...)` from `aggregate_final_gate(...)`.
- Never hardcode `PASS` or silently resize mismatched dimensions. Missing result files produce `BLOCKED` or `FAIL`.
