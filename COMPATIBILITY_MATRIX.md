# DeepCloner v2.0.0 Compatibility Matrix

This matrix documents all **12 AI agent platforms**, **4 browser extensions**, and **OS support** for DeepCloner `2.0.0`.

> **Live Discovery Status**: In live runtime tests on commit PR #9, OpenAI Codex (`codex-cli 0.172.0` / `gpt-6.2-astra`) and isolated Antigravity subagent sessions passed live execution (`examples/02-independent-website/CODEX_EXECUTION_SUMMARY.json`). All other 10 agent hosts and 4 browser extension targets remain `NOT_TESTED` for live host runtime discovery; offline archive structure, manifests, `SKILL.md` frontmatter, secret scanning, and SHA256 checksums are validated by `scripts/validate_packages.py`.

---

## 1. AI Agent Platforms (12)

| # | Platform | Key | Classification | Archive | Project Path / Manifest | User Skill Path | Invocation | Live Discovery |
|---|----------|-----|----------------|---------|-------------------------|-----------------|------------|----------------|
| 1 | OpenAI Codex | `codex` | `native_plugin` | `deepcloner-codex-plugin.zip` | `.codex-plugin/plugin.json` (skills in `.agents/skills/deepcloner`) | `~/.agents/skills/deepcloner` | `$deepcloner <URL>` | `NOT_TESTED` |
| 2 | Claude Code | `claude` | `native_plugin` | `deepcloner-claude-plugin.zip` | `.claude-plugin/plugin.json` + `commands/deepcloner.md` (skills in `.claude/skills/deepcloner`) | `~/.claude/skills/deepcloner` | `/deepcloner <URL>` | `NOT_TESTED` |
| 3 | Gemini CLI | `gemini` | `extension` | `deepcloner-gemini-extension.zip` | `gemini-extension.json` + `commands/deepcloner.toml` (skills in `.gemini/skills/deepcloner`) | `~/.gemini/skills/deepcloner` | `/deepcloner <URL>` | `NOT_TESTED` |
| 4 | OpenCode | `opencode` | `agent_skill` | `deepcloner-opencode-skill.zip` | `.opencode/skills/deepcloner/SKILL.md` | `~/.opencode/skills/deepcloner` | `/deepcloner <URL>` | `NOT_TESTED` |
| 5 | Cursor | `cursor` | `agent_skill` | `deepcloner-cursor-skill.zip` | `.cursor/skills/deepcloner/SKILL.md` (doc: `adapters/cursor.md`) | `~/.cursor/skills/deepcloner` | `/deepcloner <URL>` | `NOT_TESTED` |
| 6 | GitHub Copilot | `copilot` | `agent_skill` | `deepcloner-copilot-skill.zip` | `.github/skills/deepcloner/SKILL.md` (doc: `adapters/copilot.md`) | `~/.copilot/skills/deepcloner` | `/deepcloner <URL>` | `NOT_TESTED` |
| 7 | Cline | `cline` | `agent_skill` | `deepcloner-cline-skill.zip` | `.cline/skills/deepcloner/SKILL.md` | `~/.cline/skills/deepcloner` | `/deepcloner <URL>` | `NOT_TESTED` |
| 8 | Windsurf | `windsurf` | `agent_skill` | `deepcloner-windsurf-skill.zip` | `.windsurf/skills/deepcloner/SKILL.md` | `~/.windsurf/skills/deepcloner` | `/deepcloner <URL>` | `NOT_TESTED` |
| 9 | Qoder | `qoder` | `agent_skill` | `deepcloner-qoder-skill.zip` | `.qoder/skills/deepcloner/SKILL.md` | `~/.qoder/skills/deepcloner` | `/deepcloner <URL>` | `NOT_TESTED` |
| 10 | Amp | `amp` | `agent_skill` | `deepcloner-amp-skill.zip` | `.agents/skills/deepcloner/SKILL.md` | `~/.agents/skills/deepcloner` | `/deepcloner <URL>` | `NOT_TESTED` |
| 11 | Grok Build | `grok` | `experimental_adapter` | `deepcloner-grok-adapter.zip` | `.grok/skills/deepcloner/SKILL.md` (doc: `adapters/grok.md`) | `~/.grok/skills/deepcloner` | `/deepcloner <URL> (Grok Build CLI only)` | `NOT_TESTED` |
| 12 | Antigravity | `antigravity` | `agent_skill` | `deepcloner-antigravity-skill.zip` | `.agent/skills/deepcloner/SKILL.md` | `~/.gemini/antigravity/skills/deepcloner` | `/deepcloner <URL>` | `NOT_TESTED` |

