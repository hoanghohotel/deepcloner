# DeepCloner Universal Installer — 1.5.3

This release packages the updated **DeepCloner 1.5.3 skill**, with a new standard-library Python installer. It installs **Agent Skills**, not native marketplace plugins or JavaScript integrations. No API key, network request, shell execution, or admin rights are required by the installer.

## Quick start

Extract the release ZIP and open a terminal in the `deepcloner` directory.

```bash
python universal_installer.py detect --project /path/to/your/project
python universal_installer.py install --platform codex,claude,gemini,opencode --project /path/to/your/project --dry-run
python universal_installer.py install --platform codex,claude,gemini,opencode --project /path/to/your/project
python universal_installer.py doctor --platform codex,claude,gemini,opencode --project /path/to/your/project
```

For one agent use `--platform claude`, `--platform gemini`, etc. `--platform detect` (default) searches project markers and executable names, but IDE detection can be imperfect. `--platform all` installs all eleven advertised adapters; Codex and Amp intentionally share `.agents/skills/deepcloner`.

For installation into personal account skill folders, use `--scope user`. On Windows, run `py universal_installer.py ...` if `python` does not resolve. Use `--force` only to upgrade old installs; the prior folder is retained in a `.deepcloner-backup-*` directory next to the installed skill after installation. **Back up customized skill folders manually**: `--force` replaces them. No change is made to application code.

## Project installation paths

| Agent | Path |
| --- | --- |
| Codex | `.agents/skills/deepcloner` |
| Claude Code | `.claude/skills/deepcloner` |
| Gemini CLI | `.gemini/skills/deepcloner` |
| Cursor | `.cursor/skills/deepcloner` |
| GitHub Copilot | `.github/skills/deepcloner` |
| Grok | `.grok/skills/deepcloner` (host-dependent; confirm discovery) |
| OpenCode | `.opencode/skills/deepcloner` |
| Cline | `.cline/skills/deepcloner` |
| Windsurf | `.windsurf/skills/deepcloner` |
| Amp | `.agents/skills/deepcloner` (shared with Codex) |
| Qoder | `.qoder/skills/deepcloner` |

`doctor` only verifies that target folders and SKILL.md exist. Restart the agent to confirm actual discovery in its interface. Paths and skill invocation can change between client releases.

## Native plugins vs Agent Skills

An Agent Skill folder installed this way is **not** equivalent to uploading a `.codex-plugin`, `.claude-plugin`, or Gemini extension package. Use platform-specific packages for marketplace/plugin installers. This universal installer does not register plugins or create user accounts.

## Security / troubleshooting

- Runs fully offline; no automatic uploads, AI accounts or credentials.
- Blocks overwrites unless `--force`; refuses symlink destination and unexpected directories.
- `--dry-run` previews paths; install only into directories you own.
- No agent detected? Supply `--platform` explicitly.
- Skill not appearing? Restart the host and check its current Agent Skills location / enablement settings.
- Failed installation? Inspect printed error and rerun; installer attempts to roll back swapped directories.
- For safety, the installer intentionally does not copy browser profiles, HARs, tokens, or existing user evidence.

Legacy `install.py` now delegates to the same installer and no longer writes Gemini slash-command files automatically. Existing command files are left intact. Archive retained backups outside agent discovery roots before deleting them.
