import json
import pathlib
import tempfile
import unittest
import sys
import zipfile
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'browser-extension'))
from build import build, validate_extension_package

class BrowserExtensionTests(unittest.TestCase):
    def test_browser_manifests_and_archives(self):
        with tempfile.TemporaryDirectory() as directory:
            results = build(directory)
            self.assertEqual({n for n, _, _ in results}, {'chrome','brave','edge','firefox'})
            for name, folder, archive in results:
                self.assertTrue(archive.is_file())
                self.assertEqual(archive.name, f'deepcloner-{name}.zip')
                manifest=json.loads((folder/'manifest.json').read_text())
                self.assertEqual(manifest['manifest_version'], 3)
                self.assertNotIn('host_permissions', manifest)
                self.assertNotIn('webRequest', manifest['permissions'])
                self.assertNotIn('downloads', manifest['permissions'])
                self.assertIn('browser_specific_settings',manifest) if name=='firefox' else self.assertNotIn('browser_specific_settings',manifest)
                if name == 'firefox':
                    self.assertNotIn('minimum_chrome_version', manifest)
                else:
                    self.assertIn('minimum_chrome_version', manifest)
                for filename in ('popup.html','popup.js','popup.css'):
                    self.assertTrue((folder/filename).exists())
                with zipfile.ZipFile(archive, 'r') as zf:
                    self.assertEqual(set(zf.namelist()), {'manifest.json', 'popup.html', 'popup.css', 'popup.js'})

    def test_validate_extension_package_rejects_extra_file(self):
        with tempfile.TemporaryDirectory() as directory:
            results = build(directory)
            chrome_zip = next(a for n, _, a in results if n == 'chrome')
            with zipfile.ZipFile(chrome_zip, 'a') as zf:
                zf.writestr('unexpected.js', 'console.log(1);')
            with self.assertRaises(RuntimeError):
                validate_extension_package('chrome', chrome_zip)
    def test_user_initiated_capture_only(self):
        code=(ROOT/'extension/popup.js').read_text()
        self.assertIn("$('capture').addEventListener('click',capture)", code)
        self.assertNotIn('fetch(',code)
        self.assertNotIn('XMLHttpRequest',code)
        self.assertIn('review',code)
        self.assertIn('cleanUrl',code)

if __name__ == '__main__': unittest.main()
