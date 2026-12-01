import json
import pathlib
import tempfile
import unittest
import sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'browser-extension'))
from build import build

class BrowserExtensionTests(unittest.TestCase):
    def test_browser_manifests_and_archives(self):
        with tempfile.TemporaryDirectory() as directory:
            results = build(directory)
            self.assertEqual({n for n, _, _ in results}, {'chrome','brave','edge','firefox'})
            for name, folder, archive in results:
                self.assertTrue(archive.is_file())
                manifest=json.loads((folder/'manifest.json').read_text())
                self.assertEqual(manifest['manifest_version'], 3)
                self.assertNotIn('host_permissions', manifest)
                self.assertNotIn('webRequest', manifest['permissions'])
                self.assertNotIn('downloads', manifest['permissions'])
                self.assertIn('browser_specific_settings',manifest) if name=='firefox' else self.assertNotIn('browser_specific_settings',manifest)
                for filename in ('popup.html','popup.js','popup.css'):
                    self.assertTrue((folder/filename).exists())
    def test_user_initiated_capture_only(self):
        code=(ROOT/'extension/popup.js').read_text()
        self.assertIn("$('capture').addEventListener('click',capture)", code)
        self.assertNotIn('fetch(',code)
        self.assertNotIn('XMLHttpRequest',code)
        self.assertIn('review',code)
        self.assertIn('cleanUrl',code)

if __name__ == '__main__': unittest.main()
