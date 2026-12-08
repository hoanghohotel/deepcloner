# DeepCloner v1.3.0 — Complete User Guide (English)

## 1. Purpose and limitations
DeepCloner is an installable agent skill for Codex, Claude Code, Gemini CLI, Cursor, GitHub Copilot and Grok Build. It helps authorized website inspection and recreation using evidence rather than guesswork. It is **not** a universal website downloader, does not bypass CAPTCHA, WAF, login, rate limits or access restrictions, and cannot guarantee a pixel-perfect result. A page loaded in a browser does not mean automated collection is permitted. Always check asset licensing and the website owner's rules.

## 2. Requirements
- Python 3.10+ (3.11+ recommended), Node.js 20+ recommended.
- For browser automation: run `npm install playwright` and `npx playwright install chromium` in a suitable Node project. Browser launch needs a user desktop session for interactive login.
- For image comparison: `python -m pip install Pillow`.
- Optional: Chrome or Edge desktop for the companion extension. Use only pages you are authorized to inspect.
- Ensure at least a few GB of space for browser profiles/screenshots on large sites.

## 3. Install or upgrade
Extract the downloaded archive and open a terminal in its root, containing `universal_installer.py` (or `install.py` wrapper):

```bash
python universal_installer.py install --platform all --project /path/to/project
python universal_installer.py install --platform all --project /path/to/project --force
python universal_installer.py doctor --platform all --project /path/to/project
```

The second command upgrades installed skill files (retaining a backup of any previous install). The third (`doctor`) verifies file integrity and local runtime dependencies (`Pillow`, `playwright`, `node`). See [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md) for the full 12-platform compatibility matrix and release policy.

Agent invocation varies by client/version. Try `/deepcloner https://example.com` with supported slash skill clients; use `$deepcloner https://example.com` in Codex. If no slash command is discovered, explicitly tell your agent to use the `deepcloner` skill and specify the URL. Restart the agent after installation.

## 4. Choose a scope mode
- **Foundation (default)**: representative page archetypes, layout, design tokens, fonts, navigation and component scaffold. Sampled coverage is NOT exhaustive.
- **Selective**: exact chosen routes only, e.g. `--mode=selective --routes=/home,/projects`.
- **Full**: aim for all authorized observable routes/states within budgets. Blocked surfaces must be reported, never invented.
- **Extend**: build new features on top of the observed foundation; label original features separately from inferred/new work.

You can set `--max-pages=25 --depth=2` in the skill instruction. These flags are agent instruction inputs rather than globally implemented command-line options.

## 5. Choose an inspection strategy
- **Auto**: passive browser capture for publicly accessible or officially permitted automated surfaces.
- **Interactive**: log in manually in a dedicated browser; only automate permitted actions.
- **Assisted**: user operates normal Chrome/Edge and manually captures each page or popup with the companion extension.
- **Offline**: use manually exported evidence; HTML/screenshots may be inspected by the agent subject to access/privacy limits, and the importer summarizes supported JSON/HAR metadata.

Suggested agent inputs:

```text
/deepcloner https://example.com --mode=foundation --inspect=assisted
/deepcloner https://example.com --mode=selective --routes=/dashboard,/projects --inspect=interactive
/deepcloner https://example.com --mode=full --inspect=auto
```

`--inspect` is a skill-level instruction, not a standalone CLI implementation in all agents.

## 6. Initial access assessment

```bash
node scripts/access_assess.mjs https://example.com --out docs/deepcloner/access-report.json
```

The script navigates once with headless Chromium, reports possible restrictions (`ACCESSIBLE_PUBLICLY`, `LOGIN_REQUIRED_OR_REDIRECT`, `MANUAL_REVIEW_REQUIRED`, `BLOCKED_OR_RESTRICTED`, `NAVIGATION_FAILED`), then stops. It is heuristic, not proof of access rights or page completeness. It never tries to bypass challenges.

## 7. Interactive login

```bash
node scripts/browser_session.mjs https://example.com --auth interactive
node scripts/browser_session.mjs https://example.com --auth resume
```

The visible browser runs with a dedicated profile outside the project, usually under `~/.deepcloner/profiles/<hostname>/chromium`. The user logs in and completes MFA in the browser and presses Enter in the terminal when done. The script does not verify login automatically, export credentials or crawl the dashboard. The profile may contain live session cookies: protect it, do not commit it and delete it when no longer required. Never attach a debugger to a browser profile without explicit operator approval.

## 8. Browser Companion extension (Chrome/Edge)
1. Install DeepCloner, or use `extension/` directly from the ZIP.
2. Open `chrome://extensions` or `edge://extensions`, enable Developer Mode, select **Load unpacked**, and choose the `extension/` directory (containing `manifest.json`).
3. Open the authorized website normally, log in if required, navigate to the desired route.
4. If studying a popup, **open the popup yourself first**.
5. Click the DeepCloner Companion icon. By default, the extension collects selected visible element geometry/styles, font descriptors and resource URL metadata, but **no visible text and no screenshot**.
6. Only enable **Include visible text** or **Capture visible screenshot** if justified; either can expose private information. Click **Inspect current tab**.
7. Read the summary, click **Export reviewed evidence**, confirm. Files appear under `Downloads/deepcloner-evidence/`.
8. Inspect and redact the exported JSON/PNG before attaching to any AI conversation. Repeat for each needed route/state/viewport. The extension does not crawl links, log in, or upload files automatically.

