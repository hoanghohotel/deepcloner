# Contributing to DeepCloner

Thank you for contributing to DeepCloner.

## Development Setup

- Python 3.11+ (with `Pillow` for `visual_diff.py` / `verify.py` tests)
- Node.js 22+ (for `.mjs` / `.js` syntax checks)

## Running Tests & Packaging Checks

```bash
python -m unittest discover -s tests -v
python scripts/build_distributions.py --out dist
python scripts/validate_packages.py --dir dist --generate-checksums --verify-checksums
```

## Pull Request Guidelines

1. Keep `universal_installer.py`, `scripts/build_distributions.py`, `scripts/validate_packages.py`, and `browser-extension/build.py` stdlib-only.
2. Never add credential-harvesting, anti-bot evasion, or unreviewed data exfiltration.
3. Never claim live agent discovery or store verification without documented test evidence.
4. Add unit tests under `tests/` for any new behavior or bug fix.
