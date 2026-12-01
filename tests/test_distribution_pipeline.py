"""Tests for v1.5.5 distribution pipeline, registry, and package validation."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


builder = _load('build_distributions', 'scripts/build_distributions.py')
validator = _load('validate_packages', 'scripts/validate_packages.py')


class DistributionPipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name).resolve()

    def test_registry_has_11_platforms_and_valid_classifications(self):
        reg = builder.load_registry(ROOT / 'adapters' / 'registry.json')
        expected = {
            'codex', 'claude', 'gemini', 'opencode', 'cursor',
            'copilot', 'cline', 'windsurf', 'qoder', 'amp', 'grok',
        }
        self.assertEqual(set(reg['platforms'].keys()), expected)
        allowed = {'native_plugin', 'extension', 'agent_skill', 'experimental_adapter'}
        for plat, meta in reg['platforms'].items():
            self.assertIn(meta['classification'], allowed, plat)
            self.assertEqual(meta['live_discovery'], 'NOT_TESTED', plat)

    def test_build_and_validate_all_distributions(self):
        manifest = builder.build_all(self.out, ROOT)
        self.assertEqual(len(manifest['artifacts']), 17)
        sums = validator.generate_checksums(self.out)
        self.assertTrue(sums.is_file())

        report = validator.validate_all(self.out, ROOT, verify_sums=True)
        self.assertTrue(report['ok'], report['errors'])
        self.assertEqual(len(report['checked_archives']), 17)
        for plat, status in report['discovery_status'].items():
            self.assertEqual(status['live_discovery'], 'NOT_TESTED', plat)

        with zipfile.ZipFile(self.out / 'deepcloner-codex-plugin.zip', 'r') as zf:
            pm = json.loads(zf.read('.codex-plugin/plugin.json').decode('utf-8'))
            self.assertEqual(pm['classification'], 'native_plugin')

        with zipfile.ZipFile(self.out / 'deepcloner-grok-adapter.zip', 'r') as zf:
            self.assertIn('.grok/skills/deepcloner/SKILL.md', zf.namelist())
            self.assertIn('adapters/grok.md', zf.namelist())

    def test_validate_detects_checksum_tampering(self):
        builder.build_all(self.out, ROOT)
        validator.generate_checksums(self.out)
        target = self.out / 'deepcloner-opencode-skill.zip'
        with zipfile.ZipFile(target, 'a') as zf:
            zf.writestr('tamper.txt', 'modified')
        report = validator.validate_all(self.out, ROOT, verify_sums=True)
        self.assertFalse(report['ok'])
        self.assertTrue(any('Checksum mismatch' in e for e in report['errors']))

    def test_validate_detects_unsafe_path_and_secret(self):
        bad_zip = self.out / 'bad.zip'
        with zipfile.ZipFile(bad_zip, 'w') as zf:
            zf.writestr('../evil.txt', 'oops')
            zf.writestr('leaked.txt', 'aws_key=' + 'AKIA' + 'IOSFODNN7EXAMPLE')
        with zipfile.ZipFile(bad_zip, 'r') as zf:
            errs = validator._validate_archive_paths_and_secrets(zf, 'bad.zip')
        self.assertTrue(any('path traversal' in e for e in errs))
        self.assertTrue(any('aws_access_key' in e for e in errs))


if __name__ == '__main__':
    unittest.main()
