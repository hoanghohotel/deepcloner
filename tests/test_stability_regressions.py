"""Regression tests for the 1.5.3 audit, independent of external sites."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

verifier = load('verify', 'scripts/verify.py')
installer = load('installer', 'universal_installer.py')
validator = load('validator', 'scripts/validate_ai_output.py')

class StabilityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        # Canonicalize the trusted temp root, just as the installer CLI does.
        # macOS can expose temporary directories via /var -> /private/var.
        self.root = Path(self.tmp.name).resolve()
        for name, color in [('ref.png','white'),('local.png','white'),('diff.png','black')]:
            Image.new('RGB',(8,8),color).save(self.root/name)
        (self.root/'report.md').write_text('fixture', encoding='utf-8')
        self.route = dict(path='/', archetype='home', status='VERIFIED',
            referenceScreenshot='ref.png', localScreenshot='local.png', diffScreenshot='diff.png',
            interactionTest='PASS', responsiveTest='PASS', visualReview='PASS')
        self.m = dict(schemaVersion=1, mode='foundation', url='https://example.com',
            scope={}, routes=[self.route], report='report.md')

    def check(self):
        return verifier.verify(self.root,self.m)[0]

    def test_valid_evidence(self):
        self.assertFalse(self.check())

    def test_fake_png_rejected(self):
        (self.root/'ref.png').write_text('not an image')
        self.assertTrue(self.check())

    def test_wrong_diff_rejected(self):
        Image.new('RGB',(8,8),'white').save(self.root/'diff.png')
        self.assertTrue(self.check())

    def test_reused_image_rejected(self):
        self.route['localScreenshot']='ref.png'
        self.assertTrue(self.check())

    def test_empty_selective_fails(self):
        self.m.update(mode='selective', scope={'selectedRoutes':[]})
        self.assertTrue(self.check())

    def test_unknown_mode_fails(self):
        self.m['mode']='invented'
        self.assertTrue(self.check())

    def test_false_like_string_fails(self):
        self.m.update(mode='full', scope={'discoveryComplete':'false'})
        self.assertTrue(self.check())

    def test_malformed_route_fails(self):
        self.m['routes']=[None]
        self.assertTrue(self.check())

    def test_backup_preserved(self):
        plan=installer.build_plan(['codex'],self.root,'project')
        installer.install_plan(plan,ROOT,False,False)
        dest=next(iter(plan))
        (dest/'custom.txt').write_text('important')
        installer.install_plan(plan,ROOT,True,False)
        backups=list(dest.parent.glob('.deepcloner-backup-*'))
        self.assertEqual(len(backups),1)
        self.assertEqual((backups[0]/'custom.txt').read_text(),'important')
        self.assertFalse((dest/'custom.txt').exists())

    def test_unrelated_skill_rejected(self):
        dest=self.root/'.agents/skills/deepcloner'
        dest.mkdir(parents=True)
        (dest/'SKILL.md').write_text('---\nname: other\n---\n')
        with self.assertRaises(RuntimeError):
            installer.install_plan(installer.build_plan(['codex'],self.root,'project'),ROOT,True,False)
        self.assertIn('name: other',(dest/'SKILL.md').read_text())

    def test_legacy_installer_uses_safe_path(self):
        dest=self.root/'.agents/skills/deepcloner'
        dest.mkdir(parents=True)
        (dest/'SKILL.md').write_text('---\nname: other\n---\n')
        result=subprocess.run([sys.executable,str(ROOT/'install.py'),'--platform','codex','--project',str(self.root),'--force'],capture_output=True)
        self.assertNotEqual(result.returncode,0)
        self.assertIn('name: other',(dest/'SKILL.md').read_text())

    def test_malformed_ai_evidence_fails(self):
        b={'metadata':{'schema':'deepcloner-blueprint/v1'},'states':[]}
        r={'taskId':'inventory','status':'DRAFT','findings':[{'title':'Control','classification':{},'evidenceIds':[{}]}],'questions':[],'proposals':[]}
        self.assertTrue(validator.validate(b,r))

    def test_malformed_blueprint_fails(self):
        self.assertTrue(validator.validate([], {}))

    def test_unknown_ai_task_fails(self):
        b={'metadata':{'schema':'deepcloner-blueprint/v1'},'states':[]}
        r={'taskId':'invented','status':'DRAFT','findings':[],'questions':[],'proposals':[]}
        self.assertTrue(validator.validate(b,r))

if __name__=='__main__':
    unittest.main()
