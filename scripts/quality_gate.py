#!/usr/bin/env python3
"""DeepCloner Quality Gate runner.

Outputs a machine-readable JSON report using explicit statuses:
PASS, FAIL, BLOCKED, NOT_TESTED, NOT_APPLICABLE.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

VALID_STATUSES = {'PASS', 'FAIL', 'BLOCKED', 'NOT_TESTED', 'NOT_APPLICABLE'}
ROOT = Path(__file__).resolve().parents[1]


def check_unittest(root: Path) -> dict:
    proc = subprocess.run(
        [sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-v'],
        cwd=str(root),
        capture_output=True,
        text=True,
        check=False,
    )
    return {
        'id': 'python-unittest',
        'status': 'PASS' if proc.returncode == 0 else 'FAIL',
        'exitCode': proc.returncode,
        'details': 'Ran unittest discover -s tests',
    }


def check_coverage(root: Path, threshold: float = 80.0) -> dict:
    if importlib.util.find_spec('pytest') is None or importlib.util.find_spec('pytest_cov') is None:
        return {
            'id': 'python-coverage',
            'status': 'NOT_TESTED',
            'thresholdPercent': threshold,
            'coveragePercent': None,
            'details': 'pytest or pytest-cov not installed in current Python environment',
        }
    with tempfile.TemporaryDirectory() as td:
        cov_json = Path(td) / 'coverage.json'
        proc = subprocess.run(
            [
                sys.executable, '-m', 'pytest',
                '--cov=scripts', '--cov=universal_installer',
                f'--cov-report=json:{cov_json}',
                '-q',
            ],
            cwd=str(root),
            capture_output=True,
            text=True,
            check=False,
        )
        pct = None
        if cov_json.is_file():
            data = json.loads(cov_json.read_text(encoding='utf-8'))
            pct = round(float(data.get('totals', {}).get('percent_covered', 0.0)), 2)
        passed = proc.returncode == 0 and pct is not None and pct >= threshold
        return {
            'id': 'python-coverage',
            'status': 'PASS' if passed else 'FAIL',
            'thresholdPercent': threshold,
            'coveragePercent': pct,
            'exitCode': proc.returncode,
        }


def check_js_syntax(root: Path) -> dict:
    node = shutil.which('node')
    if not node:
        return {
            'id': 'javascript-syntax',
            'status': 'BLOCKED',
            'details': 'node executable not found on PATH',
        }
    targets = sorted(list((root / 'scripts').glob('*.mjs')) + list((root / 'extension').glob('*.js')))
    failures = []
    for f in targets:
        proc = subprocess.run([node, '--check', str(f)], capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            failures.append(f'{f.name}: {proc.stderr.strip()}')
    return {
        'id': 'javascript-syntax',
        'status': 'PASS' if not failures else 'FAIL',
        'checkedFiles': len(targets),
        'failures': failures,
    }


def check_extension_build(root: Path) -> dict:
    with tempfile.TemporaryDirectory() as td:
        proc = subprocess.run(
            [sys.executable, str(root / 'browser-extension/build.py'), '--out', td],
            cwd=str(root),
            capture_output=True,
            text=True,
            check=False,
        )
        zips = list(Path(td).glob('*.zip'))
        ok = proc.returncode == 0 and len(zips) >= 1
        return {
            'id': 'extension-packaging',
            'status': 'PASS' if ok else 'FAIL',
            'packagesBuilt': len(zips),
            'exitCode': proc.returncode,
        }


def check_local_scanners(root: Path) -> list[dict]:
    results = []
    for tool_id, cmd in [
        ('gitleaks', 'gitleaks'),
        ('semgrep', 'semgrep'),
        ('trivy', 'trivy'),
        ('pip-audit', 'pip-audit'),
    ]:
        exe = shutil.which(cmd)
        if not exe:
            results.append({
                'id': f'scanner-{tool_id}',
                'status': 'NOT_TESTED',
                'details': f'{cmd} not installed locally; enforced in GitHub Actions security-qa.yml',
            })
        else:
            results.append({
                'id': f'scanner-{tool_id}',
                'status': 'NOT_TESTED',
                'details': f'{cmd} found at {exe}; run via CI security-qa.yml or dedicated scan step',
            })
    if not (root / 'package-lock.json').is_file():
        results.append({
            'id': 'scanner-npm-audit',
            'status': 'NOT_APPLICABLE',
            'details': 'No package-lock.json in repository',
        })
    return results


def check_independent_benchmark(root: Path) -> dict:
    if importlib.util.find_spec('playwright') is None:
        return {
            'id': 'independent-reconstruction-benchmark',
            'status': 'NOT_TESTED',
            'details': 'playwright not installed in current Python environment',
        }
    bench_script = root / 'benchmark' / 'independent_benchmark.py'
    if not bench_script.is_file():
        return {
            'id': 'independent-reconstruction-benchmark',
            'status': 'FAIL',
            'details': f'Missing benchmark runner: {bench_script}',
        }
    with tempfile.TemporaryDirectory() as td:
        proc = subprocess.run(
            [sys.executable, str(bench_script), '--mode', 'release', '--out-dir', td],
            cwd=str(root),
            capture_output=True,
            text=True,
            check=False,
        )
        return {
            'id': 'independent-reconstruction-benchmark',
            'status': 'PASS' if proc.returncode == 0 else 'FAIL',
            'exitCode': proc.returncode,
            'details': 'Executed source-isolated multi-archetype reconstruction benchmark in release mode',
        }


def build_report(root: Path = ROOT, threshold: float = 80.0, include_coverage: bool = True, include_independent_benchmark: bool = False) -> dict:
    checks = [
        check_unittest(root),
        check_js_syntax(root),
        check_extension_build(root),
    ]
    if include_coverage:
        checks.append(check_coverage(root, threshold=threshold))
    if include_independent_benchmark or importlib.util.find_spec('playwright') is not None:
        checks.append(check_independent_benchmark(root))
    checks.extend(check_local_scanners(root))

    statuses = {c['status'] for c in checks}
    assert statuses <= VALID_STATUSES
    if 'FAIL' in statuses:
        overall = 'FAIL'
    elif 'BLOCKED' in statuses:
        overall = 'BLOCKED'
    else:
        overall = 'PASS'

    return {
        'schema': 'deepcloner-quality-gate/v1',
        'generatedAt': datetime.now(timezone.utc).isoformat(),
        'overallStatus': overall,
        'checks': checks,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', default='quality-gate-report.json')
    ap.add_argument('--threshold', type=float, default=80.0)
    ap.add_argument('--skip-coverage', action='store_true')
    ap.add_argument('--include-independent-benchmark', action='store_true')
    args = ap.parse_args(argv)

    report = build_report(ROOT, threshold=args.threshold, include_coverage=not args.skip_coverage, include_independent_benchmark=args.include_independent_benchmark)
    out_path = Path(args.out)
    out_path.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'overallStatus': report['overallStatus'], 'out': str(out_path)}))
    return 0 if report['overallStatus'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
