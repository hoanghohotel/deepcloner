#!/usr/bin/env python3
"""Validate all DeepCloner distribution ZIPs, manifests, security, and SHA256SUMS.txt."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / 'adapters' / 'registry.json'

FORBIDDEN_NAMES = {'.DS_Store', 'Thumbs.db', '.env', 'reviewed-capture.json'}
FORBIDDEN_PARTS = {'__pycache__', '.git', '.venv', 'venv', 'node_modules', '.pytest_cache'}
FORBIDDEN_SUFFIXES = ('.pyc', '.pyo', '.pem', '.key', '.har')

DISALLOWED_CONTENT_RULES = (
    ('aws_access_key', re.compile(r'\bAKIA[0-9A-Z]{16}\b')),
    ('private_key_block', re.compile(r'-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----')),
    ('github_pat', re.compile(r'\b(?:ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{20,})\b')),
    ('openai_key', re.compile(r'\bsk-(?:proj-)?[A-Za-z0-9]{20,}\b')),
    ('slack_token', re.compile(r'\bxox[baprs]-[0-9A-Za-z-]{10,}\b')),
)


def _detect_disallowed_rule(content: str) -> str | None:
    if DISALLOWED_CONTENT_RULES[0][1].search(content):
        return 'aws_access_key'
    if DISALLOWED_CONTENT_RULES[1][1].search(content):
        return 'private_key_block'
    if DISALLOWED_CONTENT_RULES[2][1].search(content):
        return 'github_pat'
    if DISALLOWED_CONTENT_RULES[3][1].search(content):
        return 'openai_key'
    if DISALLOWED_CONTENT_RULES[4][1].search(content):
        return 'slack_token'
    return None

TEXT_EXTENSIONS = {
    '.md', '.json', '.toml', '.yml', '.yaml', '.py', '.js', '.mjs',
    '.html', '.css', '.txt', '.sh', '.mmd',
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def generate_checksums(dist_dir: Path) -> Path:
    """Generate SHA256SUMS.txt for all .zip archives in dist_dir."""
    zips = sorted(p for p in dist_dir.glob('*.zip') if p.is_file())
    lines = [f'{sha256_file(p)}  {p.name}' for p in zips]
    sums_path = dist_dir / 'SHA256SUMS.txt'
    sums_path.write_text('\n'.join(lines) + ('\n' if lines else ''), encoding='utf-8')
    return sums_path


def verify_checksums(dist_dir: Path) -> list[str]:
    """Verify SHA256SUMS.txt matches all .zip files in dist_dir."""
    errors = []
    sums_path = dist_dir / 'SHA256SUMS.txt'
    if not sums_path.is_file():
        return [f'Missing {sums_path}']
    recorded = {}
    for line in sums_path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 2:
            errors.append(f'Malformed SHA256SUMS line: {line}')
            continue
        digest, name = parts
        recorded[name] = digest

    actual_zips = {p.name: p for p in dist_dir.glob('*.zip') if p.is_file()}
    for name in sorted(actual_zips):
        if name not in recorded:
            errors.append(f'Archive missing from SHA256SUMS.txt: {name}')
        elif sha256_file(actual_zips[name]) != recorded[name]:
            errors.append(f'Checksum mismatch for {name}')
    for name in sorted(recorded):
        if name not in actual_zips:
            errors.append(f'Checksum listed for missing archive: {name}')
    return errors


def _validate_archive_paths_and_secrets(zf: zipfile.ZipFile, archive_name: str) -> list[str]:
    errors = []
    bad_entry = zf.testzip()
    if bad_entry is not None:
        errors.append(f'{archive_name}: corrupt ZIP entry {bad_entry}')
        return errors

    for info in zf.infolist():
        name = info.filename
        if '\\' in name or name.startswith('/') or re.match(r'^[A-Za-z]:', name):
            errors.append(f'{archive_name}: unsafe archive path {name}')
            continue
        parts = PurePosixPath(name).parts
        if '..' in parts:
            errors.append(f'{archive_name}: path traversal in {name}')
        if any(part in FORBIDDEN_PARTS for part in parts):
            errors.append(f'{archive_name}: forbidden directory in {name}')
        base = parts[-1] if parts else ''
        if base in FORBIDDEN_NAMES or base.endswith(FORBIDDEN_SUFFIXES):
            errors.append(f'{archive_name}: forbidden file {name}')

        if not info.is_dir() and PurePosixPath(name).suffix.lower() in TEXT_EXTENSIONS:
            try:
                content = zf.read(name).decode('utf-8', errors='replace')
            except Exception as exc:
                errors.append(f'{archive_name}: unreadable entry {name}: {exc}')
                continue
            matched_rule = _detect_disallowed_rule(content)
            if matched_rule is not None:
                errors.append(f'{archive_name}: disallowed pattern ({matched_rule}) in {name}')
    return errors


def _validate_skill_frontmatter(text: str, context: str) -> list[str]:
    lines = text.splitlines()
    if len(lines) < 3 or lines[0].strip() != '---':
        return [f'{context}: SKILL.md missing YAML frontmatter opening ---']
    try:
        end_idx = lines[1:].index('---') + 1
    except ValueError:
        return [f'{context}: SKILL.md missing YAML frontmatter closing ---']
    fm = '\n'.join(lines[1:end_idx])
    errors = []
    if 'name: deepcloner' not in fm:
        errors.append(f'{context}: SKILL.md frontmatter missing "name: deepcloner"')
    if 'description:' not in fm:
        errors.append(f'{context}: SKILL.md frontmatter missing "description:"')
    return errors


def _validate_version_consistency(root: Path, expected_version: str) -> list[str]:
    errors = []
    inst_path = root / 'universal_installer.py'
    inst = inst_path.read_text(encoding='utf-8')
    try:
        spec = importlib.util.spec_from_file_location('deepcloner_installer_check', inst_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        inst_ver = getattr(mod, 'VERSION', None)
        skill_ver = getattr(mod, 'SKILL_VERSION', None)
        fallback_ver = mod._canonical_version() if hasattr(mod, '_canonical_version') else inst_ver
        if inst_ver != expected_version:
            errors.append(f'universal_installer.py VERSION ({inst_ver}) != {expected_version}')
        if skill_ver != expected_version:
            errors.append(f'universal_installer.py SKILL_VERSION ({skill_ver}) != {expected_version}')
        if fallback_ver != expected_version or f"'{expected_version}'" not in inst:
            errors.append(f'universal_installer.py default canonical version does not match {expected_version}')
    except Exception as exc:
        errors.append(f'Failed to inspect universal_installer.py versions: {exc}')

    ext_manifest = json.loads((root / 'extension' / 'manifest.json').read_text(encoding='utf-8'))
    if ext_manifest.get('version') != expected_version:
        errors.append(f'extension/manifest.json version {ext_manifest.get("version")} != {expected_version}')
    changelog = (root / 'CHANGELOG.md').read_text(encoding='utf-8')
    if f'## [{expected_version}]' not in changelog:
        errors.append(f'CHANGELOG.md missing section for [{expected_version}]')
    compat_path = root / 'COMPATIBILITY_MATRIX.md'
    if compat_path.is_file():
        compat = compat_path.read_text(encoding='utf-8')
        if f'v{expected_version}' not in compat:
            errors.append(f'COMPATIBILITY_MATRIX.md missing reference to v{expected_version}')
    return errors


def validate_all(
    dist_dir: Path,
    root: Path = ROOT,
    verify_sums: bool = False,
) -> dict:
    """Validate all archives in dist_dir and return a structured report."""
    dist_dir = Path(dist_dir).expanduser().resolve()
    registry = json.loads((root / 'adapters' / 'registry.json').read_text(encoding='utf-8'))
    expected_version = registry['version']
    errors: list[str] = []
    warnings: list[str] = []
    checked_archives: list[str] = []

    errors.extend(_validate_version_consistency(root, expected_version))

    expected_archives = {
        'deepcloner-source.zip',
        'deepcloner-universal-installer.zip',
        *(m['archive_name'] for m in registry['platforms'].values()),
        'deepcloner-chrome.zip',
        'deepcloner-brave.zip',
        'deepcloner-edge.zip',
        'deepcloner-firefox.zip',
    }

    for arch_name in sorted(expected_archives):
        arch_path = dist_dir / arch_name
        if not arch_path.is_file():
            errors.append(f'Missing expected archive: {arch_name}')
            continue
        checked_archives.append(arch_name)
        with zipfile.ZipFile(arch_path, 'r') as zf:
            errors.extend(_validate_archive_paths_and_secrets(zf, arch_name))
            names = set(zf.namelist())

            if arch_name == 'deepcloner-source.zip':
                for req in ('SKILL.md', 'universal_installer.py', 'install.py', 'adapters/registry.json'):
                    if req not in names:
                        errors.append(f'{arch_name}: missing {req}')
                if 'SKILL.md' in names:
                    errors.extend(_validate_skill_frontmatter(zf.read('SKILL.md').decode('utf-8'), arch_name))
            elif arch_name == 'deepcloner-universal-installer.zip':
                for req in ('universal_installer.py', 'install.py', 'SKILL.md', 'adapters/registry.json'):
                    if req not in names:
                        errors.append(f'{arch_name}: missing {req}')
                if 'SKILL.md' in names:
                    errors.extend(_validate_skill_frontmatter(zf.read('SKILL.md').decode('utf-8'), arch_name))
            elif arch_name.startswith('deepcloner-') and arch_name.replace('deepcloner-', '').replace('.zip', '') in ('chrome', 'brave', 'edge', 'firefox'):
                browser = arch_name.replace('deepcloner-', '').replace('.zip', '')
                for req in ('manifest.json', 'popup.html', 'popup.css', 'popup.js'):
                    if req not in names:
                        errors.append(f'{arch_name}: missing root {req}')
                if 'manifest.json' in names:
                    m = json.loads(zf.read('manifest.json').decode('utf-8'))
                    if m.get('manifest_version') != 3:
                        errors.append(f'{arch_name}: manifest_version != 3')
                    if m.get('version') != expected_version:
                        errors.append(f'{arch_name}: version {m.get("version")} != {expected_version}')
                    if 'host_permissions' in m:
                        errors.append(f'{arch_name}: forbidden host_permissions')
                    if browser == 'firefox' and 'browser_specific_settings' not in m:
                        errors.append(f'{arch_name}: missing browser_specific_settings')
                    if browser != 'firefox' and 'browser_specific_settings' in m:
                        errors.append(f'{arch_name}: unexpected browser_specific_settings')
            else:
                # Agent platform archive
                plat_entry = next(
                    (p, m) for p, m in registry['platforms'].items() if m['archive_name'] == arch_name
                )
                plat_name, meta = plat_entry
                skill_md = f"{meta['archive_skill_dir']}/SKILL.md"
                if skill_md not in names:
                    errors.append(f'{arch_name}: missing {skill_md}')
                else:
                    errors.extend(_validate_skill_frontmatter(zf.read(skill_md).decode('utf-8'), arch_name))
                for req_dir in ('scripts/', 'references/'):
                    prefix = f"{meta['archive_skill_dir']}/{req_dir}"
                    if not any(n.startswith(prefix) for n in names):
                        errors.append(f'{arch_name}: missing {prefix}')
                if meta['manifest_path'] not in names:
                    errors.append(f'{arch_name}: missing manifest {meta["manifest_path"]}')
                elif meta['classification'] in ('native_plugin', 'extension'):
                    pm = json.loads(zf.read(meta['manifest_path']).decode('utf-8'))
                    if pm.get('version') != expected_version:
                        errors.append(f'{arch_name}: manifest version {pm.get("version")} != {expected_version}')
                    if pm.get('classification') != meta['classification']:
                        errors.append(f'{arch_name}: manifest classification mismatch')
                if meta.get('command_file') and meta['command_file'] not in names:
                    errors.append(f'{arch_name}: missing command file {meta["command_file"]}')

    if verify_sums:
        errors.extend(verify_checksums(dist_dir))

    discovery_status = {}
    for plat, meta in registry['platforms'].items():
        exe = meta.get('executable')
        installed = bool(exe and shutil.which(exe))
        discovery_status[plat] = {
            'classification': meta['classification'],
            'executable_found': installed,
            'live_discovery': 'NOT_TESTED',
        }
        if not installed:
            warnings.append(f'{plat}: runtime not installed locally; live discovery is NOT_TESTED')

    return {
        'ok': len(errors) == 0,
        'version': expected_version,
        'checked_archives': checked_archives,
        'errors': errors,
        'warnings': warnings,
        'discovery_status': discovery_status,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Validate DeepCloner distribution packages and checksums.')
    parser.add_argument('--dir', default=str(ROOT / 'dist'), help='Distribution directory (default: dist/)')
    parser.add_argument('--generate-checksums', action='store_true', help='Generate SHA256SUMS.txt in --dir')
    parser.add_argument('--verify-checksums', action='store_true', help='Verify SHA256SUMS.txt in --dir')
    parser.add_argument('--json', action='store_true', help='Output JSON report')
    args = parser.parse_args(argv)

    dist_dir = Path(args.dir).expanduser().resolve()
    if args.generate_checksums:
        sums = generate_checksums(dist_dir)
        if not args.json:
            print(f'Generated {sums}')

    report = validate_all(dist_dir, ROOT, verify_sums=args.verify_checksums)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"Validated {len(report['checked_archives'])} archives for v{report['version']}: {'PASS' if report['ok'] else 'FAIL'}")
        for err in report['errors']:
            print(f'  ERROR: {err}', file=sys.stderr)
        print('Live agent discovery status: NOT_TESTED (offline package validation only).')
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