### Classification Definitions
- **`native_plugin`**: Includes a platform-native plugin manifest (`.codex-plugin/plugin.json` or `.claude-plugin/plugin.json`) alongside skills and commands.
- **`extension`**: Includes a platform-native extension manifest (`gemini-extension.json`) alongside commands and skills.
- **`agent_skill`**: Uses the Agent Skills specification (`SKILL.md` in the platform skill directory). Not a marketplace/native plugin.
- **`experimental_adapter`**: Experimental skill/adapter layout; live host discovery is unverified locally and may require manual invocation.

---

## 2. Browser Extensions (4)

All browser extension packages are built from `browser-extension/build.py` as **Manifest V3** archives with **no `host_permissions`** (user-initiated capture only).

| Browser | Archive | Manifest Version | Browser-Specific Settings | Live Store / Runtime Status |
|---------|---------|------------------|---------------------------|-----------------------------|
| Google Chrome | `deepcloner-chrome.zip` | MV3 (`3`) | None | `NOT_TESTED` |
| Brave | `deepcloner-brave.zip` | MV3 (`3`) | None | `NOT_TESTED` |
| Microsoft Edge | `deepcloner-edge.zip` | MV3 (`3`) | None | `NOT_TESTED` |
| Mozilla Firefox | `deepcloner-firefox.zip` | MV3 (`3`) | `browser_specific_settings.gecko` required | `NOT_TESTED` |

---

## 3. Operating System Matrix

| OS | CI Runner | Python Universal Installer (`universal_installer.py`) | Node.js Scripts (`scripts/*.mjs`) | Browser Extensions (MV3) | Notes |
|----|-----------|-------------------------------------------------------|-----------------------------------|--------------------------|-------|
| **Windows** | `windows-2025` | Supported (Python 3.11+, `PYTHONUTF8=1`) | Supported (Node 22+) | Supported (Chrome / Brave / Edge / Firefox) | Symlinked target paths and path-traversal entries are rejected by installer & validator. |
| **macOS** | `macos-15-intel` | Supported (Python 3.11+) | Supported (Node 22+) | Supported (Chrome / Brave / Edge / Firefox) | Temporary paths normalized for `/private/var` vs `/var` in CI. |
| **Linux** | `ubuntu-24.04` | Supported (Python 3.11 / 3.12) | Supported (Node 22+) | Supported (Chrome / Brave / Edge / Firefox) | Primary release build and security QA runner. |

---

## 4. Additional Distribution Artifacts

- `deepcloner-source.zip` (`source`): Clean source archive excluding `.git`, `.venv`, `dist`, `.env*` (except `.env.example`), `.har`, `.pem`, `.key`, and local capture folders.
- `deepcloner-universal-installer.zip` (`installer`): Self-contained installer bundle with `universal_installer.py`, `install.py`, `adapters/`, and skill payload.
- `dist/sbom.cdx.json`: CycloneDX 1.5 JSON Software Bill of Materials with SHA-256 hashes for all distribution archives.
- `dist/RELEASE_MANIFEST.json`: Structured release manifest containing version, archive list, classification counts, SBOM path, and checksums path.
- `dist/SHA256SUMS.txt`: SHA-256 checksums for all `.zip` archives.
