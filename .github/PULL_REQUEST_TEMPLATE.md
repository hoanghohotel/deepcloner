## Summary

<!-- Describe what this PR changes and why. -->

## Related Issue

<!-- Link issue if applicable, e.g. Fixes #123 -->

## Checklist

- [ ] Changes stay strictly within authorized, evidence-first DeepCloner boundaries (no bypass/evasion/auto-scraping).
- [ ] Tests pass locally (`python -m unittest discover -s tests -v`).
- [ ] Distribution packages build and validate (`python scripts/build_distributions.py` and `python scripts/validate_packages.py --generate-checksums --verify-checksums`).
- [ ] `CHANGELOG.md` and relevant documentation are updated if user-facing behavior changed.
- [ ] No secrets, credentials, `.har` files, or unreviewed captures are included.
