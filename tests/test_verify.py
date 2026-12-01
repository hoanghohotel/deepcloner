import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
SCRIPTS=ROOT/'scripts'

class VerificationTests(unittest.TestCase):
    def test_missing_evidence_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            run=Path(temp)/'run'
            subprocess.run([sys.executable,str(SCRIPTS/'plan.py'),'https://example.com','--out',str(run)],check=True,capture_output=True)
            result=subprocess.run([sys.executable,str(SCRIPTS/'verify.py'),'--run-dir',str(run)],capture_output=True,text=True)
            self.assertEqual(result.returncode,1)
            self.assertIn('FAIL',result.stdout)

    def test_verified_foundation_passes(self):
        with tempfile.TemporaryDirectory() as temp:
            run=Path(temp)/'run'
            subprocess.run([sys.executable,str(SCRIPTS/'plan.py'),'https://example.com','--out',str(run)],check=True,capture_output=True)
            manifest=json.loads((run/'manifest.json').read_text())
            for f, color in [('ref.png','white'), ('local.png','white'), ('diff.png','black')]:
                Image.new('RGB',(8,8),color).save(run/f)
            (run/'report.md').write_text('Fixture only')
            manifest['report']='report.md'
            manifest['routes']=[{'path':'/','archetype':'landing','status':'VERIFIED','referenceScreenshot':'ref.png','localScreenshot':'local.png','diffScreenshot':'diff.png','interactionTest':'PASS','responsiveTest':'PASS','visualReview':'PASS'}]
            (run/'manifest.json').write_text(json.dumps(manifest))
            result=subprocess.run([sys.executable,str(SCRIPTS/'verify.py'),'--run-dir',str(run)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_selective_requires_routes(self):
        with tempfile.TemporaryDirectory() as temp:
            result=subprocess.run([sys.executable,str(SCRIPTS/'plan.py'),'https://example.com','--mode','selective','--out',temp],capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0)

if __name__=='__main__':unittest.main()
