import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('universal_installer', ROOT / 'universal_installer.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class UniversalInstallerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        # Canonicalize the trusted temp root, just as the installer CLI does.
        # macOS can expose temporary directories via /var -> /private/var.
        self.root = Path(self.tmp.name).resolve()
    def tearDown(self):
        self.tmp.cleanup()
    def test_all_paths_unique_after_dedup(self):
        plan = m.build_plan(list(m.TARGETS), self.root, 'project')
        self.assertEqual(len(plan), 10)
        self.assertIn('amp', plan[self.root/'.agents/skills/deepcloner'])
    def test_install_doctor(self):
        plan = m.build_plan(['codex','claude','gemini','opencode','amp'],self.root,'project')
        m.install_plan(plan,ROOT,False,False)
        self.assertEqual(m.doctor(plan),0)
        for dest in plan:
            self.assertIn('name: deepcloner',(dest/'SKILL.md').read_text()[:500])
            self.assertTrue((dest/'.deepcloner-install.json').exists())
    def test_dry_run_no_write(self):
        plan=m.build_plan(['cursor'],self.root,'project')
        m.install_plan(plan,ROOT,False,True)
        self.assertFalse(next(iter(plan)).exists())
    def test_no_overwrite_by_default(self):
        plan=m.build_plan(['claude'],self.root,'project')
        m.install_plan(plan,ROOT,False,False)
        dest=next(iter(plan))
        (dest/'custom.txt').write_text('preserve')
        with self.assertRaises(FileExistsError):
            m.install_plan(plan,ROOT,False,False)
        self.assertEqual((dest/'custom.txt').read_text(),'preserve')
    def test_force_replaces_old(self):
        plan=m.build_plan(['claude'],self.root,'project')
        m.install_plan(plan,ROOT,False,False)
        dest=next(iter(plan))
        (dest/'old.txt').write_text('old')
        m.install_plan(plan,ROOT,True,False)
        self.assertFalse((dest/'old.txt').exists())
        self.assertTrue((dest/'SKILL.md').exists())
    def test_unknown_folder_rejected(self):
        dest=self.root/'.agents/skills/deepcloner'
        dest.mkdir(parents=True)
        (dest/'secret.txt').write_text('retain')
        plan=m.build_plan(['codex'],self.root,'project')
        with self.assertRaises(RuntimeError):
            m.install_plan(plan,ROOT,True,False)
        self.assertTrue((dest/'secret.txt').exists())
    def test_symlink_rejected(self):
        outside=self.root/'outside';outside.mkdir()
        dest=self.root/'.cursor/skills/deepcloner';dest.parent.mkdir(parents=True)
        try:dest.symlink_to(outside, target_is_directory=True)
        except OSError:self.skipTest('symlinks unsupported')
        with self.assertRaises(RuntimeError):
            m.install_plan(m.build_plan(['cursor'],self.root,'project'),ROOT,True,False)
    def test_symlink_parent_rejected(self):
        outside = self.root / 'outside'
        outside.mkdir()
        link = self.root / '.cursor'
        try:
            link.symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest('symlinks unsupported')
        plan = m.build_plan(['cursor'], self.root, 'project')
        with self.assertRaises(RuntimeError):
            m.install_plan(plan, ROOT, True, False)
        self.assertFalse((outside / 'skills').exists())
    def test_canonical_project_root(self):
        # Simulate a system-provided alias for a trusted temporary root.
        actual = self.root / 'actual'
        actual.mkdir()
        alias = self.root / 'alias'
        try:
            alias.symlink_to(actual, target_is_directory=True)
        except OSError:
            self.skipTest('symlinks unsupported')
        plan = m.build_plan(['codex'], alias.resolve(), 'project')
        m.install_plan(plan, ROOT, False, False)
        self.assertTrue((actual / '.agents/skills/deepcloner/SKILL.md').is_file())
    def test_detect_project_markers(self):
        (self.root/'.opencode').mkdir()
        (self.root/'CLAUDE.md').write_text('test')
        names=m.detect_agents(self.root)
        self.assertIn('opencode',names)
        self.assertIn('claude',names)
    def test_doctor_missing(self):
        self.assertEqual(m.doctor(m.build_plan(['gemini'],self.root,'project')),1)
    def test_invalid_agent(self):
        class A:platform='nonsense';scope='project'
        with self.assertRaises(ValueError):m.resolve_selection(A(),self.root)

    def test_uninstall_safe_and_dry_run(self):
        plan = m.build_plan(['claude'], self.root, 'project')
        m.install_plan(plan, ROOT, False, False)
        dest = next(iter(plan))
        self.assertEqual(m.uninstall_plan(plan, dry_run=True), 0)
        self.assertTrue(dest.exists())
        self.assertEqual(m.uninstall_plan(plan, dry_run=False), 1)
        self.assertFalse(dest.exists())

    def test_rollback_restores_backup(self):
        plan = m.build_plan(['codex'], self.root, 'project')
        m.install_plan(plan, ROOT, False, False)
        dest = next(iter(plan))
        (dest / 'v1-marker.txt').write_text('from-v1', encoding='utf-8')
        m.install_plan(plan, ROOT, True, False)
        self.assertFalse((dest / 'v1-marker.txt').exists())
        self.assertEqual(m.rollback_plan(plan, dry_run=False), 1)
        self.assertEqual((dest / 'v1-marker.txt').read_text(encoding='utf-8'), 'from-v1')

    def test_integrity_check_detects_corrupt_install(self):
        import shutil
        plan = m.build_plan(['gemini'], self.root, 'project')
        m.install_plan(plan, ROOT, False, False)
        dest = next(iter(plan))
        shutil.rmtree(dest / 'references')
        self.assertEqual(m.doctor(plan), 1)

    def test_version_and_export_cli(self):
        out_dir = self.root / 'exported'
        self.assertEqual(m.main(['version', '--project', str(self.root)]), 0)
        self.assertEqual(m.main(['export', '--platform', 'codex,claude', '--out', str(out_dir)]), 0)
        self.assertTrue((out_dir / 'deepcloner-codex-plugin.zip').is_file())
        self.assertTrue((out_dir / 'deepcloner-claude-plugin.zip').is_file())

    def test_interactive_selection(self):
        from unittest import mock
        with mock.patch('builtins.input', return_value='1,claude'):
            picked = m.prompt_interactive_selection(self.root, 'project')
        self.assertEqual(picked, ['codex', 'claude'])

if __name__=='__main__':unittest.main()
