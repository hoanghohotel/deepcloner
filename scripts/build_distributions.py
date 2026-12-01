#!/usr/bin/env python3
"""Build all DeepCloner v1.5.5 distribution archives into dist/."""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path, PurePosixPath
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / 'adapters' / 'registry.json'

SKILL_FILES = ('SKILL.md', 'CHANGELOG.md', 'README.md')
SKILL_FOLDERS = ('references', 'scripts', 'extension', 'docs', 'ci-templates')

EXCLUDED_DIRS = {
    '.git', '.venv', 'venv', 'node_modules', '__pycache__', '.pytest_cache',
    'dist', 'playwright-report', 'test-results', '.deepcloner', 'profiles',
    'captures', 'evidence',
}
EXCLUDED_FILES = {'.DS_Store', 'Thumbs.db', '.env', 'reviewed-capture.json'}
EXCLUDED_SUFFIXES = ('.pyc', '.pyo', '.pem', '.key', '.har')


def load_registry(registry_path: Path = REGISTRY_PATH) -> dict:
    """Load the canonical platform adapter registry."""
    return json.loads(registry_path.read_text(encoding='utf-8'))


def _is_excluded(rel: Path) -> bool:
    parts = rel.parts
    if any(part in EXCLUDED_DIRS for part in parts):
        return True
    name = rel.name
    if name in EXCLUDED_FILES or name.startswith('.env.'):
        if name != '.env.example':
            return True
    if name.endswith(EXCLUDED_SUFFIXES):
        return True
    if name.startswith(('storage-state', 'storage_state')) and name.endswith('.json'):
        return True
    return False


def _write_dir_to_zip(zf: zipfile.ZipFile, src_dir: Path, arc_prefix: PurePosixPath) -> None:
    if not src_dir.is_dir():
        return
    for item in sorted(src_dir.rglob('*')):
        if not item.is_file():
            continue
        rel = item.relative_to(src_dir)
        if _is_excluded(rel):
            continue
        zf.write(item, (arc_prefix / PurePosixPath(*rel.parts)).as_posix())


def _write_skill_payload(zf: zipfile.ZipFile, root: Path, skill_prefix: PurePosixPath) -> None:
    for fname in SKILL_FILES:
        src = root / fname
        if src.is_file():
            zf.write(src, (skill_prefix / fname).as_posix())
    for dname in SKILL_FOLDERS:
        _write_dir_to_zip(zf, root / dname, skill_prefix / dname)


def _plugin_manifest(platform: str, meta: dict, version: str) -> dict:
    base = {
        'name': 'deepcloner',
        'version': version,
        'description': 'Evidence-first authorized website reconstruction, Blueprint extraction, and i18n scaffolding.',
        'skills': './skills/',
        'classification': meta['classification'],
        'live_discovery': meta.get('live_discovery', 'NOT_TESTED'),
    }
    if platform == 'claude':
        base['commands'] = './commands/'
    elif platform == 'gemini':
        base['contextFileName'] = 'skills/deepcloner/SKILL.md'
        base['commands'] = './commands/'
    return base


def build_agent_archive(
    platform: str,
    meta: dict,
    version: str,
    out_dir: Path,
    root: Path = ROOT,
) -> Path:
    """Build a single AI agent distribution ZIP according to adapters/registry.json."""
    out_dir.mkdir(parents=True, exist_ok=True)
    archive = out_dir / meta['archive_name']
    skill_prefix = PurePosixPath(meta['archive_skill_dir'])
    classification = meta['classification']

    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as zf:
        _write_skill_payload(zf, root, skill_prefix)

        if classification in ('native_plugin', 'extension'):
            manifest_data = _plugin_manifest(platform, meta, version)
            zf.writestr(
                meta['manifest_path'],
                json.dumps(manifest_data, ensure_ascii=False, indent=2) + '\n',
            )
            cmd_file = meta.get('command_file')
            cmd_src = meta.get('command_source')
            if cmd_file and cmd_src and (root / cmd_src).is_file():
                zf.write(root / cmd_src, cmd_file)

        adapter_doc = meta.get('adapter_doc')
        if adapter_doc and (root / adapter_doc).is_file():
            zf.write(root / adapter_doc, PurePosixPath(adapter_doc).as_posix())

    return archive


