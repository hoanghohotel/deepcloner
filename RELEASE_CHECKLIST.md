# DeepCloner Release Checklist

Use this checklist before tagging, publishing, or promoting any DeepCloner release.

---

## 1. Pre-Release Gates (Mandatory)

- [ ] **Version Consistency**: Verify the release version matches across:
  - `adapters/registry.json` (`version`)
  - `universal_installer.py` (`VERSION` and `SKILL_VERSION`)
  - `extension/manifest.json` (`version`)
  - `CHANGELOG.md` (`## [<version>]` section present)
- [ ] **Unit & Regression Test Suite**:
  - Run `pytest -v` (or `python -m unittest discover -s tests -v`) — all tests must pass with zero skips/errors.
- [ ] **JavaScript Syntax Gate**:
  - Run `node --check` on all `scripts/*.mjs` and `extension/*.js` files.
- [ ] **Distribution Build**:
  - Run `python scripts/build_distributions.py --out dist`
  - Confirm **18** `.zip` archives are generated (1 source, 1 universal-installer, 12 AI agent platforms, 4 browser extensions).
  - Confirm `dist/distribution-manifest.json`, `dist/sbom.cdx.json` (CycloneDX 1.5), and `dist/RELEASE_MANIFEST.json` are generated.
- [ ] **Package & Checksum Validation**:
  - Run `python scripts/validate_packages.py --dir dist --generate-checksums --verify-checksums`
  - Confirm `PASS`, zero path-traversal/secret-scan errors, and valid `SHA256SUMS.txt`.
- [ ] **CI & Security QA Workflows**:
  - `DeepCloner CI` (`.github/workflows/deepcloner-ci.yml`): `core`, `browser-fixture`, `installer-platforms` (Ubuntu/Windows/macOS), `native-extension`, and `quality-gate` all green.
  - `DeepCloner Security QA` (`.github/workflows/security-qa.yml`): `gitleaks`, `semgrep`, `trivy`, `codeql`, `dependency-audit`, and `security-gate` all green.
- [ ] **Workflow Action Pinning**:
  - Confirm all GitHub Actions in `.github/workflows/release.yml` are pinned to immutable commit SHAs.

---

## 2. Owner Approval Requirements

Before publishing a draft GitHub Release from a `v*` tag:

1. **Release Owner Sign-off**:
   - Confirm the tagged commit `HEAD` matches `adapters/registry.json` `version` (`git describe --tags --exact-match HEAD`).
   - Review `dist/RELEASE_NOTES.md`, `dist/RELEASE_MANIFEST.json`, and `dist/sbom.cdx.json`.
2. **Security & Governance Sign-off**:
   - Confirm no secrets, `.har` files, `.env` files, or private keys exist in any archive.
   - Confirm `COMPATIBILITY_MATRIX.md` accurately discloses `live_discovery: "NOT_TESTED"` for platforms without live runtime verification.
3. **Draft Release Inspection**:
   - Verify all 18 `.zip` archives, `SHA256SUMS.txt`, `distribution-manifest.json`, `sbom.cdx.json`, and `RELEASE_MANIFEST.json` are attached to the draft release before clicking **Publish release**.

---

## 3. Rollback Verification

If a regression, packaging defect, or security issue is discovered before or after release:

### A. Installer / Local Rollback
- [ ] **Atomic Swap Backup**: Confirm `universal_installer.py` preserves `.bak` backups on swap failure and restores them automatically (verified by `test_rollback_restores_backup` and `test_rollback_on_swap_failure_restores_backup`).
- [ ] **Clean Uninstall**: Run `python universal_installer.py uninstall --platform <target> --scope <project|user>` and verify the skill directory and `.deepcloner-install.json` marker are cleanly removed.
- [ ] **Re-install Previous Version**: Install the prior known-good `deepcloner-universal-installer.zip` and verify `python universal_installer.py doctor` passes.

### B. GitHub Release Rollback
- [ ] **Unpublished Draft**: Delete the draft GitHub release and delete the `v<version>` tag (`git push --delete origin v<version>`) before re-tagging.
- [ ] **Published Release**: Mark the faulty release as a **pre-release / deprecated** with a security/regression notice, publish a patched `v<version+1>` release, and verify consumers can validate the replacement `SHA256SUMS.txt` and `sbom.cdx.json`.