Limitations: it does not collect the entire DOM, CSS source or JavaScript source, and captured resource URLs have their query strings removed. All exported data must be reviewed for private details even with default settings.

## 9. Offline evidence and HAR
To create a **metadata-only summary** from reviewed extension JSON or a HAR file:

```bash
python scripts/import_evidence.py ./capture.json --out docs/deepcloner/import-summary.json
python scripts/import_evidence.py ./sanitized.har --out docs/deepcloner/har-summary.json
```

Original HAR may include cookies, authorization headers, request bodies or sensitive URLs; sanitize manually in DevTools before use. The importer deliberately ignores headers/bodies and strips URL queries; its output alone cannot reproduce the interface. If only screenshots are available, choose Foundation mode and mark exact CSS/JS/font behavior as unknown.

## 10. Capture, visual diff and verification

```bash
node scripts/capture.mjs https://example.com --out docs/deepcloner/captures --viewport 1440x900
python scripts/visual_diff.py reference.png local.png --out docs/deepcloner/diffs
python scripts/plan.py https://example.com --mode foundation --out docs/deepcloner/run
python scripts/verify.py --run-dir docs/deepcloner/run --mode foundation
```

`capture.mjs` is passive and bounded; it does not enumerate all routes or click popups. `visual_diff.py` compares identical-size images exactly and produces `diff.png`, `overlay.png` and `metrics.json` (not a semantic match). `verify.py` checks declared evidence files and statuses, **not** the actual visual correctness. Real verification still needs visual review, interaction tests, responsive screenshots and code quality checks.

## 11. Troubleshooting
- `Cannot find module 'playwright'`: install Playwright in the working Node project; install Chromium browser binaries.
- No GUI: run Interactive Login on a machine with a desktop; otherwise Assisted/Offline.
- CAPTCHA/WAF/403: stop automation; seek permission/allowlisting or manually collect evidence only if permitted. Do not change fingerprints, rotate proxies or use CAPTCHA solvers.
- Popups missing: open each popup manually and capture its current state; mark unobserved states BLOCKED.
- Browser extension won't load: select the directory that directly contains `manifest.json`, not its parent.
- Diff too high: synchronize fonts, viewport, content and scroll state first; inspect layout geometry, don't just tweak pixel colors.
- Existing install error: use `--force` after backing up locally modified files.
- Session expires: user signs in again; do not automate password/OTP input.

## 12. Acceptance and privacy checklist
Keep `docs/deepcloner/` route inventory, state inventory, evidence captures, asset provenance, blockers and test reports. Never mark a route VERIFIED solely because screenshots exist. For full parity, compare popup contents, navigation, responsive behavior, actual interactions and representative browser engines. Keep profiles and unsanitized HAR/screenshots outside Git; review everything before providing it to an AI vendor.


## v1.4.0 — Chrome, Brave, Edge and Firefox extension

**Build:** from the `deepcloner` directory run `python browser-extension/build.py --out dist/extensions`. This produces four unpacked browser folders and ZIP packages.

**Chrome:** open `chrome://extensions`, enable Developer mode, use **Load unpacked** on `dist/extensions/chrome`. **Brave:** `brave://extensions` and folder `brave`. **Edge:** `edge://extensions` and folder `edge`. **Firefox:** `about:debugging#/runtime/this-firefox` → **Load Temporary Add-on** → `dist/extensions/firefox/manifest.json`. The Firefox ZIP is unsigned; persistent distribution requires Mozilla signing.

**Capture workflow:** (1) Visit the permitted website and sign in manually. (2) Open the exact route or popup state. (3) Click the extension and select Foundation/Selective/Full. (4) Opt in to text or screenshot only when needed; they are off by default. (5) Click **Capture current state** and label it. (6) Repeat after opening each new state. (7) Click **Review & export**, inspect the list, approve and download JSON. (8) Open the JSON and redact private information before sharing with an AI. Click **Clear all** to remove saved evidence.

**Limits:** No autonomous crawl, original CSS/JS download, automatic popup triggering, CAPTCHA/WAF bypass, or third-party uploads. Query parameters are stripped but page text, screenshots and URL paths may still reveal private data. Max 20 captures / 8 MiB saved locally. Real-browser compatibility remains to be tested on target versions.


## v1.5.0 — Blueprint and free AI web

After manually reviewing and redacting the exported JSON, run the commands below. The Blueprint records routes, snapshots and candidate controls; it **does not recover original backend internals**. Manually provide the file and prompt to ChatGPT/Claude/Gemini web without an API key. Validate the JSON output and review all assumptions before generating code.

```bash
python scripts/blueprint.py reviewed-capture.json --out my-blueprint
python scripts/web_ai_bridge.py my-blueprint/blueprint.json --out ai-tasks
python scripts/validate_ai_output.py --blueprint my-blueprint/blueprint.json --result ai-response.json
```

