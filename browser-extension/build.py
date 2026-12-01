#!/usr/bin/env python3
"""Package the source extension into browser-specific unpacked directories and ZIPs."""
import argparse
import json
import pathlib
import shutil
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'extension'
FILES = ('popup.html', 'popup.css', 'popup.js')


def build(output):
    output = pathlib.Path(output).expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    results = []
    for target in ('chrome', 'brave', 'edge', 'firefox'):
        dest = output / target
        dest.mkdir(parents=True, exist_ok=True)
        manifest = json.loads((SOURCE / 'manifest.json').read_text(encoding='utf-8'))
        if target == 'firefox':
            manifest['browser_specific_settings'] = {'gecko': {'id': 'deepcloner-companion@deepcloner.local', 'strict_min_version': '115.0'}}
        (dest / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        for file in FILES:
            shutil.copy2(SOURCE / file, dest / file)
        archive = output / f'deepcloner-{target}-1.4.0.zip'
        with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
            for file in ('manifest.json', *FILES):
                z.write(dest / file, file)
        results.append((target, dest, archive))
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', default=str(ROOT / 'dist' / 'extensions'))
    args = parser.parse_args()
    for name, folder, archive in build(args.out):
        print(f'{name}: unpacked={folder} zip={archive}')
