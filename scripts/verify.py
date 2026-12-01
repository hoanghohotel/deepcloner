#!/usr/bin/env python3
"""Validate run evidence, not the truth of manually supplied test/review claims."""
import argparse
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit
from PIL import Image, ImageChops

MODES = {'foundation', 'selective', 'full', 'extend'}
STATUSES = {'PARTIAL', 'BLOCKED', 'VISUAL_MISMATCH', 'NOT_STARTED', 'VERIFIED'}
MAX_PIXELS = 40_000_000
MAX_BYTES = 50 * 1024 * 1024


def verify(root, manifest, requested_mode=None):
    errors = []
    if not isinstance(manifest, dict):
        return ['manifest must be an object'], None, 0
    mode = manifest.get('mode')
    if not isinstance(mode, str) or mode not in MODES:
        errors.append('invalid mode')
    if requested_mode is not None and requested_mode != mode:
        errors.append('mode mismatch')
    if type(manifest.get('schemaVersion')) is not int or manifest['schemaVersion'] != 1:
        errors.append('unsupported manifest schema')
    try:
        url = urlsplit(manifest.get('url', ''))
        if url.scheme not in ('http', 'https') or not url.hostname or url.username or url.password:
            raise ValueError('invalid URL')
    except (ValueError, TypeError, AttributeError):
        errors.append('invalid URL')
    scope = manifest.get('scope')
    if not isinstance(scope, dict):
        errors.append('scope must be an object')
        scope = {}
    routes = manifest.get('routes')
    if not isinstance(routes, list):
        errors.append('routes must be an array')
        routes = []
    paths = set()
    verified = set()
    archetypes = set()

    def evidence(value):
        if not isinstance(value, str) or not value or Path(value).is_absolute():
            return None
        try:
            x = (root / value).resolve()
            if x.is_relative_to(root) and x.is_file() and 0 < x.stat().st_size <= MAX_BYTES:
                return x
        except (OSError, ValueError, RuntimeError):
            pass
        return None

    def png(path):
        with Image.open(path) as img:
            if img.format != 'PNG' or img.width * img.height > MAX_PIXELS:
                raise ValueError('expected bounded PNG screenshot')
            img.verify()
        with Image.open(path) as img:
            return img.convert('RGB')

    for i, route in enumerate(routes):
        if not isinstance(route, dict):
            errors.append(f'route[{i}]: not an object')
            continue
        path = route.get('path')
        if not isinstance(path, str) or not path.startswith('/') or path.startswith('//'):
            errors.append(f'route[{i}]: invalid path')
            continue
        if path in paths:
            errors.append(f'{path}: duplicate path')
        paths.add(path)
        status = route.get('status')
        if not isinstance(status, str) or status not in STATUSES:
            errors.append(f'{path}: invalid status')
        if status != 'VERIFIED':
            continue
        start = len(errors)
        files = []
        for field in ('referenceScreenshot', 'localScreenshot', 'diffScreenshot'):
            f = evidence(route.get(field))
            if f is None:
                errors.append(f'{path}: missing or unsafe {field}')
            else:
                files.append(f)
        if len(files) == 3:
            if len(set(files)) != 3:
                errors.append(f'{path}: screenshots must use distinct files')
            else:
                try:
                    ref, local, diff = map(png, files)
                    if ref.size != local.size or diff.size != ref.size:
                        errors.append(f'{path}: screenshot size mismatch')
                    elif ImageChops.difference(ImageChops.difference(ref, local), diff).getbbox() is not None:
                        errors.append(f'{path}: diff does not match reference/local pixels')
                except (OSError, ValueError, Image.DecompressionBombError, SyntaxError) as exc:
                    errors.append(f'{path}: invalid screenshot: {exc}')
        for field in ('interactionTest', 'responsiveTest', 'visualReview'):
            if route.get(field) != 'PASS':
                errors.append(f'{path}: {field} not PASS')
        if len(errors) == start:
            verified.add(path)
            archetype = route.get('archetype')
            if isinstance(archetype, str) and archetype.strip():
                archetypes.add(archetype)
    if not evidence(manifest.get('report')):
        errors.append('missing or unsafe run report')
    if mode == 'foundation' and not archetypes:
        errors.append('foundation requires verified archetype')
    if mode == 'selective':
        selected = scope.get('selectedRoutes')
        if not isinstance(selected, list) or not selected:
            errors.append('selective requires nonempty selectedRoutes')
        else:
            for item in selected:
                if not isinstance(item, str) or item not in verified:
                    errors.append(f'selected route not verified: {item!r}')
    if mode == 'full':
        if scope.get('discoveryComplete') is not True:
            errors.append('discovery not complete')
        if not routes or len(verified) != len(routes):
            errors.append('in-scope routes not all verified')
    if mode == 'extend' and scope.get('extensionTestsPassed') is not True:
        errors.append('extension tests not passed')
    return errors, mode, len(verified)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run-dir', required=True)
    p.add_argument('--mode', choices=sorted(MODES))
    a = p.parse_args()
    root = Path(a.run_dir).resolve()
    try:
        m = json.loads((root / 'manifest.json').read_text(encoding='utf8'))
        errors, mode, count = verify(root, m, a.mode)
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        errors, mode, count = [f'cannot validate manifest: {exc}'], a.mode, 0
    print(json.dumps({'status': 'FAIL' if errors else 'PASS', 'mode': mode,
                      'verifiedRoutes': count, 'errors': errors,
                      'limitation': 'Evidence consistency only; not proof of functional correctness or fidelity.'}, indent=2))
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
