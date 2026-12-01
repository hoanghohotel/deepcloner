#!/usr/bin/env python3
"""Package the source extension into browser-specific unpacked directories and ZIPs."""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'extension'
FILES = ('popup.html', 'popup.css', 'popup.js')
BROWSERS = ('chrome', 'brave', 'edge', 'firefox')
ALLOWED_PERMISSIONS = {'activeTab', 'scripting', 'storage'}


def build_manifest(target: str, base_manifest: dict) -> dict:
    """Create a browser-specific Manifest V3 dictionary."""
    manifest = dict(base_manifest)
    manifest['manifest_version'] = 3
    if target == 'firefox':
        manifest['browser_specific_settings'] = {
            'gecko': {
                'id': 'deepcloner-companion@deepcloner.local',
                'strict_min_version': '115.0',
            }
        }
    else:
        manifest['minimum_chrome_version'] = '114'
    return manifest


def validate_extension_package(target: str, archive: pathlib.Path) -> None:
    """Validate browser extension ZIP root structure, manifest, and permissions."""
    with zipfile.ZipFile(archive, 'r') as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f'Corrupt entry {bad} in {archive}')
        names = set(zf.namelist())
        expected = {'manifest.json', *FILES}
        if names != expected:
            raise RuntimeError(f'Unexpected archive contents in {archive}: {sorted(names)}')
        manifest = json.loads(zf.read('manifest.json').decode('utf-8'))
        if manifest.get('manifest_version') != 3:
            raise RuntimeError(f'Expected MV3 in {archive}')
        if 'host_permissions' in manifest:
            raise RuntimeError(f'Disallowed host_permissions in {archive}')
        perms = set(manifest.get('permissions', []))
        if not perms.issubset(ALLOWED_PERMISSIONS):
            raise RuntimeError(f'Disallowed permissions in {archive}: {sorted(perms - ALLOWED_PERMISSIONS)}')
        if target == 'firefox' and 'browser_specific_settings' not in manifest:
            raise RuntimeError(f'Missing browser_specific_settings for firefox in {archive}')
        if target != 'firefox' and 'browser_specific_settings' in manifest:
            raise RuntimeError(f'Unexpected browser_specific_settings for {target} in {archive}')


def build(output):
    """Build and validate unpacked directories and ZIPs for Chrome, Brave, Edge, and Firefox."""
    output = pathlib.Path(output).expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    base_manifest = json.loads((SOURCE / 'manifest.json').read_text(encoding='utf-8'))
    results = []
    for target in BROWSERS:
        dest = output / target
        dest.mkdir(parents=True, exist_ok=True)
        manifest = build_manifest(target, base_manifest)
        (dest / 'manifest.json').write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + '\n',
            encoding='utf-8',
        )
        for file in FILES:
            shutil.copy2(SOURCE / file, dest / file)
        archive = output / f'deepcloner-{target}.zip'
        with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
            for file in ('manifest.json', *FILES):
                z.write(dest / file, file)
        validate_extension_package(target, archive)
        results.append((target, dest, archive))
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', default=str(ROOT / 'dist' / 'extensions'))
    args = parser.parse_args()
    for name, folder, archive in build(args.out):
        print(f'{name}: unpacked={folder} zip={archive}')
