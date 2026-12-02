# CI Validation (`CI-VALIDATION.md`)

Updated for DeepCloner **v1.5.4** (`feature/v1.5.4-independent-qa`).

## Workflows Validated

| Workflow | Purpose | Key Jobs & Controls | Local Status |
| --- | --- | --- | --- |
| [`.github/workflows/deepcloner-ci.yml`](.github/workflows/deepcloner-ci.yml) | Core CI & cross-platform matrix | `core` (Py 3.11/3.12, Node 22, unittest, JS syntax, extension ZIP), `browser-fixture` (Chromium/Firefox/WebKit), `installer-platforms` (`ubuntu-24.04`, `windows-2025`, `macos-15`), `native-extension`, `quality-gate` | `PASS` (unit/syntax/workflow structure); `NOT_TESTED` (GitHub-hosted runners) |
| [`.github/workflows/security-qa.yml`](.github/workflows/security-qa.yml) | Security & dependency QA | `gitleaks`, `semgrep` (`1.187.0` SARIF+JSON), `trivy` (`v0.36.0`, unaffected by `GHSA-69fq-xp46-6x23`), `codeql` (Python & JS/TS), `dependency-audit` (`pip-audit` + `npm audit`), `dependency-review` (PR), `security-gate` | `PASS` (workflow assertions); `NOT_TESTED` (GitHub-hosted scanners) |
| [`.github/workflows/optional-qa.yml`](.github/workflows/optional-qa.yml) | Credential-gated optional QA | `sonarqube-cloud`, `codecov`, `chromatic`, `lighthouse-ci`, `axe-core`, `browserstack` — each reports `NOT_CONFIGURED` / `NOT_APPLICABLE` / `BLOCKED` when unconfigured | `PASS` (workflow assertions); `NOT_TESTED` (external credentials) |
| [`ci-templates/`](ci-templates/README.md) | Multi-stack generated-app CI | `node-web`, `nextjs-react`, `vue-nuxt`, `laravel-php`, `python-backend`, `node-backend`, `flutter` | `PASS` (YAML & SHA pinning review); `NOT_APPLICABLE` (no generated app in repo) |

## Observed Local Test Results (v1.5.4)

- **`pytest --cov=scripts --cov=universal_installer --cov-report=term-missing -v`**:
  - **Result**: `PASS` — **63 passed in 3.13s**
  - **Coverage**: **86.37%** total (`719` statements, `98` missed; threshold `80.0%` met)
- **JavaScript syntax (`node --check` on `scripts/*.mjs` and `extension/*.js`)**:
  - **Result**: `PASS` (`JS_SYNTAX_OK`)
- **Action Pinning & Gate Hardening**:
  - Verified by `tests/test_qa_regressions.py::ScriptsExpandedTests::test_workflows_hardened_and_negative_gates`.
  - All GitHub Actions in `.github/workflows/*.yml` and new `ci-templates/*/.github/workflows/ci.yml` use pinned 40-char commit SHAs and `persist-credentials: false`.
