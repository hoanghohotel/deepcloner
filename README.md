# DeepCloner v2.0.0 — Next-Generation Evidence-First Website Analysis & Reconstruction Platform

DeepCloner is a local-first, website-agnostic AI Skill, Unified CLI (`scripts/deepcloner_cli.py`), and `stdio` MCP Server (`scripts/mcp_server.py`) for Codex, Claude Code, Gemini CLI, Cursor, GitHub Copilot, Antigravity, OpenCode, Cline, Windsurf, Qoder, Amp, and Grok Build. Modes: `foundation`, `selective`, `full`, `extend`. Architectural patterns for retained SQLite snapshots, progressive `hot-cold` MCP discovery, token budgets, and static JS graph semantics adapt MIT-licensed concepts from [morluto/rea](https://github.com/morluto/rea). It does **not** evade logins, CAPTCHA, MFA, or WAF controls.

- **Next-Gen Docs**: [GAP_ANALYSIS.md](GAP_ANALYSIS.md) | [ARCHITECTURE.md](ARCHITECTURE.md) | [MCP_TOOLS.md](MCP_TOOLS.md) | [MIGRATION_GUIDE.md](MIGRATION_GUIDE.md) | [SECURITY_REPORT.md](SECURITY_REPORT.md) | [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md)

## Full documentation (3 languages)
- [English — Complete guide](docs/guide-en.md)
- [Tiếng Việt — Hướng dẫn chi tiết](docs/guide-vi.md)
- [简体中文 — 详细指南](docs/guide-zh.md)

## Install

```bash
python install.py --platform all --project /path/to/project
python install.py --platform all --project /path/to/project --force  # upgrade, retains backup
```

Use `/deepcloner https://example.com --mode=foundation --inspect=assisted` in supported slash-command clients, or `$deepcloner https://example.com` in Codex. Skill flags are interpreted by the agent and are **not guaranteed to be parsed as CLI flags** on every platform.

## New in v1.5.1 — I18n-first, no hardcoded UI language

All generated sites/apps must separate visible UI strings into locale catalogs. Original website languages are recorded as *observations*, not authoritative translation equivalence. The user selects source/default and target locales. No auto-translated strings are fabricated.

```bash
python scripts/i18n_catalog.py reviewed-capture.json --out my-i18n --source-locale vi --target-locales en,zh-CN --reviewed-text
python scripts/check_i18n.py --dir my-i18n/locales --source-locale vi
```

The `--reviewed-text` flag is an explicit privacy acknowledgement. The generator extracts only a limited set of visible UI strings; source catalog keys require review and semantic renaming; target values are `null` pending translation, and `check_i18n.py` blocks incomplete catalogs. Use [the full i18n contract](references/i18n.md) for locale switch, ICU plural formatting, RTL, metadata, mobile and APIs. Browser Companion now records `html[lang]` / direction / hreflang hints. No AI API required.

## New in v1.5 — Blueprint + free AI web bridge

```bash
python scripts/blueprint.py reviewed-capture.json --out my-blueprint
python scripts/web_ai_bridge.py my-blueprint/blueprint.json --out ai-prompts
python scripts/validate_ai_output.py --blueprint my-blueprint/blueprint.json --result response.json
```

This workflow uses ChatGPT/Claude/Gemini web **manually**, with no paid API key. Only conservative observed evidence is extracted. There is no automatic semantic understanding, proven workflow graph, backend reconstruction, or diagram-design HTML renderer. See [CHANGELOG](CHANGELOG.md) and [blueprint rules](references/blueprints.md).

## Tools

```bash
# npm install playwright && npx playwright install chromium
node scripts/access_assess.mjs https://example.com --out access-report.json
node scripts/browser_session.mjs https://example.com --auth interactive
node scripts/capture.mjs https://example.com --out captures --viewport 1440x900
# Load extension/ as an unpacked extension in Chrome/Edge for manual evidence capture.
python scripts/import_evidence.py capture.json --out evidence-summary.json
python scripts/import_evidence.py sanitized.har --out har-summary.json
# python -m pip install Pillow
python scripts/visual_diff.py reference.png local.png --out diffs
python scripts/plan.py https://example.com --mode foundation --out run
python scripts/verify.py --run-dir run --mode foundation
```

## Safety, accuracy and actual capabilities
- The browser companion requires a **manual click** per tab/state; it does not crawl or automatically download assets. Visible text and screenshot options are OFF by default. Source capture JSON must be reviewed before upload to an AI service.
- The offline importer writes only safe-ish **metadata summaries**; raw screenshots and browser captures should be reviewed and redacted by their owner. It does not turn metadata into a working clone.
- `access_assess.mjs` is a best-effort single-page heuristic, NOT a permission check or CAPTCHA bypass.
- `browser_session.mjs` opens a separate local Chromium profile, NOT a complete authenticated crawler or confirmed login detector.
- The original `capture.mjs` is passive and bounded; `verify.py` checks evidence paths, PNG integrity, size and exact RGB diff consistency; it is not a vision QA engine.
- When automated collection is forbidden or blocked, stop it; request authorized integration, or use manual/offline evidence **only when permitted**.
- Do not commit browser profiles, raw sensitive HAR, credentials, or private screenshots. Never pretend that unknown routes or popups were inspected.

## Test

```bash
python -m unittest discover -s tests -v
node --check scripts/access_assess.mjs
node --check extension/popup.js
```

## v1.4.0: Chrome / Brave / Edge / Firefox browser companion

Build browser packages (Python 3.9+):

```bash
python browser-extension/build.py --out dist/extensions
```

Load `dist/extensions/chrome` on Chrome, `brave` on Brave, `edge` on Edge. For Firefox load the unpacked Firefox `manifest.json` from `about:debugging`; the Firefox ZIP is unsigned and is not a permanently installable signed XPI.

**Use:** manually log in and open the desired page/popup; click the extension icon → Capture current state; repeat for other states; Review & export (explicit consent); clear local captured evidence when finished. CSS geometry and font metadata are enabled by default; text and screenshots are off by default. URL queries are removed, but exported contents may still contain sensitive data. No background crawler, protected-content bypass, third-party upload or complete automated clone is included.

**Install skill:** `python install.py --platform all --project /your/project --force` (overwrites prior installed skill directories).

## Universal Installer v1.5.3

A new **offline, standard-library Python installer** supports Codex, Claude Code, Gemini CLI, Cursor, GitHub Copilot, Grok, OpenCode, Cline, Windsurf, Amp and Qoder at standard project-level Agent Skills paths. It packages the **unchanged v1.5.1 core skill**. See [INSTALL-UNIVERSAL.md](INSTALL-UNIVERSAL.md) and the VI/ZH versions in `docs/`.

```bash
python universal_installer.py detect --project .
python universal_installer.py install --platform codex,claude,gemini,opencode --project . --dry-run
python universal_installer.py install --platform codex,claude,gemini,opencode --project .
python universal_installer.py doctor --platform codex,claude,gemini,opencode --project .
```

The installer **does not** install native marketplace plugins. Do not upload this release ZIP to a Codex plugin-upload form; use the corresponding native plugin package or install the skill into your project.

## CI Quality Gate add-on

See [CI validation](CI-VALIDATION.md), [CI contract](references/ci-quality.md), and guides [VI](docs/ci-quality-vi.md), [EN](docs/ci-quality-en.md), [中文](docs/ci-quality-zh.md). Two workflows: skill repository CI and application templates in `ci-templates/node-web/`. Original engine versions unchanged.

## GitHub source export

See [GITHUB-QUICKSTART.md](GITHUB-QUICKSTART.md) for a clean repository import, Actions run and audit handoff. Build outputs are regenerated by CI.

## 1.5.3 audit candidate

See `AUDIT-1.5.3.md` for findings, changes, and outstanding verification. The legacy `install.py` delegates to the Universal Installer; native Gemini slash-command adapters are no longer automatically written. Restart the agent and verify discovery. Upgrades retain hidden `.deepcloner-backup-*` directories; review and move/archive them outside skill discovery roots before deleting.
