# DeepCloner 1.5.3 — stability/security candidate

Repository: `invisioncode/deepcloner`, baseline commit `5e213bda97b045380776a141b98b5c56aaabf5ce`.
The upstream baseline CI passed all 6 jobs (run 46582298404). This patch is a local candidate, not an upstream release. GitHub API refused branch creation (403 Resource not accessible by integration) despite repository push metadata; no remote mutation completed.

## Findings addressed

| Priority | Finding | Change |
| --- | --- | --- |
| P0 | Evidence checker accepted arbitrary nonempty files as screenshots, and some empty/invalid scopes could pass. | Require decodable bounded PNGs, separate relative paths, identical dimensions, exact RGB diff; strict mode, scope, boolean checks. |
| P0 | Installer could delete prior installations during rollback if backup cleanup failed. Legacy installer could overwrite unrelated skill directory. | Retain backups after successful swaps; reject unrelated skill manifest; route old entry point through universal installer. |
| P1 | Passive capture retained potentially sensitive query values in link and resource URLs. | Strip query, fragment and userinfo; cap response inventory at 3,000 records. URL path, title, text and screenshot can still contain secrets. Manual review mandatory. |
| P1 | AI output validation could throw on malformed evidence and accept arbitrary task ID. | Check value types and supported task IDs, include task ID in prompts. Human review remains required. |
| P1 | Old Node20 Actions and OS drift in application CI template. | Update official Actions to v6, pin Ubuntu 24.04, add monthly Dependabot updates. |
| P1 | Previously mocked extension popup API. | Add native Chromium unpacked extension smoke using real local storage and download; test fixture is seeded, not a real activeTab capture. |
| P1 | Installer only tested on Linux CI. | Add Windows/macOS/Linux installer matrix. |

## Compatibility decisions

- PNG screenshots and exact RGB diffs from `scripts/visual_diff.py` are now required for `VERIFIED`. Pillow is required for verifier (already used by CI and visual_diff). Existing malformed evidence must be regenerated, not marked PASS.
- Backup folders are intentionally retained after upgrade. Review them and move them out of the agent skill discovery paths before cleanup. Legacy Gemini command files are left intact; automatic generation of new slash commands is removed from legacy `install.py`.
- Core GitHub Actions use v6 (not an assertion of latest versions); public GitHub-hosted runners. The new job failures must fail the gate.
- Existing skill instructions and extension UI version are not automatically a native plugin package. No production release is triggered by this patch.

## Local validation

- Python regression and existing suite: 46 tests passed locally (Python 3.13). See command `python -m unittest discover -s tests -v`.
- JavaScript syntax and YAML structural parse; ZIP build; patch applicability on the local baseline with matching edited upstream blob hashes.
- Native Chromium smoke: blocked at `chrome-extension://.../popup.html` with `ERR_BLOCKED_BY_CLIENT` using system Chromium. Not a PASS; cause not definitively isolated. GitHub job uses bundled Playwright Chromium and must run successfully before approval.

## Outstanding / not yet audited comprehensively

- Native activeTab permission, real extension capture and Firefox extension install; real iPhone/iPad/Android; actual agent discovery in Codex/Claude/Gemini/OpenCode.
- Full source privacy audit (paths/DOM text/screenshots can contain PII), cross-browser extension store compatibility, native manifest validation, automated release, real-site E2E, i18n coverage, complete third-party scans (Semgrep/Gitleaks/Trivy).
- Evidence consistency cannot establish provenance of screenshots or genuine functional claims. Independent CI must exercise the application under review. No claim that DeepCloner is production-ready.
- Dependabot updates are not an independent vulnerability scan. Existing optional application Semgrep and Lighthouse templates need explicit configuration; not enabled for the DeepCloner repo by this patch.