def build_source_archive(out_dir: Path, root: Path = ROOT) -> Path:
    """Build clean deepcloner-source.zip excluding build artifacts and sensitive files."""
    out_dir.mkdir(parents=True, exist_ok=True)
    archive = out_dir / 'deepcloner-source.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as zf:
        for item in sorted(root.rglob('*')):
            if not item.is_file():
                continue
            rel = item.relative_to(root)
            if _is_excluded(rel):
                continue
            zf.write(item, PurePosixPath(*rel.parts).as_posix())
    return archive


def build_universal_installer_archive(out_dir: Path, root: Path = ROOT) -> Path:
    """Build self-contained deepcloner-universal-installer.zip."""
    out_dir.mkdir(parents=True, exist_ok=True)
    archive = out_dir / 'deepcloner-universal-installer.zip'
    top_files = ('universal_installer.py', 'install.py', *SKILL_FILES)
    top_dirs = ('adapters', *SKILL_FOLDERS)
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as zf:
        for fname in top_files:
            src = root / fname
            if src.is_file():
                zf.write(src, fname)
        for dname in top_dirs:
            _write_dir_to_zip(zf, root / dname, PurePosixPath(dname))
    return archive


def _load_browser_builder(root: Path = ROOT):
    spec = importlib.util.spec_from_file_location('browser_build', root / 'browser-extension' / 'build.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.build


def build_all(out_dir: Path, root: Path = ROOT) -> dict:
    """Build source, universal installer, 11 agent archives, and 4 browser extension archives."""
    out_dir = Path(out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    registry = load_registry(root / 'adapters' / 'registry.json')
    version = registry['version']

    artifacts = []

    src_zip = build_source_archive(out_dir, root)
    artifacts.append({
        'name': 'source',
        'archive': src_zip.name,
        'classification': 'source',
        'live_discovery': 'NOT_APPLICABLE',
    })

    inst_zip = build_universal_installer_archive(out_dir, root)
    artifacts.append({
        'name': 'universal-installer',
        'archive': inst_zip.name,
        'classification': 'installer',
        'live_discovery': 'NOT_APPLICABLE',
    })

    for platform, meta in registry['platforms'].items():
        agent_zip = build_agent_archive(platform, meta, version, out_dir, root)
        artifacts.append({
            'name': platform,
            'display_name': meta['display_name'],
            'archive': agent_zip.name,
            'classification': meta['classification'],
            'manifest_path': meta['manifest_path'],
            'live_discovery': meta.get('live_discovery', 'NOT_TESTED'),
        })

    browser_build = _load_browser_builder(root)
    ext_dir = out_dir / 'extensions'
    for browser_name, _unpacked, archive_path in browser_build(ext_dir):
        flat_dest = out_dir / archive_path.name
        shutil.copy2(archive_path, flat_dest)
        artifacts.append({
            'name': f'browser-{browser_name}',
            'archive': flat_dest.name,
            'classification': 'browser_extension',
            'manifest_path': 'manifest.json',
            'live_discovery': 'NOT_TESTED',
        })

    manifest = {
        'package': registry['package_name'],
        'version': version,
        'artifacts': artifacts,
    }
    (out_dir / 'distribution-manifest.json').write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + '\n',
        encoding='utf-8',
    )
    return manifest


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Build DeepCloner universal distribution packages.')
    parser.add_argument('--out', default=str(ROOT / 'dist'), help='Output directory (default: dist/)')
    args = parser.parse_args(argv)
    manifest = build_all(Path(args.out))
    print(f"Built {len(manifest['artifacts'])} distribution archives for v{manifest['version']} in {Path(args.out).resolve()}")
    for item in manifest['artifacts']:
        print(f"  - {item['archive']} [{item['classification']}]")
    return 0


if __name__ == '__main__':
    sys.exit(main())