See `CHANGELOG.md` and `references/blueprints.md`.

## v1.5.1 — Multilingual output (mandatory; no hardcoded UI text)

Generated apps must use framework-supported i18n resource catalogs rather than embedding user-visible English/Vietnamese/Chinese directly in components. Source, default and target locale are owner-approved choices. Observed website locales are evidence only; translations are never fabricated.

```bash
python scripts/i18n_catalog.py reviewed-capture.json --out my-i18n --source-locale vi --target-locales en,zh-CN --reviewed-text
python scripts/check_i18n.py --dir my-i18n/locales --source-locale vi
```

Only use `--reviewed-text` after inspecting evidence for privacy and reuse rights. Missing translations remain `null` and the quality check fails until completed. See `references/i18n.md` for ICU, fallback, RTL, SEO, APIs, and mobile.

## v1.6.0 — Multi-Device Intelligence & Configurable i18n

DeepCloner v1.6.0 evaluates independent per-device browser profiles rather than assuming resizing a desktop window reproduces mobile or tablet UIs:

- **Device Profile Manager (`scripts/device_profiles.py`)**: supports `desktop-chromium`, `desktop-firefox`, `desktop-webkit`, `iphone`, `android-phone`, `ipad-portrait`, `ipad-landscape`, and `android-tablet`, and merges manually reviewed physical-device evidence while keeping `emulated` vs `physical` (`captureSource`) distinct.
- **Adaptive UI Detection (`scripts/adaptive_ui.py`)**: classifies `RESPONSIVE_WEB_DESIGN`, `ADAPTIVE_DESIGN`, `DYNAMIC_SERVING`, `MOBILE_URLS`, `DEVICE_SPECIFIC_SPA`, `HYBRID`, or `UNKNOWN`, and emits `device-profiles.json`, `device-feature-matrix.json`, `route-variants.json`, `layout-strategy.json`, `responsive-breakpoints.json`, `interaction-states.json`, and `cross-device-quality.json`.
- **Cross-Device Visual QA (`scripts/cross_device_visual_qa.py`)**: compares screenshots only when `browserProfile`, `viewport`, `locale`, `theme`, and `interactionState` match; supports `ignoreRegions` masking, `maxDiffRatio` / `maxMeanDiff`, and sets `functionalE2ERequired: true` and `visualPassIsNotFunctionalPass: true`.
- **Configurable i18n Scaffold (`scripts/i18n_scaffold.py`) & Free-First Boundaries (`scripts/edition_boundaries.py`)**: generates `src/i18n/` runtime + `src/locales/<locale>.json` for any configured locales (e.g., `fr`, `ja`, `ar`), with RTL detection, `Intl` pluralization/formatting, `hreflang` links, validation messages, and long-translation expansion checks.

```bash
python scripts/device_profiles.py --locale fr --theme dark --out out/device-profiles.json
python scripts/adaptive_ui.py snapshots.json --out out/multi-device
python scripts/i18n_scaffold.py --out my-app --source-locale fr --default-locale fr --target-locales ja,ar
```


## v2.0.0 — Next Generation Core, MCP Server & Deep JS AST

DeepCloner v2.0.0 introduces a local-first SQLite core (`.deepcloner/core.sqlite`), atomic evidence-enforced 17-stage workflow gates, SHA-256 content-addressed artifact blobs, a unified CLI (`scripts/deepcloner_cli.py`), a concurrent `stdio` JSON-RPC 2.0 MCP server (`scripts/mcp_server.py`) with `notifications/cancelled` process termination and `notifications/progress`, progressive `hot-cold` tool discovery (`discover_tools`), pinned `@babel/parser@8.1.5` zero-execution JS AST/alias/source-map tracing (`scripts/js_ast_engine.py`), DNS-rebinding-pinned discovery & Playwright outbound SSRF guards, optional `rea-agents@7.0.0` integration (`scripts/rea_provider.py`), fail-closed multi-archetype independent benchmarks (`benchmark/independent_benchmark.py --mode release`), immutable snapshot diffs, and measured token-budget optimization (`ESTIMATED_JSON_BYTES_PER_TOKEN = 3`).

```bash
# Install skills + local MCP configs across supported project hosts
python universal_installer.py install --platform claude,codex,cursor,gemini --project . --mcp
python universal_installer.py mcp-doctor --platform claude,codex,cursor,gemini --project .

# Unified CLI & Token Benchmark
python scripts/deepcloner_cli.py assess-access --json '{"target_url":"https://example.com/"}'
python scripts/deepcloner_cli.py mcp-doctor --profile hot-cold
python benchmark/run_token_benchmark.py
python benchmark/independent_benchmark.py --mode release
```

See [MCP_TOOLS.md](../MCP_TOOLS.md), [ARCHITECTURE.md](../ARCHITECTURE.md), [MIGRATION_GUIDE.md](../MIGRATION_GUIDE.md), [SECURITY_REPORT.md](../SECURITY_REPORT.md), and [AUDIT_REMEDIATION.md](../AUDIT_REMEDIATION.md).
