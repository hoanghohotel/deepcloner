# DeepCloner Roadmap

## Released

- **v1.5.5 — Universal Distribution**: Canonical 11-platform adapter registry (`native_plugin`, `extension`, `agent_skill`, `experimental_adapter`), `scripts/build_distributions.py`, `scripts/validate_packages.py` with `SHA256SUMS.txt`, upgraded `universal_installer.py` (`rollback`, `uninstall`, `version`, `export`, `--interactive`, integrity checks), browser extension packaging (`deepcloner-{chrome,brave,edge,firefox}.zip`), release workflow, and governance templates.
- **v1.5.3 — Stability & Security Audit**: Hardened verifier, safer installer backups, URL query/fragment redaction, CI OS/browser smoke gates.
- **v1.5.2 — Universal Installer**: Stdlib-only project/user installer and `doctor`.
- **v1.5.1 — I18n-First Scaffolding**: Locale catalog extraction and missing-key checks.
- **v1.5.0 — Blueprint & Web AI Bridge**: Offline route/state blueprint extraction and manual web AI handoff.
- **v1.4.0 — Universal Browser Companion**: MV3 extension for Chrome, Brave, Edge, and Firefox.

## Planned (Not Yet Released)

- Live agent discovery verification across each host IDE/CLI runtime.
- Visual QA semantic verification beyond pixel-diff heuristics.
- Automated route/popup discovery within explicit authorization boundaries.
- Production store submissions (Chrome Web Store, Edge Add-ons, Firefox AMO).
