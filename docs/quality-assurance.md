# DeepCloner Quality Assurance Guide (v1.5.4)

This document describes the automated testing, code coverage, controlled local fixtures, and security/quality gates for DeepCloner.

## 1. Local Quality Gate

Run the local quality gate script to execute unit tests, JavaScript syntax checks, extension packaging, and Python code coverage (`>= 80%` target on `scripts/` and `universal_installer.py`):

```bash
python scripts/quality_gate.py --out quality-gate-report.json
```

The generated `quality-gate-report.json` uses explicit, non-ambiguous statuses:
- `PASS`: Check executed and met all criteria.
- `FAIL`: Check executed and failed criteria or coverage threshold.
- `BLOCKED`: Required local runtime (e.g., `node`) was unavailable.
- `NOT_TESTED`: Tool (e.g., `gitleaks`, `semgrep`, `trivy`, `pip-audit`) is not installed locally and is enforced in GitHub Actions instead.
- `NOT_APPLICABLE`: Check does not apply to the repository state (e.g., `npm audit` when no `package-lock.json` exists).

## 2. Test Suites & Coverage

Run the full Python test suite with coverage:

```bash
python -m pytest --cov=scripts --cov=universal_installer --cov-report=term-missing -v
```

Or run standard-library `unittest` discovery:

```bash
python -m unittest discover -s tests -v
```

Coverage configuration is defined in `pyproject.toml` with a `fail_under = 80` threshold.

## 3. Controlled Local Fixtures

`tests/fixtures/` contains synthetic, self-contained HTML/CSS/JS pages served over `http://127.0.0.1` via Python's `http.server` during tests (`tests/test_fixture_server.py`). They cover:
- Responsive layouts, mobile navigation (`#mobile-nav-toggle`), tablet navigation (`#tablet-nav-toggle`), and server-rendered/adaptive `User-Agent` variants (`/adaptive`).
- Modal dialogs (`<dialog id="auth-dialog">`) and synthetic-account auth form markup (`synthetic-qa@example.invalid`, no real credentials).
- Dynamic DOM updates (`#load-dynamic`) and lazy-loaded media/sections (`loading="lazy"`, `#lazy-section`).
- Multilingual `hreflang` links and RTL layout (`rtl.html` with `lang="ar" dir="rtl"`, `vi.html` with `lang="vi" dir="ltr"`).
- Light and dark themes (`data-theme="light|dark"`).

## 4. CI & Security Workflows

- **Core CI (`.github/workflows/deepcloner-ci.yml`)**: Python 3.11/3.12 unit tests, `node --check` syntax validation, browser extension ZIP packaging, Playwright browser fixture tests (Chromium, Firefox, WebKit), cross-platform installer matrix (Ubuntu, Windows, macOS), and unpacked Chromium extension smoke test.
- **Security QA (`.github/workflows/security-qa.yml`)**: Gitleaks, Semgrep CE, Trivy, CodeQL (Python & JS/TS), `pip-audit`, `npm audit` (conditional on `package-lock.json`), and PR Dependency Review. No paid API keys required.
- **Optional QA (`.github/workflows/optional-qa.yml`)**: Secret-gated jobs (`if: ${{ secrets.* != '' }}`) for SonarQube Cloud, Codecov, Chromatic, Lighthouse CI, `axe-core`, and BrowserStack.
