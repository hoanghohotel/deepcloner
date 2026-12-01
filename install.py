#!/usr/bin/env python3
"""DeepCloner portable project-scoped installer. Standard library only."""
import argparse
import pathlib
import shutil
import sys

PLATFORMS = {
    'codex': '.agents/skills/deepcloner',
    'claude': '.claude/skills/deepcloner',
    'gemini': '.gemini/skills/deepcloner',
    'cursor': '.cursor/skills/deepcloner',
    'copilot': '.github/skills/deepcloner',
    'grok': '.grok/skills/deepcloner',
}


def install(source, dest, force):
    if dest.exists() and not force:
        raise FileExistsError(f'{dest} already exists. Use --force to replace this skill.')
    if dest.exists():
        if not dest.is_dir() or dest.is_symlink():
            raise ValueError(f'Refusing to replace non-directory or symlink: {dest}')
        shutil.rmtree(dest)
    shutil.copytree(source, dest, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    return dest


def main():
    parser = argparse.ArgumentParser(description='Install DeepCloner into a project.')
    parser.add_argument('--platform', choices=['all', *PLATFORMS], default='all')
    parser.add_argument('--project', default='.', help='Project root directory')
    parser.add_argument('--force', action='store_true', help='Replace only an existing deepcloner skill/command')
    args = parser.parse_args()
    root = pathlib.Path(__file__).resolve().parent
    project = pathlib.Path(args.project).expanduser().resolve()
    if not (root / 'SKILL.md').is_file():
        parser.error('Cannot find SKILL.md next to install.py')
    targets = list(PLATFORMS) if args.platform == 'all' else [args.platform]
    project.mkdir(parents=True, exist_ok=True)

    # Preflight: don't partially install over an existing skill without --force.
    expected = [project / PLATFORMS[name] for name in targets]
    if 'gemini' in targets:
        expected.append(project / '.gemini/commands/deepcloner.toml')
    conflicts = [str(p) for p in expected if p.exists()]
    if conflicts and not args.force:
        parser.error('Existing paths; use --force to replace: ' + ', '.join(conflicts))

    for name in targets:
        dest = project / PLATFORMS[name]
        dest.parent.mkdir(parents=True, exist_ok=True)
        # Only files required by the skill. Keep platform command adapters separate.
        if dest.exists():
            if dest.is_symlink() or not dest.is_dir():
                parser.error(f'Refusing to overwrite unsafe path: {dest}')
            shutil.rmtree(dest)
        dest.mkdir()
        for f in ['SKILL.md', 'CHANGELOG.md']:
            shutil.copy2(root / f, dest / f)
        for folder in ['references', 'scripts', 'extension', 'docs']:
            shutil.copytree(root / folder, dest / folder)
        print(f'Installed {name}: {dest}')
        if name == 'gemini':
            command = project / '.gemini/commands/deepcloner.toml'
            command.parent.mkdir(parents=True, exist_ok=True)
            if command.exists() and (command.is_dir() or command.is_symlink()):
                parser.error(f'Refusing to replace unsafe command: {command}')
            shutil.copy2(root / 'adapters/gemini-command.toml', command)
            print(f'Installed Gemini slash command: {command}')

    print('\nUsage:')
    print('  Cursor / Claude Code / Gemini CLI / GitHub Copilot / Grok Build: /deepcloner https://example.com')
    print('  Codex: $deepcloner https://example.com')
    print('  If not listed in the slash menu, restart the agent/session and verify skill discovery.')

if __name__ == '__main__':
    main()
