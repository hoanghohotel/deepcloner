---
name: deepcloner
argument-hint: "<website URL> [--mode=foundation|selective|full|extend] [--fidelity=strict|extended] [--auth=interactive|resume|public]"
user-invocable: true
description: Reusable, platform-independent AI Agent Skill for authorized website inspection, evidence-driven reconstruction, multi-device architecture, localization, visual repair, and independent verification. Trigger when asked to inspect, clone, reproduce, audit, or repair a website by URL.
---

# DeepCloner — Reusable Website Inspection & Reconstruction Skill

**Invocation:** `/deepcloner <TARGET_URL>` (Antigravity, Claude Code, Gemini CLI, Cursor, GitHub Copilot, OpenCode, Grok) or `$deepcloner <TARGET_URL>` (Codex).
**Core Rule:** DeepCloner is website-agnostic and local-first (usable without paid AI APIs). Never invent inaccessible UI, assets, or backend behavior. Never bypass login, CAPTCHA, WAF, or access controls.

## Mandatory 17-Stage Execution Contract

Do NOT skip stages. Load [references/full-fidelity-workflow.md](references/full-fidelity-workflow.md) for detailed commands and schemas.

| Stage | Inputs | Tools / Alternatives | Required Outputs | Acceptance / Gate Condition | On Failure |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Authorization & Scope** | `TARGET_URL`, `--mode`, `--fidelity` | `node scripts/access_assess.mjs` | `access-report.json`, `plan.json` (`scripts/plan.py`) | Permitted host/paths & asset rights defined | `BLOCKED_ACCESS` — stop automation |
| **2. Website Survey** | Permitted URL | Playwright / Browser Companion (`dist/extensions/`) | Initial route/tech/locale observations | Live surface reachable or manual bundle exported | Fallback to `--auth=interactive` or assisted companion |
| **3. Route Discovery** | Survey + nav links | Playwright / `scripts/capture.mjs` | `route-inventory.json` | All in-scope routes/archetypes enumerated | Mark `PARTIAL` if budget expires |
| **4. Independent Device Capture** | `device_profiles.py` | `chromium` (Desktop/Android), `firefox`, `webkit` (iOS/iPadOS) | `multi-device/device-profiles.json`, `layout-strategy.json` | Exact engine per profile; never resize desktop as mobile | `FAIL` if wrong engine used |
| **5. DOM Hierarchy Collection** | Live page per device/state | `evidence_completeness.py` (`BROWSER_COLLECTOR_JS`) | Rendered `domTree` (`nodeId`, `parentId`, semantic roles) | All visible nodes & parent links valid; zero website-hardcoded selectors | Recapture or `BLOCKED` |
| **6. CSS & Layout Evidence** | Live page per device/state | `BROWSER_COLLECTOR_JS` | `computedStyles`, `cssVariables`, `stylesheets`, `boundingBoxes`, `mediaQueries` | Styles, flex/grid, padding/margin, pseudo-elements recorded | Recapture or `BLOCKED` |
| **7. Font, Icon & Asset Inventory** | Observed `img`/`svg`/`@font-face` | `scripts/asset_pipeline.py` | `ASSET_MANIFEST.json` (hashes, dimensions, MIME, license) | Only authorized assets reused; no invented SVGs in `strict` mode | Mark `ASSET_RIGHTS_BLOCKED` |
| **8. Interaction-State Discovery** | Safe UI controls | Playwright triggers / manual capture | `interaction-states.json`, per-state screenshots | Menus, modals, forms, sort/filter states captured | Record `UNOBSERVED` — never invent |
| **9. Evidence Completeness Gate** | All state records | `evidence_completeness.evaluate_completeness()` | `EVIDENCE_COMPLETENESS_REPORT.md`, `evidence-completeness.json` | `status == "PASS"` (all nodes, styles, resources valid) | **BLOCK** code generation until fixed |
| **10. Blueprint & Free AI Bridge** | Reviewed capture JSON | `scripts/blueprint.py`, `scripts/web_ai_bridge.py`, `scripts/validate_ai_output.py` | `blueprint.json`, `routes.mmd`, optional AI draft | Traceable `OBSERVED` IDs; no backend/DB guessing | Reject unvalidated AI output |
| **11. Architecture Selection** | `layout-strategy.json`, `blueprint.json` | `scripts/adaptive_ui.py`, `scripts/edition_boundaries.py` | Architecture & i18n plan (`src/i18n/`, `src/locales/*.json`) | Shared logic/tokens; separate mobile UI only if evidence justifies | Default to `RESPONSIVE_WEB_DESIGN` or `UNKNOWN` |
| **12. Evidence-Driven Reconstruction** | Complete evidence + Blueprint | Host AI agent + `scripts/i18n_scaffold.py` | Generated app source + `src/locales/*.json` | Strict mode: no unobserved UI controls (`strict_fidelity.py`); zero hardcoded UI strings | Reject unobserved UI in `strict` mode |
| **13. Component-Level Verification** | Original + clone screenshots | `scripts/component_visual_diff.py` (windowed SSIM + DPR boxes) | `COMPONENT_DIFF_REPORT.json`, diff PNGs | Identical engine/viewport/DPR; no silent resize or skipped pairs | `FAIL` on dimension/engine mismatch |
| **14. Visual Repair Loop** | Failing `COMPONENT_DIFF_REPORT.json` | `python scripts/visual_repair_loop.py --orig-evidence ... --recon-evidence ... --diff-report ... --out REPAIR_TASKS.json` + host AI agent | `REPAIR_TASKS.json`, `REPAIR_HISTORY.json` (bounded iterations) | Target `meanNormalizedDiff <= 0.05`, `pixelMismatch <= 0.05`, `SSIM >= 0.95` | Report unresolved failures honestly |
| **15. Functional Verification** | Reconstructed app | Playwright E2E + `scripts/check_i18n.py` | E2E & i18n test results | Real interactive flows & locale checks pass | `FAIL` gate |
| **16. Independent Quality Gates** | Actual result JSONs | `component_visual_diff.aggregate_final_gate()`, `scripts/quality_gate.py`, `scripts/verify.py` | `quality-gate.json` (`PASS`/`FAIL`/`BLOCKED`/`NOT_TESTED`) | All required checks (visual, E2E, a11y, perf, security, i18n) `PASS` | **Block release** if any check fails/missing |
| **17. Documentation & Delivery** | Verified artifacts | `CHANGELOG.md`, `BENCHMARK_REPORT.md` | PR + CI artifacts + honest limitations | Separate Skill/Capture/AI/App/Infra quality; no unapproved merge | Keep PR unmerged until owner approves |

## Progressive References & Compatibility
- **References:** [full-fidelity-workflow.md](references/full-fidelity-workflow.md), [modes.md](references/modes.md), [i18n.md](references/i18n.md), [blueprints.md](references/blueprints.md), [access-strategies.md](references/access-strategies.md), [interactive-login.md](references/interactive-login.md), [verification.md](references/verification.md), [ci-quality.md](references/ci-quality.md).
- **Guides:** [English](docs/guide-en.md) | [Tiếng Việt](docs/guide-vi.md) | [简体中文](docs/guide-zh.md).
- **Browser Companion (v1.4.0+):** `python browser-extension/build.py` builds Chrome, Brave, Edge, and unsigned Firefox MV3 packages (`activeTab`, `scripting`, `storage` only).
- **Universal Installer (v1.5.5+):** `python universal_installer.py` supports Antigravity, Codex, Claude Code, Gemini CLI, OpenCode, Cursor, GitHub Copilot, Cline, Windsurf, Qoder, Amp, and Grok Build (`adapters/registry.json`).
