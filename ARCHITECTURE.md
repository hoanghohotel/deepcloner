# DeepCloner Architecture

## Overview

DeepCloner separates **evidence capture**, **offline analysis/scaffolding**, **universal installation**, and **multi-platform distribution**.

## Key Components

- **`SKILL.md`**: Canonical skill specification, workflow gates (Gate 0–4), and safety boundaries.
- **`adapters/registry.json`**: Canonical registry of all 11 supported AI agent platforms with explicit classification (`native_plugin`, `extension`, `agent_skill`, `experimental_adapter`), skill directories, and manifest paths.
- **`universal_installer.py` & `install.py`**: Offline stdlib-only installer supporting `detect`, `install`, `doctor`, `uninstall`, `rollback`, `version`, `export`, `--interactive`, `--dry-run`, `--force`, and project/user scopes.
- **`extension/` & `browser-extension/build.py`**: Manifest V3 Browser Companion (`activeTab`, `scripting`, `storage` only) packaged into Chrome, Brave, Edge, and Firefox builds.
- **`scripts/`**:
  - `access_assess.mjs`, `browser_session.mjs`, `capture.mjs`: Local Playwright-assisted inspection helpers.
  - `import_evidence.py`, `blueprint.py`, `web_ai_bridge.py`, `validate_ai_output.py`: Offline evidence-to-blueprint and free web AI handoff pipeline.
  - `i18n_catalog.py`, `check_i18n.py`: Multilingual catalog extraction and completeness checks.
  - `verify.py`, `visual_diff.py`: Evidence manifest and pixel-diff verification.
  - `build_distributions.py`, `validate_packages.py`: Distribution archive builder, security/manifest validator, and `SHA256SUMS.txt` generator/verifier.
