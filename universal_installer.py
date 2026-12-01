#!/usr/bin/env python3
"""DeepCloner Universal Installer — project/user Agent Skills, stdlib only.

Only copies a packaged SKILL.md and supporting data. No app credentials or network access.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import uuid

VERSION = '1.5.3'
SKILL_VERSION = '1.5.3'
MARKER = '.deepcloner-install.json'
# Shared paths intentionally duplicate for codex and amp: plan deduplicates targets.
TARGETS = {
    'codex': '.agents/skills/deepcloner',
    'claude': '.claude/skills/deepcloner',
    'gemini': '.gemini/skills/deepcloner',
    'cursor': '.cursor/skills/deepcloner',
    'copilot': '.github/skills/deepcloner',
    'grok': '.grok/skills/deepcloner',
    'opencode': '.opencode/skills/deepcloner',
    'cline': '.cline/skills/deepcloner',
    'windsurf': '.windsurf/skills/deepcloner',
    'amp': '.agents/skills/deepcloner',
    'qoder': '.qoder/skills/deepcloner',
}
# Optional extras: require no app-specific plugin marketplace flow.
COMMANDS = {'gemini': ('.gemini/commands/deepcloner.toml', 'adapters/gemini-command.toml')}
SOURCE_FOLDERS = ('references', 'scripts', 'extension', 'docs', 'ci-templates')
SOURCE_FILES = ('SKILL.md', 'CHANGELOG.md', 'README.md')


def home_for(name: str) -> Path:
    # Project and user locations use the same documented relative skill roots for
    # supported agents. Some tools may use different custom/global directories.
    if name == 'copilot':
        return Path('~').expanduser() / '.copilot/skills/deepcloner'
    return Path('~').expanduser() / TARGETS[name]


def target_for(name: str, project: Path, scope: str) -> Path:
    return (project / TARGETS[name]) if scope == 'project' else home_for(name)


def detect_agents(project: Path, scope: str = 'project') -> list[str]:
    """Conservative detection from project config folders and PATH. No remote scan."""
    markers = {
        'codex': ('.agents', 'AGENTS.md'), 'claude': ('.claude', 'CLAUDE.md'),
        'gemini': ('.gemini', 'GEMINI.md'), 'cursor': ('.cursor', '.cursorrules'),
        'copilot': ('.github',), 'grok': ('.grok',),
        'opencode': ('.opencode', 'opencode.json'), 'cline': ('.cline', '.clinerules'),
        'windsurf': ('.windsurf', '.windsurfrules'), 'amp': ('.amp',),
        'qoder': ('.qoder',),
    }
    found = []
    for name, probes in markers.items():
        if any((project / p).exists() for p in probes):
            found.append(name)
    # A dedicated executable is a strong hint for CLI agents; do not infer
    # ambiguous IDE installations solely from local executables.
    bins = {'codex':'codex','claude':'claude','gemini':'gemini','opencode':'opencode','amp':'amp','qoder':'qoder'}
    for name, executable in bins.items():
        if name not in found and shutil.which(executable):
            found.append(name)
    return found


def payload(source: Path, to: Path) -> None:
    to.mkdir(parents=True, exist_ok=True)
    for fname in SOURCE_FILES:
        if (source / fname).is_file():
            shutil.copy2(source / fname, to / fname)
    for dirname in SOURCE_FOLDERS:
        if (source / dirname).is_dir():
            shutil.copytree(source / dirname, to / dirname,
                            ignore=shutil.ignore_patterns('__pycache__', '*.pyc', '.DS_Store'))
    (to / MARKER).write_text(json.dumps({'tool':'deepcloner-universal-installer',
        'installer_version':VERSION,'skill_version':SKILL_VERSION}, indent=2) + '\n', encoding='utf-8')


def check_sources(source: Path) -> None:
    if not (source / 'SKILL.md').is_file():
        raise RuntimeError(f'Missing SKILL.md in source {source}')
    if 'name: deepcloner' not in (source / 'SKILL.md').read_text(encoding='utf-8')[:500].splitlines():
        raise RuntimeError('Unexpected SKILL.md manifest; refusing to install')


def resolve_selection(args, project: Path) -> list[str]:
    if args.platform == 'detect':
        picked = detect_agents(project, args.scope)
    elif args.platform == 'all':
        picked = list(TARGETS)
    else:
        picked = [x.strip().lower() for x in args.platform.split(',') if x.strip()]
    invalid = [x for x in picked if x not in TARGETS]
    if invalid:
        raise ValueError('Unsupported platforms: '+ ', '.join(invalid))
    # Keep first per physical installation path (Codex and Amp share one).
    dedup = {}
    for agent in picked:
        d = target_for(agent, project, args.scope)
        dedup.setdefault(d, []).append(agent)
    return picked


def build_plan(agents: list[str], project: Path, scope: str):
    by_dest = {}
    for name in agents:
        dest = target_for(name, project, scope)
        by_dest.setdefault(dest, []).append(name)
    return by_dest


def safe_dest(dest: Path) -> None:
    if dest.is_symlink():
        raise RuntimeError(f'Refusing symlink target: {dest}')
    if dest.exists() and not dest.is_dir():
        raise RuntimeError(f'Refusing non-directory: {dest}')
    if dest.exists():
        skill = dest / 'SKILL.md'
        if skill.is_symlink() or not skill.is_file() or 'name: deepcloner' not in skill.read_text(encoding='utf-8')[:500].splitlines():
            raise RuntimeError(f'Refusing directory without a DeepCloner SKILL.md: {dest}')
    # Parent directory must not be an attacker-controlled symlink.
    for parent in dest.parents:
        if parent.is_symlink():
            raise RuntimeError(f'Refusing symlink parent: {parent}')


def install_plan(plan, source: Path, force: bool, dry_run: bool):
    # Preflight EVERYTHING before touching the first location.
    check_sources(source)
    for dest in plan:
        safe_dest(dest)
        if dest.exists() and not force:
            raise FileExistsError(f'Already exists: {dest}; use --force to upgrade')
    for dest, agents in plan.items():
        print(f'{"PLAN" if dry_run else "INSTALL"} {"/".join(agents)} → {dest}')
    if dry_run:
        return
    # Stage payloads on same filesystem then swap. Backups are rolled back
    # if any destination fails. Never delete a user's preexisting directory.
    swaps = []
    stages = []
    try:
        for dest in plan:
            dest.parent.mkdir(parents=True, exist_ok=True)
            stage = Path(tempfile.mkdtemp(prefix='.deepcloner-stage-', dir=str(dest.parent)))
            stages.append(stage)
            payload(source, stage)
        for dest, stage in zip(plan, stages):
            backup = None
            if dest.exists():
                backup = dest.parent / ('.deepcloner-backup-'+uuid.uuid4().hex)
                dest.rename(backup)
            swaps.append((dest, backup))
            stage.rename(dest)
    except Exception:
        for dest, backup in reversed(swaps):
            if dest.is_dir():
                shutil.rmtree(dest)
            if backup and backup.exists():
                backup.rename(dest)
        raise
    else:
        # Retain prior versions on disk. Never roll back committed installs
        # because deleting a backup failed. Users can remove backups manually.
        for _, backup in swaps:
            if backup is not None:
                print(f'BACKUP retained: {backup}')
    finally:
        for stage in stages:
            if stage.exists():
                shutil.rmtree(stage, ignore_errors=True)


def doctor(plan) -> int:
    failures = 0
    for dest, agents in plan.items():
        ok = dest.is_dir() and not dest.is_symlink() and (dest / 'SKILL.md').is_file()
        marked = (dest / MARKER).is_file()
        detail = 'installed (managed)' if ok and marked else 'installed (legacy/unmanaged)' if ok else 'not installed'
        print(f'[{"OK" if ok else "MISSING"}] {"/".join(agents)}: {dest} — {detail}')
        if not ok:
            failures += 1
    print('Note: doctor checks files only, not live agent discovery or execution.')
    return 1 if failures else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description='DeepCloner universal installer / doctor (offline; stdlib only)')
    parser.add_argument('action', nargs='?', choices=['install','doctor','detect'], default='install')
    parser.add_argument('--platform', default='detect', help='detect | all | codex,claude,gemini,cursor,copilot,grok,opencode,cline,windsurf,amp,qoder')
    parser.add_argument('--scope', choices=['project','user'], default='project')
    parser.add_argument('--project', default='.', help='Project root (default current directory)')
    parser.add_argument('--force', action='store_true', help='Backup and replace existing DeepCloner skill directories')
    parser.add_argument('--dry-run', action='store_true', help='Print actions without writes')
    args = parser.parse_args(argv)
    project = Path(args.project).expanduser().resolve()
    source = Path(__file__).resolve().parent
    try:
        if args.action == 'detect':
            found=detect_agents(project, args.scope)
            print('Detected (heuristic): ' + (', '.join(found) if found else 'none'))
            print('If missing, choose --platform explicitly; browser/IDE detection is not guaranteed.')
            return 0
        selected=resolve_selection(args,project)
        if not selected:
            print('No supported agents detected. Install explicitly with --platform codex or --platform all.')
            return 2
        plan=build_plan(selected,project,args.scope)
        if args.action == 'doctor':
            return doctor(plan)
        install_plan(plan,source,args.force,args.dry_run)
        if not args.dry_run:
            print('Installed. Restart agent/session and verify skill discovery in its UI.')
            print('Codex often uses $deepcloner; invocation differs by host.')
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print('ERROR: '+str(exc),file=sys.stderr)
        return 1

if __name__ == '__main__':
    sys.exit(main())
