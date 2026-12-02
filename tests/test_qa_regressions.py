import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / 'scripts') not in sys.path:
    sys.path.insert(0, str(ROOT / 'scripts'))

import blueprint
import check_i18n
import i18n_catalog
import import_evidence
import quality_gate
import universal_installer
import validate_ai_output
import verify
import web_ai_bridge


class UniversalInstallerExpandedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()

    def tearDown(self):
        self.tmp.cleanup()

    def test_cli_detect_install_doctor_and_errors(self):
        (self.root / '.claude').mkdir()
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = universal_installer.main(['detect', '--project', str(self.root)])
        self.assertEqual(rc, 0)
        self.assertIn('claude', buf.getvalue())

        rc = universal_installer.main([
            'install', '--platform', 'claude', '--scope', 'project', '--project', str(self.root)
        ])
        self.assertEqual(rc, 0)
        self.assertEqual(universal_installer.main([
            'doctor', '--platform', 'claude', '--scope', 'project', '--project', str(self.root)
        ]), 0)

        err = io.StringIO()
        with redirect_stderr(err):
            rc_err = universal_installer.main([
                'install', '--platform', 'unknown_agent', '--project', str(self.root)
            ])
        self.assertEqual(rc_err, 1)
        self.assertIn('Unsupported platforms', err.getvalue())

    def test_rollback_on_swap_failure_restores_backup(self):
        plan = universal_installer.build_plan(['claude'], self.root, 'project')
        universal_installer.install_plan(plan, ROOT, force=False, dry_run=False)
        dest = next(iter(plan))
        (dest / 'existing-marker.txt').write_text('keep-me', encoding='utf-8')

        original_rename = Path.rename
        calls = {'count': 0}

        def flaky_rename(self_path, target):
            calls['count'] += 1
            if calls['count'] == 2:
                raise OSError('simulated swap failure')
            return original_rename(self_path, target)

        with mock.patch.object(Path, 'rename', flaky_rename):
            with self.assertRaises(OSError):
                universal_installer.install_plan(plan, ROOT, force=True, dry_run=False)

        self.assertTrue((dest / 'existing-marker.txt').is_file())
        self.assertEqual((dest / 'existing-marker.txt').read_text(encoding='utf-8'), 'keep-me')

    def test_non_directory_target_and_bad_source_rejected(self):
        dest = self.root / '.cursor/skills/deepcloner'
        dest.parent.mkdir(parents=True)
        dest.write_text('not a directory', encoding='utf-8')
        plan = universal_installer.build_plan(['cursor'], self.root, 'project')
        with self.assertRaises(RuntimeError):
            universal_installer.install_plan(plan, ROOT, force=True, dry_run=False)

        empty_src = self.root / 'bad_src'
        empty_src.mkdir()
        with self.assertRaises(RuntimeError):
            universal_installer.check_sources(empty_src)

        (empty_src / 'SKILL.md').write_text('name: wrong\n', encoding='utf-8')
        with self.assertRaises(RuntimeError):
            universal_installer.check_sources(empty_src)


class ScriptsExpandedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()

    def tearDown(self):
        self.tmp.cleanup()

    def test_plan_cli_valid_and_invalid(self):
        import runpy
        out_dir = self.root / 'run1'
        with mock.patch.object(sys, 'argv', [
            'plan.py', 'https://example.invalid/app?token=1#frag',
            '--mode', 'selective', '--routes', '/,/login', '--out', str(out_dir)
        ]):
            runpy.run_path(str(ROOT / 'scripts/plan.py'), run_name='__main__')
        manifest = json.loads((out_dir / 'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['url'], 'https://example.invalid/app')
        self.assertEqual(manifest['scope']['selectedRoutes'], ['/', '/login'])

        # Overwrite refusal
        with mock.patch.object(sys, 'argv', ['plan.py', 'https://example.invalid', '--out', str(out_dir)]):
            with self.assertRaises(SystemExit):
                runpy.run_path(str(ROOT / 'scripts/plan.py'), run_name='__main__')

        # Embedded credentials rejected
        with mock.patch.object(sys, 'argv', ['plan.py', 'https://user:pass@example.invalid', '--out', str(self.root / 'r2')]):
            with self.assertRaises(SystemExit):
                runpy.run_path(str(ROOT / 'scripts/plan.py'), run_name='__main__')

    def test_visual_diff_cli_identical_diff_and_mismatch(self):
        import runpy
        ref = self.root / 'ref.png'
        loc = self.root / 'loc.png'
        other = self.root / 'other.png'
        Image.new('RGB', (8, 8), (10, 20, 30)).save(ref)
        Image.new('RGB', (8, 8), (10, 20, 40)).save(loc)
        Image.new('RGB', (16, 8), (10, 20, 30)).save(other)

        out1 = self.root / 'diff1'
        with mock.patch.object(sys, 'argv', ['visual_diff.py', str(ref), str(loc), '--out', str(out1)]):
            runpy.run_path(str(ROOT / 'scripts/visual_diff.py'), run_name='__main__')
        metrics = json.loads((out1 / 'metrics.json').read_text(encoding='utf-8'))
        self.assertEqual(metrics['status'], 'COMPARED')
        self.assertEqual(metrics['pixel_diff_percent'], 100.0)

        out2 = self.root / 'diff2'
        with mock.patch.object(sys, 'argv', ['visual_diff.py', str(ref), str(other), '--out', str(out2)]):
            with self.assertRaises(SystemExit) as ctx:
                runpy.run_path(str(ROOT / 'scripts/visual_diff.py'), run_name='__main__')
            self.assertEqual(ctx.exception.code, 1)
        self.assertEqual(json.loads((out2 / 'metrics.json').read_text(encoding='utf-8'))['status'], 'SIZE_MISMATCH')

    def test_web_ai_bridge_and_validate_ai_output_cli(self):
        bp_path = self.root / 'blueprint.json'
        bp = {
            'metadata': {'schema': 'deepcloner-blueprint/v1'},
            'states': [{'evidenceId': 'e_1'}],
        }
        bp_path.write_text(json.dumps(bp), encoding='utf-8')
        tasks_dir = self.root / 'tasks'
        with mock.patch.object(sys, 'argv', ['web_ai_bridge.py', str(bp_path), '--out', str(tasks_dir)]):
            web_ai_bridge.main()
        self.assertTrue((tasks_dir / 'TASKS.json').is_file())
        self.assertTrue((tasks_dir / 'inventory.prompt.md').is_file())

        # Non-empty dir refused
        with mock.patch.object(sys, 'argv', ['web_ai_bridge.py', str(bp_path), '--out', str(tasks_dir)]):
            with self.assertRaises(SystemExit):
                web_ai_bridge.main()

        res_ok = self.root / 'ok.json'
        res_ok.write_text(json.dumps({
            'taskId': 'inventory',
            'status': 'DRAFT',
            'findings': [{'title': 'Button', 'classification': 'OBSERVED', 'evidenceIds': ['e_1']}],
            'questions': ['Q1'],
            'proposals': ['P1'],
        }), encoding='utf-8')
        with mock.patch.object(sys, 'argv', ['validate_ai_output.py', '--blueprint', str(bp_path), '--result', str(res_ok)]):
            with self.assertRaises(SystemExit) as ctx:
                validate_ai_output.main()
            self.assertEqual(ctx.exception.code, 0)

        res_bad = self.root / 'bad.json'
        res_bad.write_text('{not-json', encoding='utf-8')
        with mock.patch.object(sys, 'argv', ['validate_ai_output.py', '--blueprint', str(bp_path), '--result', str(res_bad)]):
            with self.assertRaises(SystemExit) as ctx:
                validate_ai_output.main()
            self.assertEqual(ctx.exception.code, 1)

    def test_i18n_catalog_and_check_i18n_cli(self):
        bundle = self.root / 'cap.json'
        bundle.write_text(json.dumps({
            'schema': 'deepcloner-browser-evidence/v1',
            'url': 'https://example.invalid/home',
            'i18n': {'htmlLang': 'en-us'},
            'observations': {'nodes': [
                {'tag': 'button', 'selector': '#save', 'text': 'Save'},
                {'tag': 'p', 'selector': '#secret', 'text': 'password=12345'},
            ]},
        }), encoding='utf-8')
        out_dir = self.root / 'i18n'
        with mock.patch.object(sys, 'argv', [
            'i18n_catalog.py', str(bundle), '--out', str(out_dir),
            '--source-locale', 'en-US', '--target-locales', 'en-US,vi'
        ]):
            # Without --reviewed-text, 0 entries extracted
            i18n_catalog.main()
        en_data = json.loads((out_dir / 'locales/en-US.json').read_text(encoding='utf-8'))
        self.assertEqual(en_data, {})

        out_dir2 = self.root / 'i18n2'
        with mock.patch.object(sys, 'argv', [
            'i18n_catalog.py', str(bundle), '--out', str(out_dir2),
            '--source-locale', 'en-US', '--target-locales', 'en-US,vi', '--reviewed-text'
        ]):
            i18n_catalog.main()
        # check_i18n fails because vi has null translation
        with mock.patch.object(sys, 'argv', [
            'check_i18n.py', '--dir', str(out_dir2 / 'locales'), '--source-locale', 'en-US'
        ]):
            with self.assertRaises(SystemExit) as ctx:
                check_i18n.main()
            self.assertEqual(ctx.exception.code, 1)

        # Extra key detection
        en_file = out_dir2 / 'locales/en-US.json'
        vi_file = out_dir2 / 'locales/vi.json'
        en_map = json.loads(en_file.read_text(encoding='utf-8'))
        vi_map = {k: 'Lưu' for k in en_map}
        vi_map['extra.key'] = 'Thừa'
        vi_file.write_text(json.dumps(vi_map), encoding='utf-8')
        errs = check_i18n.check(out_dir2 / 'locales', 'en-US')
        self.assertTrue(any('extra key' in e for e in errs))

    def test_import_evidence_cli_and_edge_cases(self):
        cap = self.root / 'legacy.json'
        cap.write_text(json.dumps({
            'kind': 'deepcloner-browser-capture',
            'schemaVersion': 1,
            'page': {'url': 'https://example.invalid/a?x=1', 'viewport': {'width': 1200}},
            'elements': [{}],
            'fonts': [],
            'resources': [{'initiatorType': 'script'}],
            'settings': {'visibleTextIncluded': False},
        }), encoding='utf-8')
        out_file = self.root / 'out/summary.json'
        with mock.patch.object(sys, 'argv', ['import_evidence.py', str(cap), '--out', str(out_file)]):
            import_evidence.main()
        self.assertTrue(out_file.is_file())

        # Refuses overwrite
        with mock.patch.object(sys, 'argv', ['import_evidence.py', str(cap), '--out', str(out_file)]):
            with self.assertRaises(SystemExit):
                import_evidence.main()

        # Invalid URL returns [INVALID_URL]
        self.assertEqual(import_evidence.safe_url('ftp://example.invalid'), '[INVALID_URL]')

    def test_blueprint_redaction_and_verify_cli(self):
        self.assertIsNone(blueprint.clean_url('javascript:alert(1)'))
        c = blueprint.clean_url('https://example.invalid/users/123456/token_secret/profile')
        self.assertIn('/:id', c['path'])
        self.assertIn('/:segment', c['path'])
        self.assertIsNone(blueprint.safe_label('contact me at a@b.com'))

        # Verify CLI & additional error branches
        run_dir = self.root / 'verify_run'
        run_dir.mkdir()
        (run_dir / 'report.md').write_text('ok', encoding='utf-8')
        Image.new('RGB', (4, 4), (0, 0, 0)).save(run_dir / 'ref.png')
        Image.new('RGB', (4, 4), (0, 0, 0)).save(run_dir / 'loc.png')
        Image.new('RGB', (4, 4), (0, 0, 0)).save(run_dir / 'diff.png')
        manifest = {
            'schemaVersion': 1,
            'mode': 'full',
            'url': 'https://example.invalid',
            'scope': {'discoveryComplete': True, 'extensionTestsPassed': False},
            'report': 'report.md',
            'routes': [{
                'path': '/',
                'status': 'VERIFIED',
                'archetype': 'landing',
                'referenceScreenshot': 'ref.png',
                'localScreenshot': 'loc.png',
                'diffScreenshot': 'diff.png',
                'interactionTest': 'PASS',
                'responsiveTest': 'PASS',
                'visualReview': 'PASS',
            }],
        }
        (run_dir / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
        with mock.patch.object(sys, 'argv', ['verify.py', '--run-dir', str(run_dir), '--mode', 'full']):
            self.assertEqual(verify.main(), 0)

        # Mode mismatch
        errs, _, _ = verify.verify(run_dir, manifest, requested_mode='extend')
        self.assertIn('mode mismatch', errs)
        # Extend mode requires extensionTestsPassed
        manifest['mode'] = 'extend'
        errs, _, _ = verify.verify(run_dir, manifest, requested_mode='extend')
        self.assertIn('extension tests not passed', errs)

    def test_quality_gate_report_statuses(self):
        fake_proc = mock.MagicMock(returncode=0, stdout='', stderr='')
        with mock.patch('quality_gate.subprocess.run', return_value=fake_proc):
            with mock.patch('quality_gate.check_extension_build', return_value={'id': 'extension-packaging', 'status': 'PASS', 'packagesBuilt': 4, 'exitCode': 0}):
                report = quality_gate.build_report(ROOT, threshold=80.0, include_coverage=False)
        self.assertEqual(report['schema'], 'deepcloner-quality-gate/v1')
        self.assertEqual(report['overallStatus'], 'PASS')
        for check in report['checks']:
            self.assertIn(check['status'], quality_gate.VALID_STATUSES)

        out_json = self.root / 'gate.json'
        with mock.patch('quality_gate.build_report', return_value=report):
            rc = quality_gate.main(['--out', str(out_json), '--skip-coverage'])
        self.assertEqual(rc, 0)
        self.assertTrue(out_json.is_file())

        fail_report = {
            'schema': 'deepcloner-quality-gate/v1',
            'generatedAt': '2026-12-01T00:00:00Z',
            'overallStatus': 'FAIL',
            'checks': [{'id': 'python-unittest', 'status': 'FAIL'}],
        }
        with mock.patch('quality_gate.build_report', return_value=fail_report):
            rc_fail = quality_gate.main(['--out', str(out_json), '--skip-coverage'])
        self.assertEqual(rc_fail, 1)

    def test_workflows_hardened_and_negative_gates(self):
        import re
        dep_yml = (ROOT / '.github/dependabot.yml').read_text(encoding='utf-8')
        self.assertIn('default-days: 7', dep_yml)
        wf_files = list((ROOT / '.github/workflows').rglob('*.yml')) + list((ROOT / 'ci-templates').rglob('*.yml'))
        self.assertGreaterEqual(len(wf_files), 12)
        for wf in wf_files:
            text = wf.read_text(encoding='utf-8')
            self.assertNotIn('trivy-action@0.30.0', text, f'Vulnerable Trivy ref in {wf}')
            self.assertNotRegex(text, r'lhci assert[^\n]*\|\|\s*true', f'Suppressed failure in {wf}')
            self.assertNotRegex(text, r'(?m)^\s*run:[^\n]*\$\{\{\s*matrix\.', f'Inline matrix expression in run: in {wf}')
            # Ensure no job-level secrets.* condition (only step-level allowed)
            self.assertNotRegex(text, r'(?m)^  [a-zA-Z0-9_-]+:\n(?:    [^\n]+\n)*?    if:\s*\$\{\{\s*secrets\.', f'Job-level secret condition in {wf}')
            # Ensure every uses: action is pinned to a 40-char SHA
            for m in re.finditer(r'uses:\s*([^\s#]+)', text):
                ref = m.group(1)
                if '@' in ref:
                    _, rev = ref.rsplit('@', 1)
                    self.assertRegex(rev, r'^[0-9a-f]{40}$', f'Unpinned action {ref} in {wf}')

        # Negative gate: missing translation must fail check_i18n
        loc_dir = self.root / 'neg_locales'
        loc_dir.mkdir()
        (loc_dir / 'en.json').write_text(json.dumps({'a': 'Hello', 'b': 'World'}), encoding='utf-8')
        (loc_dir / 'vi.json').write_text(json.dumps({'a': 'Xin chào'}), encoding='utf-8')
        self.assertTrue(any('missing' in e.lower() for e in check_i18n.check(loc_dir, 'en')))

