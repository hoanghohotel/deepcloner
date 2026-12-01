# Security Policy

## Supported Versions

DeepCloner security fixes and CI quality gates target the current release series.

| Version | Supported | Notes |
| --- | --- | --- |
| 1.5.x | Yes | Active maintenance and QA hardening |
| < 1.5.0 | No | Historical archive only |

## Security & Privacy Boundaries

DeepCloner is an offline-first, evidence-first skill and packaging toolkit:
- **No automated bypass**: Does not bypass WAFs, CAPTCHAs, rate limits, authentication walls, or `robots.txt` policies.
- **No unreviewed secret/PII export**: Automated capture strips query strings, fragments, and userinfo from URLs. Visible text, DOM labels, paths, and screenshots still require manual local review before sharing or uploading to any AI provider.
- **No paid API keys required**: Core scripts and default CI workflows run without third-party API keys.

## Automated Security Policy & Gates

The `.github/workflows/security-qa.yml` workflow enforces:
- **Secret scanning**: Gitleaks (`.gitleaks.toml`) with SARIF output; unapproved secrets fail the gate.
- **SAST**: Semgrep Community Edition (`.semgrep.yml` + `p/owasp-top-ten`) with SARIF/JSON output; `ERROR` findings fail the gate.
- **CodeQL**: GitHub CodeQL (`security-extended`) for Python and JavaScript/TypeScript.
- **Filesystem & dependency scanning**: Trivy (`CRITICAL,HIGH` fail the gate), `pip-audit` for Python dependencies, `npm audit` when `package-lock.json` is present, and GitHub Dependency Review on pull requests.

## Reporting a Vulnerability

If you discover a security or privacy vulnerability in DeepCloner:
1. **Do not** open a public issue with exploit details, captured private data, or credentials.
2. Report privately via GitHub Security Advisories (`Security` -> `Advisories` -> `Report a vulnerability`) or contact the repository maintainers directly.
3. Include reproduction steps, affected file paths or versions, and any suggested mitigation.
4. Maintainers aim to acknowledge reports within 72 hours and provide a remediation plan or status update within 7 days.
