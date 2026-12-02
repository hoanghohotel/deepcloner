# DeepCloner v1.6.0 Release Checklist, Compatibility Matrix & Benchmark Policy

## 1. Active Release Benchmark Policy & Historical Baseline Proposal
- **Active Release Benchmarks:**
  - `examples/01-saucedemo-regen/` ([benchmark-saucedemo-regen.yml](../.github/workflows/benchmark-saucedemo-regen.yml)): 25-screen dual-server benchmark (`desktop-chromium`, `android-phone`, `ipad-portrait` WebKit, `iphone` WebKit), plus `axe-core`, Lighthouse CI (`performance`, `accessibility`, `best-practices >= 0.9`), i18n, and `--require-final-gate`.
  - `examples/02-independent-website/` ([benchmark-nordicops.yml](../.github/workflows/benchmark-nordicops.yml)): 9-screen adaptive multi-device benchmark against isolated [fixtures/nordicops-reference/](../fixtures/nordicops-reference/), plus `axe-core`, Lighthouse CI, i18n, and `--require-final-gate`.
- **Frozen Historical Baseline (`examples/01-saucedemo/`):**
  - Preserved intact (`2/25` visual screens passing, `23/25` failing) for auditability. Do **not** manually patch or delete this historical evidence.
  - **Proposal (Owner Approval Required):** Move `.github/workflows/benchmark-saucedemo.yml` from automatic PR triggers to `workflow_dispatch` (manual execution only) once the repository owner approves updating branch-protection required checks to target `benchmark-saucedemo-regen.yml` and `benchmark-nordicops.yml`:

```diff
--- a/.github/workflows/benchmark-saucedemo.yml
+++ b/.github/workflows/benchmark-saucedemo.yml
@@ -1,16 +1,5 @@
 name: DeepCloner Benchmark 01 (SauceDemo)
 
 on:
-  push:
-    branches: ['benchmark/**']
-    paths:
-      - 'examples/01-saucedemo/**'
-      - 'scripts/**'
-      - '.github/workflows/benchmark-saucedemo.yml'
-  pull_request:
-    paths:
-      - 'examples/01-saucedemo/**'
-      - 'scripts/**'
-      - '.github/workflows/benchmark-saucedemo.yml'
   workflow_dispatch:
```

## 2. Host Compatibility Matrix (Tested vs `NOT_TESTED`)

| Platform ID | Classification | Packaging & Installer | Live Isolated Agent Execution |
| :--- | :--- | :--- | :--- |
| `codex` | `native_plugin` | Verified (`universal_installer.py` + `validate_packages.py`) | **TESTED (`PASS`)** — `OpenAI Codex v0.172.0` (`gpt-6.2-astra`), `17/17` visual + `17/17` E2E (`examples/02-independent-website/CODEX_EXECUTION_SUMMARY.json`) |
| `antigravity` | `agent_skill` | Verified (`universal_installer.py` + `validate_packages.py`) | **TESTED (`PASS`)** — Isolated subagent sessions (`examples/01-saucedemo-regen/`, `examples/02-independent-website/`) |
| `claude` | `native_plugin` | Verified (archive + path layout) | `NOT_TESTED` |
| `gemini` | `extension` | Verified (archive + path layout) | `NOT_TESTED` |
| `cursor` | `agent_skill` | Verified (archive + path layout) | `NOT_TESTED` |
| `copilot` | `agent_skill` | Verified (archive + path layout) | `NOT_TESTED` |
| `opencode` | `agent_skill` | Verified (archive + path layout) | `NOT_TESTED` |
| `cline` | `agent_skill` | Verified (archive + path layout) | `NOT_TESTED` |
| `windsurf` | `agent_skill` | Verified (archive + path layout) | `NOT_TESTED` |
| `qoder` | `agent_skill` | Verified (archive + path layout) | `NOT_TESTED` |
| `amp` | `agent_skill` | Verified (archive + path layout) | `NOT_TESTED` |
| `grok` | `experimental_adapter` | Verified (archive + path layout) | `NOT_TESTED` |

## 3. Installation & Verification Commands
```bash
# Install into a project workspace
python universal_installer.py install --platform codex,antigravity --scope project --project /path/to/workspace --force

# Verify installed files and runtime dependencies (Pillow, Playwright, Node)
python universal_installer.py doctor --platform codex,antigravity --scope project --project /path/to/workspace

# Build and validate all 18 distribution archives + SHA256SUMS.txt
python scripts/build_distributions.py --out dist/
python scripts/validate_packages.py --dir dist/ --generate-checksums --verify-checksums
```

## 4. Known Limitations
1. Emulated Chromium/WebKit device profiles do not replace real physical hardware (`captureSource: "physical"` remains manual).
2. Live host discovery/execution is verified only for `codex` and `antigravity`; all other 10 hosts are `NOT_TESTED`.
3. Passing benchmarks on SauceDemo and NordicOps does not guarantee universal compatibility on arbitrary websites, authenticated enterprise portals, or anti-bot-gated targets.
4. `node scripts/access_assess.mjs` uses Python Playwright as a fallback when Node-side `playwright` is not installed.

## 5. Release Sign-Off Checklist
- [x] `DeepCloner CI` (`core`, `browser-fixture`, `skill-generalization`, `fixture-accessibility`, `fixture-lighthouse`, `installer-platforms`, `native-extension`, `distribution-packages`, `quality-gate`)
- [x] `DeepCloner Security QA` (Gitleaks, Semgrep CE, Trivy, CodeQL, `pip-audit`, Dependency Review)
- [x] Active Benchmark 01 Regen (`25/25` screens + final gate)
- [x] Active Benchmark 02 NordicOps (`9/9` screens + final gate)
- [x] Distribution build (`v1.6.0`, 18 archives) + `validate_packages.py` + `SHA256SUMS.txt`
- [ ] Owner approval to execute sequential PR merges (`#6` -> `#7` -> `#8` -> `#9`) and tag/publish `v1.6.0`

## 6. Sequential Merge Plan (Owner Approval Required)
1. **PR #6** (`feature/v1.5.4-independent-qa` -> `master`, commit `2debdab29b905cb75dc0b7588f4da91703b543f6`)
2. **PR #7** (`feature/v1.5.5-universal-distribution` -> `feature/v1.5.4-independent-qa`, commit `3612453829bb618a511fb0eb3163993b3ecb58b0`; retarget to `master` after PR #6 merges if needed)
3. **PR #8** (`feature/v1.6.0-multi-device-intelligence` -> `feature/v1.5.5-universal-distribution`, commit `1a7130cef8aeb9da5583c5208fadb2d531ecef06`)
4. **PR #9** (`benchmark/v1.6.0-saucedemo` -> `feature/v1.6.0-multi-device-intelligence`)
