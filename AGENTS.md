# DeepCloner Agent & Contributor Instructions

DeepCloner is an evidence-first, authorized website reconstruction skill and tooling suite.

## Core Rules

1. **Authorization & Scope First**: Only inspect authorized targets. Never bypass WAFs, CAPTCHAs, login barriers, DRM, or rate limits.
2. **Evidence-First**: Do not invent unseen routes, popups, mobile navigation, or backend schemas. Mark unobserved surfaces as `UNOBSERVED` or `BLOCKED_UNOBSERVED`.
3. **Offline & Stdlib-First Tooling**: `universal_installer.py`, `scripts/build_distributions.py`, `scripts/validate_packages.py`, and `browser-extension/build.py` use Python's standard library only.
4. **Honest Compatibility Claims**: Platform support is canonically classified in `adapters/registry.json` as `native_plugin`, `extension`, `agent_skill`, or `experimental_adapter`. Live agent discovery is `NOT_TESTED` unless verified in an actual host runtime.

## Verification Commands

```bash
python -m unittest discover -s tests -v
python scripts/build_distributions.py --out dist
python scripts/validate_packages.py --dir dist --generate-checksums --verify-checksums
```
