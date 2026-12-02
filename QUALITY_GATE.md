# DeepCloner Quality Gate Policy (`QUALITY_GATE.md`)

DeepCloner enforces a fail-closed Quality Gate policy across local verification ([`scripts/quality_gate.py`](scripts/quality_gate.py)) and GitHub Actions ([`.github/workflows/deepcloner-ci.yml`](.github/workflows/deepcloner-ci.yml), [`.github/workflows/security-qa.yml`](.github/workflows/security-qa.yml)).

## Explicit Status Vocabulary

Every check in DeepCloner's quality gate reports one of five explicit statuses (never silent skips or disguised passes):

| Status | Meaning | Gate Impact |
| --- | --- | --- |
| `PASS` | Check executed and met all pass criteria | Allows gate to pass |
| `FAIL` | Check executed and failed assertions, threshold, or scanner policy | **Fails gate** (exit 1) |
| `BLOCKED` | Required local runtime/tool dependency missing or environment blocked | **Blocks gate** (exit 1) |
| `NOT_TESTED` | External/optional scanner not installed locally (e.g., Gitleaks/Semgrep/Trivy/pip-audit) or `pytest` missing | Recorded explicitly in report |
| `NOT_APPLICABLE` | Target artifact not present (e.g., `npm audit` when no `package-lock.json` exists) | Does not fail gate |

## `scripts/quality_gate.py` Runner

Run locally:

```bash
python scripts/quality_gate.py --out quality-gate-report.json --threshold 80.0
```

### Checks Performed

1. **`python-unittest`**: Runs `python -m unittest discover -s tests -v`.
2. **`javascript-syntax`**: Runs `node --check` on every `scripts/*.mjs` and `extension/*.js` file (`BLOCKED` if `node` is not on `PATH`).
3. **`extension-packaging`**: Runs `browser-extension/build.py` into a temporary directory and verifies at least one `.zip` archive is produced.
4. **`python-coverage`** (unless `--skip-coverage`): Runs `pytest --cov=scripts --cov=universal_installer` and requires `percent_covered >= threshold` (default `80.0%`, matching [`pyproject.toml`](pyproject.toml)).
5. **Local scanner inventory (`scanner-*`)**: Reports availability of `gitleaks`, `semgrep`, `trivy`, `pip-audit` (`NOT_TESTED` locally when delegated to CI) and `scanner-npm-audit` (`NOT_APPLICABLE` when `package-lock.json` is absent).

### Gate Aggregation

- If any check is `FAIL`, `overallStatus` is `FAIL` (exit code `1`).
- Else if any check is `BLOCKED`, `overallStatus` is `BLOCKED` (exit code `1`).
- Otherwise `overallStatus` is `PASS` (exit code `0`).

## CI Quality Gates

- **Core CI (`deepcloner-ci.yml`)**: `quality-gate` requires `core`, `browser-fixture`, `installer-platforms`, and `native-extension` to all finish with `success`.
- **Security QA (`security-qa.yml`)**: `security-gate` maps `gitleaks`, `semgrep`, `trivy`, `codeql`, `dependency-audit`, and PR-only `dependency-review` to explicit statuses and fails if any applicable check is not `PASS` / `NOT_APPLICABLE`.
